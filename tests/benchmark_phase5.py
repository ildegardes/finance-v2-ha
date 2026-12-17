"""Synthetic pilot benchmark. Compare paired legacy reads to the shared overview."""
from contextlib import closing
from math import ceil
from time import perf_counter
import json
from benchmark_open_finance_adjusted import seed, ProjectionTests, TODAY, peak_mib, connect, query_report
from finance_v2.open_finance_adjusted import overview


def run(months, count=20):
    case = ProjectionTests()
    try:
        case.setUp()
        _, _, records, _ = seed(case, months, ceil(2000/months))
        for label in ('paired','overview'):
            times = []
            statements = 0
            def trace(_):
                nonlocal statements
                statements += 1
            for _ in range(count):
                start = perf_counter()
                with closing(connect(case.case.db)) as db:
                    db.set_trace_callback(trace)
                    params = {'start':['2026-12-01'],'end':[TODAY],'currency':['BRL']}
                    if label=='paired':
                        for first in ('2026-12-01','2026-07-01'):
                            query_report(db,case.case.settings,{**params,'start':[first],'view':['cards']},TODAY)
                    else:
                        overview(db,case.case.settings,params,TODAY)
                times.append((perf_counter()-start)*1000)
            times.sort()
            print(json.dumps(dict(months=months,records=records,method=label,samples=count,
                ms={str(p):round(times[ceil(p*count/100)-1],1) for p in (50,95,99)},
                statements=statements/count,process_peak_mib=peak_mib())),flush=True)
    finally:
        case.doCleanups()


if __name__=='__main__':
    for window in (1,12,36):
        run(window)
