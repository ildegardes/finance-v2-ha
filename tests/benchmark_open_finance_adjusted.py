"""Reproduce Windows/Linux timing, peak memory and SQLite counts with synthetic data."""
import argparse
from contextlib import closing
from hashlib import sha256
import json
import os
from time import perf_counter

from finance_v2.db import connect
from finance_v2.open_finance import SyncError
from finance_v2.open_finance_adjusted import financial_preview, query_report
from finance_v2.open_finance_query import read_view
from finance_v2.open_finance_adjusted_sources import PROJECTION_SECONDS
from test_open_finance_adjusted import ProjectionTests, TODAY


def peak_mib():
    if os.name!='nt':
        import resource
        return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,1)
    import ctypes
    from ctypes import wintypes

    class Counters(ctypes.Structure):
        _fields_ = [('cb',wintypes.DWORD),('PageFaultCount',wintypes.DWORD),
                    *((name,ctypes.c_size_t) for name in ('PeakWorkingSetSize','WorkingSetSize',
                       'QuotaPeakPagedPoolUsage','QuotaPagedPoolUsage','QuotaPeakNonPagedPoolUsage',
                       'QuotaNonPagedPoolUsage','PagefileUsage','PeakPagefileUsage'))]

    info=Counters()
    info.cb=ctypes.sizeof(info)
    get_handle=ctypes.windll.kernel32.GetCurrentProcess
    get_handle.restype=wintypes.HANDLE
    get_info=ctypes.windll.psapi.GetProcessMemoryInfo
    get_info.argtypes=(wintypes.HANDLE,ctypes.POINTER(Counters),wintypes.DWORD)
    get_info.restype=wintypes.BOOL
    if get_info(get_handle(),ctypes.byref(info),info.cb):
        return round(info.PeakWorkingSetSize/1024**2,1)
    return None


def seed(test,months,per_month):
    for account,kind in (('bank-two','BANK'),('bank-three','BANK'),('card-two','CREDIT')):
        test.resource('accounts','',account,{'name':account,'type':kind,'currencyCode':'BRL'})
    # Small verified residual and confirmed manual allocation coexist with the bulk history.
    bill=test.bill('attested','5000')
    test.link('BILL_BASIS',bill,components=dict.fromkeys(('previous_balance','refinanced_principal','new_charges','credits'),'0'))
    test.transaction('attested-detail','3500','EXPENSE',account='account-CREDIT',bill='attested')
    bank=test.transaction('linked','20','EXPENSE')
    test.link('MANUAL_IMPORT',bank,test.official_expense(2000),'20')
    rule=test.case.customize('Receita sintética revisável')
    saved=test.case.request('rule',{'revision':0,'rule':rule})
    with closing(connect(test.case.db)) as db:
        run,observed=db.execute("SELECT id,finished_at FROM of_sync_runs WHERE state='SUCCEEDED' ORDER BY rowid LIMIT 1").fetchone()
        rows, decisions, relations=[],[],[]
        for month in range(months):
            year,offset=divmod(2026*12+11-(months-1-month),12)
            first=f'{year:04d}-{offset+1:02d}'
            for account in ('account-CREDIT','card-two'):
                key='bill-'+first+'-'+account
                data=json.dumps({'id':key,'dueDate':first+'-22','totalAmount':'100000','totalAmountCurrencyCode':'BRL'})
                rows.append(('bank-test','bills',account,key,data,sha256(data.encode()).hexdigest(),'PRESENT',run,run,observed))
            for i in range(per_month):
                slot=i%12
                key=f'fixture-{month}-{i}'
                account=('account-CREDIT','card-two')[i%2] if slot in (4,5) else ('account-BANK','bank-two','bank-three')[i%3]
                day=first+f'-{1+i%27:02d}'
                body={'id':key,'description':'Receita sintética revisável' if slot==0 else 'Movimento sintético',
                      'date':day,'amount':str(10+i%37)+'.25','currencyCode':'BRL','status':'POSTED',
                      'type':'CREDIT' if slot in (0,1,2) else 'DEBIT'}
                if slot in (4,5):
                    bill_id='bill-'+first+'-'+account
                    body['creditCardMetadata']={'billId':bill_id}
                    relations.append(('bank-test',account,key,bill_id,account,bill_id,run,observed))
                data=json.dumps(body)
                rows.append(('bank-test','transactions',account,key,data,sha256(data.encode()).hexdigest(),'PRESENT',run,run,observed))
                if slot in (1,2,3,4,5,6,7):
                    nature={1:'SALARY',2:'AUTOMATIC_REDEMPTION',3:'AUTOMATIC_APPLICATION',6:'APPLICATION'}.get(slot,'EXPENSE')
                    decision=json.dumps({'nature':nature,'category':'Categoria '+nature,'origin':'MANUAL','review':'CONFIRMED'})
                    decisions.append(('bank-test',account,key,decision,observed,'fixture'))
        db.executemany('INSERT INTO of_resource_records VALUES (?,?,?,?,?,?,?,?,?,?)',rows)
        db.executemany("""INSERT INTO of_classification_events(connection_id,account_id,transaction_id,
                          decision_json,recorded_at,actor,action) VALUES (?,?,?,?,?,?,'MANUAL')""",decisions)
        db.executemany("""INSERT INTO of_resource_links(connection_id,source_resource,source_parent_id,source_external_id,
                         kind,referenced_external_id,target_parent_id,target_external_id,state,run_id,observed_at)
                         VALUES (?,'transactions',?,?,'TRANSACTION_BILL',?,?,?,'MATCHED',?,?)""",relations)
        db.commit()
    year,month=divmod(2026*12+11-(months-1),12)
    return saved, {'start':f'{year:04d}-{month+1:02d}-01','end':TODAY,'currency':'BRL','history':False},len(rows),len(decisions)


def benchmark(months,per_month):
    fixture=ProjectionTests('test_a_monthly_projection_and_single_account_transfer')
    try:
        fixture.setUp()
        saved,scope,row_count,decisions=seed(fixture,months,per_month)
        work={'months':months,'resource_rows':row_count,'classifications':decisions,'peak_rss_mib_before':peak_mib()}
        for operation in ('query','preview'):
            executed=[]
            start=perf_counter()
            with closing(connect(fixture.case.db)) as db:
                db.set_trace_callback(executed.append)
                try:
                    if operation=='query':
                        query_report(db,fixture.case.settings,{key:[scope[key]] for key in ('start','end')},TODAY)
                    else:
                        with read_view(db,seconds=PROJECTION_SECONDS) as deadline:
                            _,plan=fixture.case.admin._plan(db,{**saved,'scope':scope})
                            financial_preview(db,fixture.case.settings,TODAY,scope,plan,deadline=deadline)
                    status='OK'
                except SyncError as error:
                    status=error.code
            work[operation]={'status':status,'seconds':round(perf_counter()-start,3),'sqlite_statements':len(executed)}
        work['peak_rss_mib_after']=peak_mib()
        return work
    finally:
        fixture.doCleanups()


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--months',type=int,nargs='+',default=[1,12,36])
    parser.add_argument('--per-month',type=int,default=1000)
    options=parser.parse_args()
    for months in options.months:
        print(json.dumps(benchmark(months,options.per_month)),flush=True)
