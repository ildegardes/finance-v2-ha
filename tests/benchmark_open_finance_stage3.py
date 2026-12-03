"""Benchmark the adjusted read path and invoice diagnostics in a disposable database."""
import argparse
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor
from math import ceil
from time import perf_counter, process_time
import json
import platform

from finance_v2.db import connect
from finance_v2.open_finance import SyncError
from finance_v2.open_finance_adjusted import Filters, query_report, report
from finance_v2.open_finance_adjusted_sources import load_snapshot
from finance_v2.open_finance_query import read_view
from benchmark_open_finance_adjusted import peak_mib, seed
from test_open_finance_adjusted import ProjectionTests, TODAY


def distribution(samples):
    ordered=sorted(samples)
    return {f'p{rank}':round(ordered[ceil(rank*len(ordered)/100)-1],4) if ordered else None
            for rank in (50,95,99)}


def measure(test,query,iterations,mode,budget):
    samples,cpu,statements,errors=[],[],[],[]
    def run(db):
        count=0
        def counted(_):
            nonlocal count
            count+=1
        db.set_trace_callback(counted)
        start,processor=perf_counter(),process_time()
        try:
            if budget is None:
                result=query_report(db,test.case.settings,query,TODAY)
            else:
                with read_view(db,seconds=budget) as deadline:
                    snapshot=load_snapshot(db,test.case.settings,TODAY,deadline)
                    result=report(snapshot,Filters.from_query(query))
            assert result['diagnostics']['contract']=='FINANCE-ADJUSTED-DIAGNOSTICS/1'
            return perf_counter()-start,process_time()-processor,count,None
        except SyncError as reason:
            return None,process_time()-processor,count,reason.code
        finally:
            db.set_trace_callback(None)
    def independent(_=None):
        with closing(connect(test.case.db)) as db:
            return run(db)
    if mode=='warm':
        with closing(connect(test.case.db)) as db:
            run(db)
            results=[run(db) for _ in range(iterations)]
    elif mode=='concurrent':
        start=perf_counter()
        with ThreadPoolExecutor(max_workers=2) as executor:
            results=list(executor.map(independent,range(iterations)))
        batch_seconds=perf_counter()-start
    else:
        results=[independent() for _ in range(iterations)]
    for wall,process,count,error in results:
        if wall is not None:
            samples.append(wall)
        if error:
            errors.append(error)
        cpu.append(process)
        statements.append(count)
    return {'attempts':iterations,'completed':len(samples),'seconds':distribution(samples),'cpu_seconds_p50':distribution(cpu)['p50'],
            'sqlite_statements':sorted(set(statements)),'errors':errors,
            **({'batch_seconds':round(batch_seconds,3)} if mode=='concurrent' else {})}


def plans(test):
    results={}
    with closing(connect(test.case.db)) as db:
        for mode,suffix in [('indexed',''),('without_index',' NOT INDEXED')]:
            sql="SELECT payload_hash FROM of_resource_records"+suffix+" WHERE connection_id=? AND resource=? AND parent_id=? AND state='PRESENT'"
            args=('bank-test','transactions','account-BANK')
            plan=[row[3] for row in db.execute('EXPLAIN QUERY PLAN '+sql,args)]
            elapsed=[]
            for _ in range(8):
                start=perf_counter()
                amount=len(db.execute(sql,args).fetchall())
                elapsed.append(perf_counter()-start)
            results[mode]={'plan':plan,'rows':amount,'seconds':distribution(elapsed)}
        sql="""SELECT e.* FROM finance_projection_link_events e
            JOIN finance_projection_current_links active ON active.link_id=e.link_id AND active.revision=e.revision
            ORDER BY e.rowid LIMIT 60001"""
        results['links']=[row[3] for row in db.execute('EXPLAIN QUERY PLAN '+sql)]
    return results


def benchmark(months,per_month,iterations,budget):
    test=ProjectionTests('test_a_monthly_projection_and_single_account_transfer')
    try:
        test.setUp()
        _,scope,rows,classified=seed(test,months,per_month)
        query={key:[scope[key]] for key in ('start','end')}
        query['diagnostics']=['1']
        result={'cpu_arch':platform.machine(),'months':months,'synthetic_rows':rows,'classified':classified,
                'peak_rss_mib_before':peak_mib(),'offline_budget_override_seconds':budget}
        for mode in ('cold_connection','warm','concurrent'):
            result[mode]=measure(test,query,iterations if mode!='concurrent' else 2,mode,budget)
        result['peak_rss_mib_after']=peak_mib()
        result['plans']=plans(test)
        return result
    finally:
        test.case.doCleanups()


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--months',type=int,nargs='+',default=[1,12,36])
    parser.add_argument('--per-month',type=int,default=400)
    parser.add_argument('--iterations',type=int,default=5)
    parser.add_argument('--offline-budget',type=int,help='Benchmark-only upper bound in seconds; omit to measure the HTTP budget')
    args=parser.parse_args()
    for months in args.months:
        print(json.dumps(benchmark(months,args.per_month,args.iterations,args.offline_budget)),flush=True)
