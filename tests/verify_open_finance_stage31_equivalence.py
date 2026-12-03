"""Compare complete public results against the Phase 3 source on the same synthetic database."""
import argparse
from collections import Counter
import importlib
import importlib.util
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from finance_v2 import open_finance_adjusted as candidate
from finance_v2 import open_finance_classification_admin as candidate_admin
from finance_v2.open_finance_query import read_view
import test_open_finance_adjusted as acceptance
import test_open_finance_adjusted_diagnostics as coverage
from benchmark_open_finance_adjusted import seed


def baseline_modules(source):
    name = 'approved_finance_v2'
    package = Path(source) / 'finance-v17/src/finance_v2'
    spec = importlib.util.spec_from_file_location(name,package/'__init__.py',submodule_search_locations=[str(package)])
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return (importlib.import_module(f'{name}.open_finance_adjusted'),
            importlib.import_module(f'{name}.open_finance_classification_admin'))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('baseline',help='Worktree of Phase 3 at 4383320')
    args = parser.parse_args()
    baseline,baseline_admin = baseline_modules(args.baseline)
    counts = Counter()
    current_preview = candidate.financial_preview
    current_plan = candidate_admin.ClassificationAdmin._plan

    def compare_query(db,settings,query,today):
        # Keep both captures in the same read transaction, even if another test commits.
        from finance_v2.open_finance_adjusted_sources import load_snapshot
        with read_view(db,seconds=10) as deadline:
            sources = load_snapshot(db,settings,today,deadline)
            actual = candidate.report(sources,candidate.Filters.from_query(query))
            original = baseline.load_snapshot(db,settings,today,deadline)
            expected = baseline.report(original,baseline.Filters.from_query(query))
        if actual != expected:
            raise AssertionError(('adjusted',query,sorted(k for k in actual.keys()|expected.keys()
                                                          if actual.get(k)!=expected.get(k))))
        counts['full_adjusted_contract'] += 1
        return actual

    def compare_preview(db,settings,today,scope,plan,filters=None,deadline=None,*,token_only=False):
        # Preview and apply already call this inside their read or write transaction.
        actual = current_preview(db,settings,today,scope,plan,filters,deadline,token_only=token_only)
        expected = baseline.financial_preview(db,settings,today,scope,plan,filters,deadline,token_only=token_only)
        if actual != expected:
            raise AssertionError(('financial_preview',scope,token_only))
        counts['financial_digest_only' if token_only else 'financial_preview'] += 1
        return actual

    def compare_plan(admin,db,body):
        actual = current_plan(admin,db,body)
        expected = baseline_admin.ClassificationAdmin(admin.service)._plan(db,body)
        if actual != expected:
            raise AssertionError('classification plan, evidence or digest')
        counts['classification_plan'] += 1
        return actual

    with patch.object(acceptance,'query_report',compare_query), \
         patch.object(candidate,'query_report',compare_query), \
         patch.object(candidate,'financial_preview',compare_preview), \
         patch.object(candidate_admin.ClassificationAdmin,'_plan',compare_plan):
        modules = (acceptance,coverage)
        loader = unittest.defaultTestLoader
        suite = unittest.TestSuite(loader.loadTestsFromModule(module) for module in modules)
        success = unittest.TextTestRunner(verbosity=1).run(suite).wasSuccessful()
        if not success:
            raise SystemExit(1)
        fixture = acceptance.ProjectionTests('test_a_monthly_projection_and_single_account_transfer')
        fixture.setUp()
        try:
            _,scope,_,_ = seed(fixture,12,250)
            combinations = [
                {}, {'diagnostics':'1'}, {'page':'2','page_size':'13'},
                {'page':'99','page_size':'200'}, {'page':'99999999','page_size':'200'},
                {'disposition':'excluded'}, {'disposition':'suppressed'},
                {'currency':'USD','diagnostics':'1'}, {'ticker':'UNKN9'},
                {'category':'Categoria EXPENSE','subcategory':'__missing__'},
                {'connection_id':'bank-test','card_id':'account-CREDIT','diagnostics':'1'},
                {'connection_id':'bank-test','account_id':'account-BANK','history':'1'},
                {'nature':'EXPENSE','group':'consumption','diagnostics':'1'},
            ]
            for filters in combinations:
                fixture.read(start=scope['start'],end=scope['end'],**filters)
        finally:
            fixture.doCleanups()
    print(json.dumps(dict(counts),sort_keys=True))


if __name__ == '__main__':
    main()
