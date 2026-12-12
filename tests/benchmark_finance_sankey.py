"""Time Sankey and canonical cards over the same disposable observations."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
from math import ceil
from pathlib import Path
from statistics import median
from time import perf_counter, process_time

from benchmark_open_finance_adjusted import peak_mib, seed
from finance_v2.db import connect
from finance_v2.finance_sankey import query_sankey
from finance_v2.open_finance_reconciliation_audit import query_audit
from finance_v2.open_finance_adjusted import query_report
from test_open_finance_adjusted import ProjectionTests, TODAY


def io():
    try:
        values = dict(line.split(': ',1) for line in Path('/proc/self/io').read_text().splitlines())
        return {key:int(values[key]) for key in ('read_bytes','write_bytes')}
    except OSError:
        return {}


def timings(run, samples, workers=1):
    def run_one(_):
        started = perf_counter()
        try:
            run()
        except Exception as error:
            return (perf_counter() - started) * 1000, getattr(error, 'code', type(error).__name__)
        return (perf_counter() - started) * 1000, None
    wall, cpu = perf_counter(), process_time()
    initial_io = io()
    if workers == 1:
        results = list(map(run_one, range(samples)))
    else:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            results = list(pool.map(run_one, range(samples)))
    measured = sorted(ms for ms, error in results if error is None)
    return {'samples': samples, 'workers': workers, 'p50_ms': round(median(measured), 2) if measured else None,
            'p95_ms': round(measured[ceil(.95 * len(measured)) - 1], 2) if measured else None,
            'p99_ms': round(measured[ceil(.99 * len(measured)) - 1], 2) if measured else None,
            'max_ms': round(max(measured), 2) if measured else None,
            'disk_io_bytes': {key:value-initial_io[key] for key,value in io().items() if key in initial_io},
            'errors': sorted(error for _, error in results if error is not None), 'peak_rss_mib': peak_mib(),
            'cpu_ms': round((process_time()-cpu)*1000, 2), 'wall_ms': round((perf_counter()-wall)*1000, 2)}


def run_benchmark(months, per_month, samples, stress):
    fixture = ProjectionTests()
    try:
        fixture.setUp()
        _, initial, records, _ = seed(fixture, months, per_month)
        scope = {key: initial[key] for key in ('start', 'end', 'currency')}

        def execute(operation, **extra):
            with closing(connect(fixture.case.db)) as db:
                return operation(db, fixture.case.settings, {key: [value] for key, value in
                                 {**scope, **extra}.items()}, TODAY)

        jobs = {'cards': lambda: execute(query_report, view='cards'),
                'economic': lambda: execute(query_sankey, mode='economic'),
                'details': lambda: execute(query_sankey, mode='details', page='2', page_size='25'),
                'audit': lambda: execute(query_audit, page_size='25'),
                'comparison': lambda: execute(query_sankey, mode='comparison',
                                              a_start='2026-10-01', a_end='2026-10-31')}
        print(json.dumps({'months': months, 'fixture_resource_rows': records, 'per_month': per_month}))
        for name, run in jobs.items():
            print(json.dumps({'months': months, 'operation': name, 'scenario': 'first_call', **timings(run, 1)}))
            print(json.dumps({'months': months, 'operation': name, 'scenario': 'repeated', **timings(run, samples)}))
        if stress:
            for name in ('economic','audit'):
                print(json.dumps({'months':months,'operation':name,'scenario':'concurrent_reads',
                                  **timings(jobs[name],stress,workers=4)}))
    finally:
        fixture.doCleanups()


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--samples', type=int, default=12)
    parser.add_argument('--per-month', type=int, default=60)
    parser.add_argument('--stress', type=int, default=100)
    args = parser.parse_args()
    for span in (1, 12, 36):
        run_benchmark(span,args.per_month,args.samples,args.stress)
