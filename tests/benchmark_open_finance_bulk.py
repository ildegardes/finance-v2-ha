"""Compare one confirmed operational batch with equivalent legacy selections."""
import argparse
from collections import defaultdict
from math import ceil
import json
import platform
from statistics import mean,median
from time import perf_counter

from finance_v2 import __version__
from finance_v2.open_finance import SyncError
from benchmark_open_finance_adjusted import peak_mib
from test_open_finance_bulk import BulkClassificationTests


def summarize(samples):
    durations = sorted(sample['seconds'] for sample in samples if sample['outcome']=='OK')
    return {'attempts':len(samples),'completed':len(durations),
            'timeouts':sum(sample['outcome'] in ('QUERY_BUDGET_EXCEEDED','STORAGE_BUSY') for sample in samples),
            'mean':mean(durations) if durations else None,'p50':median(durations) if durations else None,
            'p95':durations[ceil(len(durations)*0.95)-1] if durations else None,'max':max(durations,default=None),
            'samples':samples}


def campaign(kind,count,samples):
    results = defaultdict(list)
    decisions = ({'category':'A','nature':'EXPENSE'},{'category':'B','nature':'EXPENSE'},
                 {'category':'C','nature':'INVESTMENT_SETTLEMENT'})
    for _ in range(samples):
        fixture = BulkClassificationTests()
        fixture.setUp()
        try:
            case = fixture.case
            fixture.seed([(f'bulk-{idx}',f'Sintético grupo {idx%3}','POSTED','CREDIT' if idx%3==2 else 'DEBIT')
                          for idx in range(count)])
            for idx,decision in enumerate(decisions):
                fixture.rule(f'Sintético grupo {idx}',**decision,direction='incoming' if idx==2 else 'outgoing')
            statements = 0
            original = case.admin.service._db

            def trace(_):
                nonlocal statements
                statements+=1

            def db():
                con = original()
                con.set_trace_callback(trace)
                return con

            case.admin.service._db = db

            def measure(name,operation):
                before = statements
                start = perf_counter()
                outcome = 'UNEXPECTED'
                try:
                    result = operation()
                    outcome = 'OK'
                    return result
                except SyncError as error:
                    outcome = error.code
                    raise
                finally:
                    results[name].append({'seconds':round(perf_counter()-start,6),'statements':statements-before,
                                          'outcome':outcome})

            if kind=='bulk':
                measure('group',lambda:case.request('bulk_groups'))
                measure('coverage',lambda:case.request('bulk_coverage'))
                measure('mcp_groups',lambda:fixture.management.tool('get_bulk_classification_groups'))
                request = {'groups':[],'max_items':count}
                direct = measure('preview',lambda:case.request('bulk_preview',request))
                fields = {'digest':direct['digest'],'financial_digest':direct['financial_digest'],'confirmed':True}
                confirmed = measure('confirm',lambda:case.request('bulk_apply',{'request':request,**fields}))
                assert confirmed['applied']==count
                def reverse():
                    undo = case.admin.preview_undo(confirmed['id'])
                    return case.admin.undo_confirmed(confirmed['id'],undo['digest'],'UI:local',
                                                      'bulk-benchmark-reversal','bulk-benchmark')
                measure('reverse',reverse)
            else:
                requests = []
                for idx,decision in enumerate(decisions):
                    items = [case.identity(f'bulk-{i}') for i in range(idx,count,3)]
                    for start in range(0,len(items),100):
                        requests.append({'selection':[{'identity':key,'event':None} for key in items[start:start+100]],
                                         'decision':decision,'projection':{'start':'2026-10-10','end':'2026-10-10'}})
                # Each legacy transaction needs a new financial preview because
                # the previous confirmation invalidates the next snapshot.
                batches = []
                total = perf_counter()
                for request in requests:
                    direct = measure('preview',lambda:case.request('batch_preview',request))
                    fields = {'digest':direct['digest'],'financial_digest':direct['financial_digest'],'confirmed':True}
                    batches.append(measure('confirm',lambda:case.request('batch_apply',{**request,**fields})))
                assert sum(batch['applied'] for batch in batches)==count
                results['confirmation_workflow'].append({'seconds':round(perf_counter()-total,6),
                   'statements':sum(row['statements'] for key in ('preview','confirm') for row in results[key][-len(requests):]),
                   'outcome':'OK'})
                for batch in reversed(batches):
                    measure('reverse',lambda:case.request('undo',{'id':batch['id'],'confirmed':True}))
            assert case.sql("SELECT count(*) FROM of_classification_current WHERE decision_json IS NOT NULL")==[(0,)]
        finally:
            fixture.doCleanups()
    return {'machine':platform.machine(),'version':__version__,'mode':kind,'records':count,
            'peak_rss_mib':peak_mib(),'metrics':{key:summarize(items) for key,items in results.items()}}


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=('legacy','bulk'))
    parser.add_argument('--records',type=int,default=1200)
    parser.add_argument('--samples',type=int,default=3)
    args = parser.parse_args()
    print(json.dumps(campaign(args.mode,args.records,args.samples)))
