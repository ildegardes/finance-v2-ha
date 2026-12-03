"""Isolated read snapshots across concurrent changes and request cancellation."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from threading import Event
import unittest
from unittest.mock import patch

from finance_v2 import open_finance_adjusted as adjusted
from finance_v2.db import connect
from finance_v2.open_finance import SyncError
import test_open_finance_adjusted as acceptance


class Stage31Concurrency(unittest.TestCase):
    def setUp(self):
        self.fixture = acceptance.ProjectionTests('test_a_monthly_projection_and_single_account_transfer')
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.setUp()

    def read(self):
        return self.fixture.read(diagnostics='1')

    def change_after_capture(self, change):
        before = self.read()
        ready, committed = Event(), Event()
        original = adjusted.load_snapshot

        def pause(*args, **kwargs):
            snapshot = original(*args, **kwargs)
            ready.set()
            if not committed.wait(5):
                raise AssertionError('Concurrent writer did not complete')
            return snapshot

        with ThreadPoolExecutor(max_workers=1) as executor, patch.object(adjusted,'load_snapshot',pause):
            pending = executor.submit(self.read)
            try:
                self.assertTrue(ready.wait(5))
                change()
            finally:
                committed.set()
            self.assertEqual(pending.result(timeout=5),before)
        after = self.read()
        self.assertNotEqual(before['snapshot'],after['snapshot'])
        return before,after

    def test_after_synthetic_sync(self):
        self.change_after_capture(self.fixture.case.fixture.sync)

    def test_after_manual_classification(self):
        self.fixture.transaction('unclassified','25')
        before,after = self.change_after_capture(
            lambda: self.fixture.case.label('unclassified','EXPENSE','Despesa sintética')
        )
        self.assertEqual(before['currencies']['BRL']['pending_outgoing'],'25')
        self.assertEqual(after['currencies']['BRL']['net_consumption'],'25')

    def test_after_confirmation(self):
        observed = self.fixture.transaction('match','20','EXPENSE')
        local = self.fixture.official_expense(2000)
        before,after = self.change_after_capture(
            lambda: self.fixture.link('MANUAL_IMPORT',observed,local,'20')
        )
        self.assertEqual(before['currencies']['BRL']['net_consumption'],'40.00')
        self.assertEqual(after['currencies']['BRL']['net_consumption'],'20')

    def test_cancelled_query_releases_snapshot(self):
        self.fixture.transaction('posted','13','EXPENSE')
        query = {'start':['2026-10-01'],'end':['2026-10-31'],'diagnostics':['1']}
        with closing(connect(self.fixture.case.db)) as db:
            with patch.object(adjusted,'PROJECTION_SECONDS',-1), self.assertRaises(SyncError) as failure:
                adjusted.query_report(db,self.fixture.case.settings,query,acceptance.TODAY)
            self.assertEqual(failure.exception.code,'QUERY_BUDGET_EXCEEDED')
            self.assertFalse(db.in_transaction)
            actual = adjusted.query_report(db,self.fixture.case.settings,query,acceptance.TODAY)
        self.assertEqual(actual,self.read())
