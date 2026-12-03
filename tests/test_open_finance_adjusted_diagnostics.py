"""Synthetic coverage, payment uncertainty and traceability on the adjusted contract."""
from dataclasses import replace
from decimal import Decimal
import json
import unittest

import test_open_finance_adjusted as fixture

D=Decimal
BASIS=dict.fromkeys(('previous_balance','refinanced_principal','new_charges','credits'),'0')


class DiagnosticsTests(unittest.TestCase):
    def setUp(self):
        self.fixture=fixture.ProjectionTests('test_a_monthly_projection_and_single_account_transfer')
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.setUp()

    def report(self,**scope):
        return self.fixture.read(**{**scope,'diagnostics':'1'})

    def test_monetary_bridge_reconciles_month_year_and_card_trace(self):
        self.fixture.test_a_monthly_projection_and_single_account_transfer()
        month=self.report()
        year=self.report(start='2026-01-01',end='2026-12-31')
        for data in (month,year):
            bridge=data['diagnostics']['bridge']['BRL']
            self.assertEqual(D(bridge['incoming']['delta']),-85000)
            self.assertEqual(D(bridge['outgoing']['delta']),-85000)
            self.assertEqual({D(row['unexplained_delta']) for row in bridge.values()},{D(0)})
            labels={component['code'] for component in bridge['outgoing']['components']}
            self.assertEqual(labels,{'BANK_EXCLUDED','BANK_SUPPRESSED','CARD_BILL_DUE'})
            self.assertEqual(data['currencies']['BRL']['available_result'],'4000')
        fact=next(item for item in month['items'] if item['rule']=='BILL_PAYMENT_DUPLICATE')
        self.assertEqual(fact['invoice_due_date'],'2026-10-20')
        self.assertEqual(fact['original_amount'],'6000')
        self.assertTrue(fact['link_id'])

    def test_coverage_states_currency_dates_and_residual(self):
        f=self.fixture
        proven=f.bill('proven','1000')
        f.link('BILL_BASIS',proven,components=BASIS)
        f.transaction('p1','1000','EXPENSE',account='account-CREDIT',bill='proven')
        incomplete=f.bill('partial','180')
        f.link('BILL_BASIS',incomplete,components=BASIS)
        f.transaction('part','120','EXPENSE',account='account-CREDIT',bill='partial')
        empty=f.bill('empty','200')
        f.link('BILL_BASIS',empty,components=BASIS)
        excessive=f.bill('over','70')
        f.link('BILL_BASIS',excessive,components=BASIS)
        f.transaction('extra','90','EXPENSE',account='account-CREDIT',bill='over')
        f.bill('other','60')
        f.transaction('other','40','EXPENSE',account='account-CREDIT',bill='other',currency='USD',day='2026-10-29')
        f.bill('undetermined','20')
        f.transaction('unknown','20',account='account-CREDIT',bill='undetermined')
        data=self.report()
        coverage=data['diagnostics']['coverage']
        rows={row['reference'][-1]:row for row in coverage['items']}
        self.assertEqual(rows['proven']['state'],'FULL')
        self.assertEqual(rows['partial']['state'],'PARTIAL')
        self.assertEqual(rows['partial']['residual'],'60')
        self.assertEqual(rows['empty']['state'],'NO_DETAIL')
        self.assertIsNone(rows['empty']['detailed_value'])
        self.assertEqual(rows['empty']['residual'],'200')
        self.assertEqual(rows['over']['residual'],'-20')
        self.assertEqual(rows['over']['state'],'DIVERGENT')
        self.assertIsNone(rows['other']['detailed_value'])
        self.assertEqual(rows['other']['currency_issues'],1)
        self.assertEqual(rows['other']['temporal_issues'],1)
        self.assertEqual(rows['undetermined']['undetermined_classifications'],1)
        self.assertIn('BILL_NEGATIVE_RESIDUAL',data['quality']['by_reason'])
        residual=next(item for item in data['items'] if item['rule']=='BILL_RESIDUAL' and item['amount']=='200')
        self.assertEqual(residual['original_amount'],'200')

    def test_payment_policies_keep_provisional_and_hidden_amounts_visible(self):
        f=self.fixture
        f.transaction('standalone','30','CARD_PAYMENT')
        before=self.report()
        self.assertEqual(before['currencies']['BRL']['pending_outgoing'],'30')
        self.assertEqual(before['diagnostics']['payments']['policy_comparison']['BRL']['current_provisional'],'30')
        bill=f.bill('residual','180')
        f.link('BILL_BASIS',bill,components=BASIS)
        unlinked=self.report()
        options=unlinked['diagnostics']['payments']['policy_comparison']['BRL']
        self.assertEqual(options['inclusion_total'],'30')
        self.assertEqual(options['exclusion_total'],'0')
        self.assertEqual(options['separate_undetermined_total'],'30')
        self.assertEqual(options['current_outside_adjusted'],'30')
        self.assertEqual(unlinked['diagnostics']['payments']['items'][0]['status'],'UNLINKED')
        self.assertEqual(unlinked['diagnostics']['bridge']['BRL']['outgoing']['unexplained_delta'],'0')
        f.link('BILL_PAYMENT',['OF_TRANSACTION','bank-test','account-BANK','standalone'],bill,'15')
        report=self.report()
        row=report['diagnostics']['payments']['items'][0]
        self.assertEqual((row['status'],row['linked_amount'],row['unlinked_amount'],row['included_as_pending']),('PARTIAL_LINK','15','15','15'))

    def test_filters_distinguish_cards_institutions_and_months(self):
        f=self.fixture
        f.bill('october','110')
        f.resource('accounts','','second-card',{'name':'Segundo cartão sintético','type':'CREDIT','currencyCode':'BRL'})
        f.resource('bills','second-card','november',{'id':'november','totalAmount':'160','totalAmountCurrencyCode':'BRL','dueDate':'2026-11-09'})
        f.case.write("""INSERT INTO of_connections(id,institution,enabled,binding_hash,updated_at)
                       VALUES ('second-bank','Banco B',1,?,?)""",('a'*64,'2026-10-05T12:00:00Z'))
        f.case.write("""INSERT INTO of_sync_runs(id,connection_id,actor,started_at,finished_at,state)
                       VALUES('aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa','second-bank','fixture','2026-10-05T12:00:00Z',
                       '2026-10-05T12:00:00Z','SUCCEEDED')""")
        account=json.dumps({'id':'bankb-card','type':'CREDIT','currencyCode':'BRL'})
        f.case.write("""INSERT INTO of_resource_records VALUES('second-bank','accounts','','bankb-card',?,?,'PRESENT',
                        'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa','aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa','2026-10-05T12:00:00Z')""",
                        (account,'c'*64))
        payload=json.dumps({'id':'b10','totalAmount':'55','totalAmountCurrencyCode':'BRL','dueDate':'2026-10-19'})
        f.case.write("""INSERT INTO of_resource_records VALUES('second-bank','bills','bankb-card','b10',?,?,'PRESENT',
                       'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa','aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa','2026-10-05T12:00:00Z')""",
                       (payload,'b'*64))
        extra=replace(f.case.settings.pluggy_connections[0],id='second-bank',institution='Banco B')
        f.case.settings=replace(f.case.settings,pluggy_connections=(*f.case.settings.pluggy_connections,extra))
        result=self.report(start='2026-01-01',end='2026-12-31')['diagnostics']['coverage']
        self.assertEqual(result['summary']['invoice_count'],3)
        self.assertEqual(len(result['dimensions']['card']),3)
        self.assertEqual(len(result['dimensions']['institution']),2)
        self.assertEqual({x['key'][0]:x['invoice_count'] for x in result['dimensions']['month']},{'2026-10':2,'2026-11':1})
        scoped=self.report(start='2026-01-01',end='2026-12-31',connection_id='second-bank')['diagnostics']['coverage']
        self.assertEqual(scoped['summary']['invoice_count'],1)

    def test_empty_history_has_no_numeric_value_coverage(self):
        report=self.report()
        summary=report['diagnostics']['coverage']['summary']
        self.assertEqual(summary['invoice_count'],0)
        self.assertIsNone(summary['quantified_record_ratio'])
        self.assertIsNone(summary['fully_detailed_invoice_ratio'])
        self.assertEqual(summary['financial_coverage'],{})
        self.assertFalse(report['coverage']['period_completeness_established'])

    def test_repeated_synthetic_import_preserves_result_and_bill_counts(self):
        f=self.fixture
        f.case.fixture.sync()
        first=self.report()
        f.case.fixture.sync()
        repeated=self.report()
        self.assertEqual(first['currencies'],repeated['currencies'])
        self.assertEqual(first['diagnostics']['coverage']['summary'],repeated['diagnostics']['coverage']['summary'])
        self.assertEqual(first['total'],repeated['total'])
