"""Canonical cards, linked detail and financial batch confirmation."""
from decimal import Decimal
import unittest

from finance_v2.open_finance import SyncError
import test_open_finance_adjusted as acceptance


class CashCardsTests(unittest.TestCase):
    def setUp(self):
        self.fixture = acceptance.ProjectionTests('test_a_monthly_projection_and_single_account_transfer')
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.setUp()

    def test_cards_are_additive_and_trace_the_same_net_amount(self):
        f = self.fixture
        f.test_a_monthly_projection_and_single_account_transfer()
        baseline = f.read()
        report = f.read(view='cards')
        self.assertEqual(report['currencies'],baseline['currencies'])
        self.assertEqual(report['snapshot'],baseline['snapshot'])
        self.assertEqual(report['items'],[])
        inflow,outflow = report['cards']
        self.assertEqual((inflow['total'],outflow['total']),('26000','22000'))
        self.assertEqual((inflow['excluded_amount'],outflow['excluded_amount']),('85000','85000'))
        parent = next(row for row in report['hierarchy']['categories'] if row['category']=='purchase-bank')
        self.assertEqual(parent['denominator'],'net_consumption')
        detail = f.read(view='facts',snapshot=report['snapshot'],disposition='included',**parent['drilldown'])
        self.assertEqual(detail['totals'],{'BRL':parent['amount']})
        fact = detail['items'][0]
        self.assertEqual(fact['movement']['external_id'],'purchase-bank')
        self.assertEqual(fact['amount'],'8000')
        ignored = f.read(view='facts',direction='outgoing',disposition='excluded',snapshot=report['snapshot'])
        self.assertEqual(ignored['totals'],{'BRL':'85000'})
        self.assertNotIn('payment',[row.get('movement',{}).get('external_id') for row in ignored['items']])

    def test_quality_and_unknown_denominator_keep_distinct_values(self):
        f = self.fixture
        f.transaction('usd-pending','50',currency='USD')
        f.transaction('bad','unknown')
        f.transaction('pending','5')
        report = f.read(view='cards')
        self.assertEqual(report['quality']['by_reason']['AMOUNT_UNKNOWN'],1)
        usd = next(card for card in report['cards'] if card['currency']=='USD' and card['direction']=='outgoing')
        pending = next(group for group in usd['groups'] if group['group']=='pending_outgoing')
        self.assertEqual((usd['total'],pending['amount'],pending['count']),('50','50',1))
        self.assertEqual(report['currencies']['USD']['effective_income'],'0')
        usd_in = next(card for card in report['cards'] if card['currency']=='USD' and card['direction']=='incoming')
        self.assertTrue(all(group['ratio'] is None for group in usd_in['groups']))

    def test_detail_rejects_obsolete_snapshot_before_page_is_returned(self):
        f = self.fixture
        f.transaction('posted','21','EXPENSE')
        token = f.read(view='cards')['snapshot']
        f.transaction('new','1','EXPENSE')
        with self.assertRaises(SyncError) as error:
            f.read(view='facts',snapshot=token,direction='outgoing')
        self.assertEqual(error.exception.code,'PROJECTION_STALE')
        self.assertEqual(f.read(view='facts',direction='outgoing')['totals'],{'BRL':'22'})

    def test_financial_selection_confirmation_is_atomic_and_idempotent(self):
        f = self.fixture
        for key in ('one','two'):
            f.transaction(key,'20')
        scope = {'start':'2026-10-01','end':'2026-10-31','currency':'BRL'}
        body = {'selection':[{'identity':f.case.identity(key),'event':None} for key in ('one','two')],
                'decision':{'participation':'EXCLUDE','exclusion_reason':'Ajuste sintético'},'projection':scope}
        first = f.case.request('batch_preview',body)
        self.assertEqual(first['adjusted']['before']['currencies']['BRL']['adjusted_outgoing'],'40')
        self.assertEqual(first['adjusted']['after']['currencies']['BRL']['adjusted_outgoing'],'0')
        apply = {**body,'digest':first['digest'],'financial_digest':first['financial_digest'],'confirmed':True}
        f.transaction('unrelated','3','EXPENSE')
        with self.assertRaises(SyncError) as error:
            f.case.request('batch_apply',apply)
        self.assertEqual(error.exception.code,'CLASSIFICATION_STALE')
        self.assertEqual(Decimal(f.totals()['adjusted_outgoing']),43)
        second = f.case.request('batch_preview',body)
        apply.update(digest=second['digest'],financial_digest=second['financial_digest'])
        result = f.case.request('batch_apply',apply)
        self.assertEqual(result['applied'],2)
        self.assertTrue(f.case.request('batch_apply',apply)['replayed'])
        self.assertEqual(f.totals()['adjusted_outgoing'],'3')
        self.assertEqual(f.case.request('undo',{'id':result['id'],'confirmed':True})['restored'],2)
        self.assertEqual(f.totals()['adjusted_outgoing'],'43')
