"""Reproduce Phase 3.1 lookup costs with disposable SQLite and synthetic observations."""
import argparse
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor
import cProfile
import json
import platform
import pstats
import sys
from threading import Barrier
from time import perf_counter, process_time, thread_time
import tracemalloc

from finance_v2.db import connect
from finance_v2.open_finance import SyncError
from finance_v2.open_finance_adjusted import Filters, financial_preview, query_report, report
from finance_v2.open_finance_adjusted_sources import PROJECTION_SECONDS, load_snapshot
from finance_v2.open_finance_query import read_view
from benchmark_open_finance_adjusted import peak_mib, seed
from benchmark_open_finance_stage3 import distribution
from test_open_finance_adjusted import ProjectionTests, TODAY


MODES = ('summary', 'hierarchy', 'page', 'diagnostics', 'preview', 'digest', 'cards', 'facts')
STAGES = {
    'snapshot': ('open_finance_adjusted_sources.py:', 'load_snapshot'),
    'sqlite_execute': ('sqlite', 'execute'),
    'sqlite_fetch': ('sqlite', 'fetchall'),
    'deserialize': ('json', 'loads'),
    'classification': ('open_finance_classification.py:', 'classification_contract'),
    'classification_input': ('open_finance_classification.py:', 'from_observation'),
    'classification_row': ('open_finance_classification.py:', 'from_row'),
    'payload_decode': ('decoder.py:', 'decode'),
    'rules': ('open_finance_classification.py:', 'classify'),
    'rule_predicates': ('open_finance_classification.py:', 'matches'),
    'source_indexes': ('open_finance_adjusted_sources.py:', '_provider'),
    'reconciliation': ('open_finance_reconciliation.py:', 'accepted_links'),
    'fact_construction': ('open_finance_adjusted_facts.py:', 'build'),
    'card_appropriation': ('open_finance_adjusted_facts.py:', '_card_date'),
    'residual': ('open_finance_adjusted_facts.py:', '_report_budget'),
    'filters': ('open_finance_adjusted.py:', 'matches'),
    'aggregation': ('open_finance_adjusted.py:', 'add'),
    'hierarchy': ('open_finance_adjusted.py:', '_hierarchy'),
    'diagnostics': ('open_finance_adjusted_diagnostics.py:', 'diagnose'),
    'bridge': ('open_finance_adjusted_diagnostics.py:', '_bridge'),
    'page_order': ('open_finance_adjusted.py:', '_page_facts'),
    'trace': ('open_finance_adjusted.py:', '_traced'),
    'json_response': ('benchmark_open_finance_stage31.py:', 'wire'),
    'preview': ('open_finance_adjusted.py:', 'financial_preview'),
    'digest': ('open_finance_reconciliation.py:', 'snapshot_token'),
}


def wire(result):
    return len(json.dumps(result, ensure_ascii=True, separators=(',', ':')).encode())


def operation(case, db, scope, saved, mode):
    query = {key: [scope[key]] for key in ('start', 'end', 'currency')}
    query.update({key:[scope[key]] for key in ('connection_id','account_id') if key in scope})
    if mode in ('cards','facts'):
        query['view']=[mode]
    if mode == 'diagnostics':
        query['diagnostics'] = ['1']
    if mode == 'page':
        query.update(page=['2'], page_size=['200'])
    if mode in ('hierarchy', 'page', 'diagnostics', 'cards', 'facts'):
        return query_report(db, case.settings, query, TODAY)
    with read_view(db, seconds=PROJECTION_SECONDS) as deadline:
        if mode == 'summary':
            snapshot = load_snapshot(db, case.settings, TODAY, deadline)
            return report(snapshot, Filters.from_query(query), include_detail=False)
        _, plan = case.admin._plan(db, {**saved, 'scope': scope})
        return financial_preview(db, case.settings, TODAY, scope, plan, deadline=deadline,
                                 token_only=mode == 'digest')


def metrics(case, scope, saved, mode, samples):
    wall, cpu, errors, statements, sizes = [], [], [], [], []
    with closing(connect(case.db)) as db:
        for _ in range(samples):
            count = 0
            def trace(_):
                nonlocal count
                count += 1
            db.set_trace_callback(trace)
            start, processor = perf_counter(), process_time()
            try:
                sizes.append(wire(operation(case, db, scope, saved, mode)))
                wall.append(perf_counter() - start)
            except SyncError as error:
                errors.append(error.code)
            finally:
                cpu.append(process_time() - processor)
                statements.append(count)
                db.set_trace_callback(None)
    return {'mode':mode, 'attempts':samples, 'completed':len(wall), 'wall_s':distribution(wall),
            'cpu_s':distribution(cpu), 'errors':errors, 'statements':sorted(set(statements)),
            'response_bytes':sorted(set(sizes)), 'rss_mib':peak_mib()}


def profile(case, scope, saved, mode):
    profiler = cProfile.Profile()
    with closing(connect(case.db)) as db:
        try:
            profiler.runcall(lambda: wire(operation(case, db, scope, saved, mode)))
        except SyncError as error:
            return {'profile_mode':mode, 'error':error.code}
    stats = pstats.Stats(profiler)
    functions = [(pstats.func_std_string(key),*value[:4]) for key,value in stats.stats.items()]
    stages = {}
    for stage,(module,name) in STAGES.items():
        selected = [(key,calls,own,total) for key,_,calls,own,total in functions if module in key and
                    (key.endswith(f'({name})') or (module=='sqlite' and name in key))]
        stages[stage] = [{'function':key,'calls':calls,'own_s':own,'cumulative_s':total}
                         for key,calls,own,total in selected]
    hot = sorted(functions,key=lambda row:row[3],reverse=True)[:25]
    return {'profile_mode':mode, 'total_s':stats.total_tt, 'calls':stats.total_calls, 'stages':stages,
            'own_top':hot}


def allocations(case, scope, saved):
    with closing(connect(case.db)) as db:
        tracemalloc.start(1)
        try:
            result = operation(case, db, scope, saved, 'diagnostics')
            snapshot = tracemalloc.take_snapshot()
            current,peak = tracemalloc.get_traced_memory()
            locations = [{'location':str(stat.traceback[0]),'bytes':stat.size,'blocks':stat.count}
                         for stat in snapshot.statistics('lineno')[:15]]
            return {'retained_bytes':current,'peak_traced_bytes':peak,'retained_top':locations,
                    'response_items':len(result['items']),'matching_facts':result['total'],
                    'hierarchy_groups':result['hierarchy']['total']}
        except SyncError as error:
            return {'error':error.code}
        finally:
            tracemalloc.stop()


def concurrent(case,scope,saved,samples):
    month = {**scope,'start':scope['end'][:7]+'-01'}
    bank = {**scope,'connection_id':'bank-test','account_id':'account-BANK'}
    card = {**scope,'connection_id':'bank-test','account_id':'account-CREDIT'}
    scenarios = {
        'annual_identical': ((scope,'diagnostics'),(scope,'diagnostics')),
        'annual_distinct': ((bank,'diagnostics'),(card,'diagnostics')),
        'annual_month': ((scope,'diagnostics'),(month,'diagnostics')),
        'annual_preview': ((scope,'diagnostics'),(scope,'preview')),
    }

    def task(pair,start):
        with closing(connect(case.db)) as db:
            start.wait(timeout=10)
            wall,cpu = perf_counter(),thread_time()
            try:
                query,mode = pair
                wire(operation(case,db,query,saved,mode))
                return perf_counter()-wall,thread_time()-cpu,None
            except SyncError as error:
                return perf_counter()-wall,thread_time()-cpu,error.code

    with ThreadPoolExecutor(max_workers=2) as executor:
        for name,pair in scenarios.items():
            groups = [[],[]]
            batches = []
            for _ in range(samples):
                start,wall = Barrier(2),perf_counter()
                futures = [executor.submit(task,query,start) for query in pair]
                for group,future in zip(groups,futures):
                    group.append(future.result())
                batches.append(perf_counter()-wall)
            yield {'pair':name, 'pairs':samples, 'batch_s':distribution(batches),'rss_mib':peak_mib(),
                   'queries':[{'attempts':len(group),'completed':sum(error is None for _,_,error in group),
                               'wall_s':distribution([wall for wall,_,error in group if error is None]),
                               'cpu_s':distribution([cpu for _,cpu,_ in group]),
                               'errors':[error for _,_,error in group if error]} for group in groups]}


def varied(fixture):
    fixture.resource('accounts','','variant-bank',{'name':'Conta extra','type':'BANK','currencyCode':'BRL'})
    fixture.resource('accounts','','variant-card',{'name':'Cartão extra','type':'CREDIT','currencyCode':'BRL'})
    for i in range(12):
        fixture.transaction(f'automatic-{i}','100','AUTOMATIC_APPLICATION',account='variant-bank')
    fixture.transaction('unlinked-variant','80','CARD_PAYMENT',account='variant-bank')
    bill = fixture.bill('partial-variant','240')
    fixture.link('BILL_BASIS',bill,components=dict.fromkeys(
        ('previous_balance','refinanced_principal','new_charges','credits'),'0'))
    fixture.transaction('partial-variant','120','EXPENSE',account='account-CREDIT',bill='partial-variant')
    fixture.transaction('credit-variant','20','REVERSAL','CREDIT',account='account-CREDIT',bill='partial-variant')
    for index in range(3):
        fixture.case.request('rule',{'revision':0,'rule':fixture.case.customize(
            f'Termo variante {index}',category=f'Categoria {index}')})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--months', type=int, nargs='+', default=[1, 3, 12, 36])
    parser.add_argument('--per-month', type=int, default=250)
    parser.add_argument('--samples', type=int, default=12)
    parser.add_argument('--modes', choices=MODES, nargs='+', default=MODES[:-2])
    parser.add_argument('--profile', action='store_true')
    parser.add_argument('--pairs', type=int, default=0, help='Number of pairs for each concurrent annual scenario')
    parser.add_argument('--varied', action='store_true', help='Include more products, rules and uncertain records')
    parser.add_argument('--allocations', action='store_true')
    args = parser.parse_args()
    for months in args.months:
        fixture = ProjectionTests('test_a_monthly_projection_and_single_account_transfer')
        fixture.setUp()
        try:
            if args.varied:
                varied(fixture)
            saved,scope,rows,decisions = seed(fixture,months,args.per_month)
            context = {'months':months,'resources':rows,'decisions':decisions,'machine':platform.machine(),
                       'python':sys.version.split()[0],'varied':args.varied}
            for mode in args.modes:
                if args.samples:
                    print(json.dumps({**context,**metrics(fixture.case,scope,saved,mode,args.samples)}),flush=True)
                if args.profile:
                    print(json.dumps({**context,**profile(fixture.case,scope,saved,mode)}),flush=True)
            if args.pairs and months==12:
                for paired in concurrent(fixture.case,scope,saved,args.pairs):
                    print(json.dumps({**context,**paired}),flush=True)
            if args.allocations:
                print(json.dumps({**context,'allocations':allocations(fixture.case,scope,saved)}),flush=True)
        finally:
            fixture.doCleanups()


if __name__ == '__main__':
    main()
