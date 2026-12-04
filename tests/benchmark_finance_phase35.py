"""Synthetic reconciliation and cross-operation stress against the installed application."""
import argparse
from contextlib import closing
from hashlib import sha256
import json
from math import ceil
import platform
from statistics import median
from time import perf_counter, process_time

from benchmark_open_finance_adjusted import peak_mib
from finance_v2 import __version__
from finance_v2.db import connect
from test_finance_phase35_batch import BatchTests
from test_open_finance_bulk import BulkClassificationTests


def measurements(samples):
    elapsed = sorted(row['seconds'] for row in samples)
    return {'operations':len(samples),'p50':median(elapsed),'p95':elapsed[ceil(len(elapsed)*.95)-1],
            'max':max(elapsed),'mean_cpu_seconds':sum(row['cpu'] for row in samples)/len(samples),
            'max_query_count':max(row['queries'] for row in samples),
            'max_payload_bytes':max(row['bytes'] for row in samples)}


def sample(function):
    fixture = BatchTests()
    fixture.setUp()
    try:
        statements = 0
        original = fixture.manager.app.db

        def trace(_):
            nonlocal statements
            statements += 1

        def db():
            con = original()
            con.set_trace_callback(trace)
            return con

        fixture.manager.app.db = db

        def measure(call, body):
            start,cpu,before = perf_counter(),process_time(),statements
            value = call()
            return value,{'seconds':perf_counter()-start,'cpu':process_time()-cpu,'queries':statements-before,
                          'bytes':len(json.dumps(body).encode())+len(json.dumps(value).encode())}

        return function(fixture,measure)
    finally:
        fixture.doCleanups()


def reconciliation(fixture, measure, count):
    fixture.fixture.resource('accounts','','bank-2',{'type':'BANK','currencyCode':'BRL'})
    proposals = []
    rows = []
    for index in range(count):
        amount = str(index+10)
        refs = []
        for aid,sign in (('account-BANK','DEBIT'),('bank-2','CREDIT')):
            key = f'synthetic-{index}-{sign}'
            raw = json.dumps({'id':key,'accountId':aid,'description':'Conta própria sintética',
                               'amount':amount,'date':'2026-10-10','type':sign,'currencyCode':'BRL','status':'POSTED'})
            rows.append((aid,key,raw,sha256(raw.encode()).hexdigest()))
            refs.append(['OF_TRANSACTION','bank-test',aid,key])
        proposals.append({'kind':'OWN_TRANSFER','left':refs[0],'right':refs[1],'amount':amount,'currency':'BRL',
                          'evidence':'Bilateral synthetic records','owner_attested':True})
    with closing(connect(fixture.case.db)) as db:
        start_size = db.execute('PRAGMA page_count').fetchone()[0]
        db.executemany("""INSERT INTO of_resource_records(connection_id,resource,parent_id,external_id,payload_json,
            payload_hash,state,first_run_id,last_run_id,observed_at)
            SELECT 'bank-test','transactions',?,?,?,?,'PRESENT',id,id,finished_at FROM of_sync_runs
            WHERE connection_id='bank-test' AND state='SUCCEEDED' ORDER BY rowid LIMIT 1""",rows)
        db.commit()
    request = {'proposals':proposals}
    tool = fixture.tool
    preview,p = measure(lambda:tool('preview_bulk_reconciliation',request),request)
    proof = fixture._confirmed(request,preview)
    result,c = measure(lambda:tool('confirm_bulk_reconciliation',proof),proof)
    assert result['count']==count
    assert tool('confirm_bulk_reconciliation',proof)['replayed']
    ids = [row[0] for row in fixture.case.sql('SELECT link_id FROM finance_projection_link_events')]
    undo = {'ids':ids,'reason':'Synthetic stress reversal'}
    before,u = measure(lambda:tool('preview_bulk_reconciliation_undo',undo),undo)
    proof = fixture._confirmed(undo,before,'phase35-stress-undo')
    reversed,r = measure(lambda:tool('confirm_bulk_reconciliation_undo',proof),proof)
    assert reversed['count']==count and tool('confirm_bulk_reconciliation_undo',proof)['replayed']
    assert preview['adjusted']['before']['currencies']==before['adjusted']['after']['currencies']
    growth = (fixture.case.sql('PRAGMA page_count')[0][0]-start_size)*fixture.case.sql('PRAGMA page_size')[0][0]
    return {'preview':p,'confirm':c,'undo_preview':u,'undo_confirm':r,'page_growth_bytes':growth}


def rules(fixture, measure, count):
    rules = []
    for index in range(count):
        rule = fixture.case.customize(f'Regra sintética {index}','Serviços','EXPENSE')
        rule['conditions']['direction'] = 'outgoing'
        rules.append({'revision':0,'rule':rule})
    request = {'rules':rules}
    tool = fixture.tool
    preview,p = measure(lambda:tool('preview_bulk_classification_rules',request),request)
    proof = {'request':request,'digest':preview['digest'],'confirmation_token':preview['confirmation_token'],
             'confirmed':True,'idempotency_key':'phase35-rules-stress'}
    result,c = measure(lambda:tool('confirm_bulk_classification_rules',proof),proof)
    assert result['count']==count and tool('confirm_bulk_classification_rules',proof)['replayed']
    undo = {'id':result['id']}
    staged = tool('preview_bulk_classification_rules_undo',undo)
    proof = {**proof,'request':undo,'digest':staged['digest'],'confirmation_token':staged['confirmation_token'],
             'idempotency_key':'phase35-rules-stress-undo'}
    assert tool('confirm_bulk_classification_rules_undo',proof)['count']==count
    assert fixture.case.sql('SELECT count(*) FROM of_classification_events')==[(0,)]
    return {'preview':p,'confirm':c}


def classification():
    fixture = BulkClassificationTests()
    fixture.setUp()
    try:
        fixture.seed([('stress-1','Compra sintética','POSTED','DEBIT')])
        fixture.rule('Compra sintética',category='Serviços',nature='EXPENSE',direction='outgoing')
        request = {'groups':[],'max_items':1}
        case = fixture.case
        staged = case.request('bulk_preview',request)
        result = case.request('bulk_apply',{'request':request,'digest':staged['digest'],
                             'financial_digest':staged['financial_digest'],'confirmed':True})
        assert result['applied']==1
        reverse = case.admin.preview_undo(result['id'])
        case.admin.undo_confirmed(result['id'],reverse['digest'],'UI:local','synthetic-stress-reverse','synthetic-stress')
        assert case.sql('SELECT count(*) FROM of_classification_current WHERE decision_json IS NOT NULL')==[(0,)]
    finally:
        fixture.doCleanups()


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=('reconciliation','rules','stress'))
    parser.add_argument('--count',type=int,default=20)
    parser.add_argument('--samples',type=int,default=3)
    args = parser.parse_args()
    size = args.count
    operation = rules if args.mode=='rules' else reconciliation
    records = []
    for index in range(args.samples):
        records.append(sample(lambda fixture,measure:operation(fixture,measure,size)))
        if args.mode=='stress':
            sample(lambda fixture,measure:rules(fixture,measure,2))
            classification()
            if (index+1)%10==0:
                print(json.dumps({'stress_iterations_completed':index+1}),flush=True)
    durations = [{'seconds':row['preview']['seconds']+row['confirm']['seconds'],
                  **{key:row['preview'][key]+row['confirm'][key] for key in ('cpu','queries','bytes')}} for row in records]
    print(json.dumps({'version':__version__,'architecture':platform.machine(),'mode':args.mode,'count':size,
                     'peak_rss_mib':peak_mib(),'combined':measurements(durations),
                     'database_growth_bytes':max(row.get('page_growth_bytes',0) for row in records),
                     'metrics':{name:measurements([row[name] for row in records])
                                for name in records[0] if name!='page_growth_bytes'}}))
