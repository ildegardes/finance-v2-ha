"""Interleave releases on the very same synthetic database for tail latency checks."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, closing
import json
from threading import Barrier
from time import perf_counter, process_time, thread_time

from finance_v2.db import connect
from finance_v2.open_finance_adjusted import query_report
from benchmark_open_finance_adjusted import seed
from benchmark_open_finance_stage3 import distribution
from test_open_finance_adjusted import ProjectionTests, TODAY
from verify_open_finance_stage31_equivalence import baseline_modules


def compare(baseline,months,density,samples,pairs):
    fixture = ProjectionTests('test_a_monthly_projection_and_single_account_transfer')
    fixture.setUp()
    try:
        _,scope,records,_ = seed(fixture,months,density)
        query = {key:[scope[key]] for key in ('start','end','currency')}
        query['diagnostics'] = ['1']
        operations = {'base':baseline.query_report,'candidate':query_report}
        results = {key:{'wall':[],'cpu':[]} for key in operations}
        with ExitStack() as stack:
            connections = {key:stack.enter_context(closing(connect(fixture.case.db))) for key in operations}
            settings = fixture.case.settings
            before,after = (operations[key](connections[key],settings,query,TODAY) for key in operations)
            if before!=after:
                raise AssertionError('Candidate changed the canonical response')
            for index in range(samples):
                order = tuple(operations)
                for key in (order if index%2==0 else order[::-1]):
                    wall,cpu = perf_counter(),process_time()
                    operations[key](connections[key],settings,query,TODAY)
                    results[key]['wall'].append(perf_counter()-wall)
                    results[key]['cpu'].append(process_time()-cpu)
        result = {'months':months,'density':density,'records':records,'samples':samples,
                  **{name:{'wall_s':distribution(values['wall']),'cpu_s':distribution(values['cpu']),
                           'completed':len(values['wall'])} for name,values in results.items()}}
        if pairs:
            result['concurrent'] = compare_pairs(operations,fixture.case,query,pairs)
        return result
    finally:
        fixture.doCleanups()


def compare_pairs(operations,case,query,samples):
    measurements = {name:[] for name in operations}

    def run(operation,start):
        with closing(connect(case.db)) as db:
            start.wait(timeout=10)
            wall,cpu = perf_counter(),thread_time()
            operation(db,case.settings,query,TODAY)
            return (perf_counter()-wall,thread_time()-cpu)

    with ThreadPoolExecutor(max_workers=2) as pool:
        for index in range(samples):
            order = tuple(operations)
            for name in (order if index%2==0 else order[::-1]):
                start = Barrier(2)
                work = [pool.submit(run,operations[name],start) for _ in range(2)]
                measurements[name].extend(task.result() for task in work)
    return {name:{'pairs':samples,'completed':len(rows),
                  'wall_s':distribution([wall for wall,_ in rows]),
                  'cpu_s':distribution([cpu for _,cpu in rows])} for name,rows in measurements.items()}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('baseline')
    parser.add_argument('--samples',type=int,default=20)
    parser.add_argument('--pairs',type=int,default=0)
    args = parser.parse_args()
    baseline,_ = baseline_modules(args.baseline)
    for months,density in ((12,1000),(36,250)):
        print(json.dumps(compare(baseline,months,density,args.samples,args.pairs)),flush=True)


if __name__ == '__main__':
    main()
