"""Read-only audit, authenticated correction and regression patterns."""
from dataclasses import replace
from decimal import Decimal
import unittest

from finance_v2.open_finance_adjusted import Filters
from finance_v2.open_finance_adjusted_sources import Bill, Snapshot, Source
from finance_v2.open_finance_reconciliation import Allocations, definition
from finance_v2.open_finance_reconciliation_audit import investment_matches
import test_mcp_management as management
from test_open_finance_adjusted import STAMP


class ReconciliationAuditTests(unittest.TestCase):
    def setUp(self):
        self.harness = management.ManagementTests()
        self.addCleanup(self.harness.doCleanups)
        self.harness.setUp()
        self.fixture = self.harness.fixture
        self.case = self.fixture.case
        self.scope = {'start':'2026-09-01','end':'2026-12-31'}
        self.case.write("INSERT INTO categories(id,name,normalized_name,active) VALUES(900,'Cost center','cost center',1)")
        self.case.write("INSERT INTO accounts(id,name,active) VALUES(900,'Local checking',1)")

    def manual(self, description, cents, paid, original=None):
        self.case.write("""INSERT INTO expenses(description,amount_cents,expense_date,due_date,planned_payment_method,
                        category_id,account_id,lifecycle_state,created_at,updated_at)
                        VALUES (?,?,?,?,'PIX',900,900,'ACTIVE',?,?)""",
                        (description,cents,original or paid,original or paid,STAMP,STAMP))
        expense = self.case.sql('SELECT max(id) FROM expenses')[0][0]
        self.case.write("""INSERT INTO expense_payments(expense_id,amount_cents,paid_on,payment_method,account_id,source,correlation_id)
                           VALUES (?,?,?,'PIX',900,'MANUAL',?)""", (expense,cents,paid,'fixture-'+str(expense)))
        return ['EXPENSE_PAYMENT',str(self.case.sql('SELECT max(id) FROM expense_payments')[0][0])]

    def imported(self, key, description, amount, day, status='POSTED'):
        account = 'account-BANK'
        record = {'id':key,'accountId':account,'description':description,'amount':amount,'date':day,
                  'type':'DEBIT','currencyCode':'BRL','status':status}
        self.fixture.resource('transactions',account,key,record)
        self.case.request('manual',{'identity':self.case.identity(key),'event':None,
                                    'decision':{'category':'Synthetic','nature':'EXPENSE'}})
        return ['OF_TRANSACTION','bank-test',account,key]

    def audit(self, **options):
        return self.harness.tool('audit_reconciliation',{**self.scope, **options},token=management.READONLY)

    def test_exact_months_conflicts_and_consistency_without_writes(self):
        book_refs = set()
        for suffix,day in [('oct','2026-10-03'),('nov','2026-11-04'),('dec','2026-12-04')]:
            book_refs.add(tuple(self.manual('Velarium Services', 123456, day,
                                           '2026-10-05' if suffix=='oct' else day)))
            self.imported('service-'+suffix, 'PIX Velarium Services', '1234.56', day)
        self.manual('Atrium Residential', 75015, '2026-10-13')
        self.imported('atrium-diverging', 'Debit Atrium Residential', '792.27', '2026-10-13')
        self.manual('Atrium Residential', 79227, '2026-11-13')
        self.imported('atrium-exact', 'Debit Atrium Residential', '792.27', '2026-11-13')
        self.manual('Repeated Vendor', 2180, '2026-10-21')
        self.imported('repeated-1', 'PIX Repeated Vendor', '21.80', '2026-10-21')
        self.imported('repeated-2', 'PIX Repeated Vendor', '21.80', '2026-10-21')
        audit = self.audit(kind='MANUAL_IMPORT')
        self.assertEqual(audit['counts'],{'PREVIEWABLE':4,'REVIEW':1,'AMBIGUOUS':1})
        self.assertEqual(audit['by_currency']['BRL']['hypothetical_net'],'4495.95')
        self.assertEqual(audit['fact_integrity']['duplicate_ids'],0)
        previewable = [row for row in audit['items'] if row['status']=='PREVIEWABLE']
        self.assertTrue(book_refs <= {tuple(row['source']['reference']) for row in previewable})
        difference = next(row for row in audit['items'] if row['status']=='REVIEW')
        self.assertEqual(difference['alternatives'][0]['amount_difference'],'42.12')
        self.assertNotIn('proposal',difference)
        self.assertIsNone(next(row for row in audit['items'] if row['status']=='AMBIGUOUS')['impact'])
        pages = [self.audit(kind='MANUAL_IMPORT',page_size=25,page=index,snapshot=audit['snapshot'])
                 for index in (1,2)]
        self.assertEqual(pages[1]['pagination']['total'],6)
        self.assertFalse(pages[1]['items'])
        status, rest = self.fixture.call('reconciliation/audit',query={**self.scope,'kind':'MANUAL_IMPORT'})
        rest.pop('request_id',None)
        self.assertEqual(status,200)
        self.assertEqual(rest,audit)
        self.assertEqual(self.case.sql('SELECT count(*) FROM finance_projection_link_events')[0][0],0)
        self.assertEqual(self.harness.tool('audit_reconciliation',self.scope,token=management.LEGACY,status=403),'FORBIDDEN')
        self.imported('new-observation', 'Independent sample', '2.04', '2026-12-31')
        self.assertEqual(self.harness.tool('audit_reconciliation',{**self.scope,'snapshot':audit['snapshot']},
                         token=management.READONLY,status=409),'PROJECTION_STALE')

    def test_prior_confirmed_alias_surfaces_a_variable_occurrence_for_review(self):
        old_manual = self.manual('Residential community',62000,'2026-10-03')
        old_import = self.imported('old-administrator','PIX Cedar Administration','620.00','2026-10-03')
        self.fixture.link('MANUAL_IMPORT',old_import,old_manual,'620')
        self.manual('Residential community',64500,'2026-11-03')
        self.imported('new-administrator','PIX Cedar Administration','665.70','2026-11-04')
        report = self.audit(kind='MANUAL_IMPORT')
        candidate, = [row for row in report['items'] if row['status']=='REVIEW']
        self.assertEqual(candidate['reason'],'MANUAL_AMOUNT_DIVERGES')
        self.assertIn('PREVIOUSLY_CONFIRMED_BENEFICIARY_PAIR',candidate['alternatives'][0]['signals'])
        self.assertNotIn('proposal',candidate)
        self.assertIsNone(candidate['impact'])

    def test_arrival_in_both_orders_and_pending_to_posted(self):
        self.imported('first-import', 'Settlement Green Shelter', '164.23', '2026-10-16')
        self.assertEqual(self.audit(kind='MANUAL_IMPORT')['counts'],{})
        self.manual('Green Shelter', 16423, '2026-10-16')
        self.assertEqual(self.audit(kind='MANUAL_IMPORT')['counts'],{'PREVIEWABLE':1})
        self.manual('Indigo Studio', 33210, '2026-11-12')
        self.imported('pending-indigo', 'PIX Indigo Studio', '332.10', '2026-11-12',status='PENDING')
        pending = self.audit(kind='MANUAL_IMPORT')
        item = next(row for row in pending['items'] if row['source']['description']=='Indigo Studio')
        self.assertNotIn('proposal',item)
        self.assertIn('IMPORT_NOT_POSTED_OR_INELIGIBLE',item['alternatives'][0]['risks'])
        self.case.write("""UPDATE of_resource_records SET payload_json=json_set(payload_json,'$.status','POSTED'),
                           payload_hash=? WHERE external_id='pending-indigo'""", ('a'*64,))
        posted = self.audit(kind='MANUAL_IMPORT')
        self.assertEqual(posted['counts'],{'PREVIEWABLE':2})
        self.assertEqual(self.audit(kind='MANUAL_IMPORT',snapshot=posted['snapshot']),posted)
        self.assertEqual(self.case.sql('SELECT count(*) FROM finance_projection_link_events')[0][0],0)

    def test_transfer_cut_and_repeated_import_never_estimate_suppression(self):
        self.fixture.resource('accounts','','other-bank',{'type':'BANK','currencyCode':'BRL'})
        sent = self.fixture.transaction('sent','2000','OWN_TRANSFER',day='2026-09-30')
        received = self.fixture.transaction('received','2000','OWN_TRANSFER','CREDIT',day='2026-10-01',account='other-bank')
        self.fixture.link('OWN_TRANSFER',sent,received,'2000')
        full = self.audit(kind='OWN_TRANSFER')['confirmed_own_transfer_scope']['BRL']
        month = self.audit(kind='OWN_TRANSFER',start='2026-10-01')['confirmed_own_transfer_scope']['BRL']
        self.assertEqual((full['both_legs'],full['difference']),(1,'0'))
        self.assertEqual((month['one_leg'],month['difference']),(1,'2000'))
        self.imported('duplicate-one','Purchase Sample House','92.10','2026-11-09')
        self.imported('duplicate-two','Purchase Sample House','92.10','2026-11-09')
        overlap = self.audit(kind='IMPORTED_OVERLAP',confidence='CONFLICTING')
        self.assertEqual(overlap['counts'],{'AMBIGUOUS':1})
        self.assertIsNone(overlap['items'][0]['impact'])
        self.assertNotIn('proposal',overlap['items'][0])

    def test_brokerage_uses_settlement_date_currency_and_cash_role_without_allocating(self):
        payment = Source(('OF_TRANSACTION','bank','account','settlement'),Decimal('276.31'),'BRL',
                         'outgoing','2026-10-08','2026-10-08','POSTED','INVESTMENT_SETTLEMENT',
                         classification={'product':'BANK','state':'CLASSIFIED'})
        foreign = replace(payment,ref=('OF_TRANSACTION','bank','account','foreign'),currency='USD')
        snapshot = Snapshot({source.ref:source for source in (payment,foreign)}, {}, [], {}, [], {},
                            '2026-12-31', {}, 0)
        broker = {'account_id':'synthetic-broker','activity_id':'purchase','kind':'CAPITAL','provider_kind':'BUY',
                  'date':'2026-10-04','settled':'2026-10-08','currency':'BRL','amount':'-276.31',
                  'fee':'3.15','description':'Synthetic purchase','institution':'Synthetic brokerage'}
        scope = Filters.from_query({key:[value] for key,value in self.scope.items()})
        result, = investment_matches(snapshot,scope,0,[broker],[],set())
        self.assertEqual(result['status'],'REVIEW')
        self.assertIsNone(result['impact'])
        self.assertEqual(result['operation']['provider_fee'],'3.15')
        self.assertEqual(result['alternatives'][0]['reference'],list(payment.ref))

    def test_card_evidence_checks_the_statement_due_date_and_the_actual_installment(self):
        left = ('OF_TRANSACTION','bank-test','account-CREDIT','card-item')
        right = ('LOCAL_CARD','53')
        bank_bill = ('OF_BILL','bank-test','account-CREDIT','bank-statement')
        local_bill = ('LOCAL_INVOICE','15')
        shared = {'currency':'BRL','direction':'outgoing','original_date':'2026-11-02','date':'2026-11-02',
                  'status':'POSTED','nature':'EXPENSE','classification':{'state':'CLASSIFIED','included':True}}
        observed = Source(left,Decimal('89.49'),card='account-CREDIT',bill=bank_bill,installment=(2,12),**shared)
        manual = Source(right,Decimal('85.13'),card='local:7',bill=local_bill,installment=(17,2),**shared)
        a = Bill(bank_bill,'2026-11-12','BRL',Decimal('110.65'),'bank-test',None,None,'account-CREDIT',None)
        b = Bill(local_bill,'2026-11-13','BRL',Decimal('110.65'),None,None,None,'local:7',None)
        snapshot = Snapshot({left:observed,right:manual},{bank_bill:a,local_bill:b},[],{},[],{},'2026-12-31',{},0)
        plan = definition({'kind':'MANUAL_IMPORT','left':list(left),'right':list(right),'amount':'89.49',
                           'currency':'BRL','evidence':'Synthetic statement',
                           'manual_evidence':{'recorded_amount':'85.13','statement_reference':'case-15',
                                              'account_verified':True}})
        self.assertEqual(Allocations().accept(snapshot,plan),'MANUAL_CARD_STATEMENT_MISMATCH')
        snapshot.bills[local_bill] = replace(b,date=a.date)
        snapshot.sources[right] = replace(manual,installment=(17,3))
        self.assertEqual(Allocations().accept(snapshot,plan),'MANUAL_CARD_INSTALLMENT_MISMATCH')
        snapshot.sources[right] = manual
        books = Allocations()
        self.assertIsNone(books.accept(snapshot,plan))
        self.assertEqual((books.used[left],books.used[right]),(Decimal('89.49'),Decimal('85.13')))
        self.assertIsNotNone(books.accept(snapshot,plan))

    def test_linked_allocations_remain_distinct_across_pages(self):
        manual = self.manual('Amber Residence', 69500, '2026-11-15')
        observed = self.imported('amber', 'PIX Amber Residence', '695.00', '2026-11-15')
        self.fixture.link('MANUAL_IMPORT',observed,manual,'300')
        self.fixture.link('MANUAL_IMPORT',observed,manual,'395')
        audit = self.audit(kind='MANUAL_IMPORT',status='LINKED')
        self.assertEqual(audit['pagination']['total'],2)
        self.assertEqual(len({row['id'] for row in audit['items']}),2)

    def test_batch_confirmation_and_reversal_restore_original(self):
        self.manual('Velarium Services', 123456, '2026-10-03','2026-10-05')
        self.imported('velarium', 'PIX Velarium Services', '1234.56', '2026-10-03')
        self.manual('Atrium Residential', 75015, '2026-10-13')
        observed = self.imported('atrium', 'Debit Atrium Residential', '792.27', '2026-10-13')
        original = self.fixture.totals()
        audit = self.audit(kind='MANUAL_IMPORT')
        proposal = next(row['proposal'] for row in audit['items'] if row['status']=='PREVIEWABLE')
        self.assert_undo({'proposals':[proposal],'scope':self.scope}, 'bulk_reconciliation', '-1234.56', original)
        review = next(row for row in self.audit(kind='MANUAL_IMPORT')['items'] if row['status']=='REVIEW')
        proposal = {'kind':'MANUAL_IMPORT','left':observed,'right':review['source']['reference'],'amount':'792.27',
                    'currency':'BRL','evidence':'Comprovante sintetico da mesma ocorrencia',
                    'manual_evidence':{'recorded_amount':'750.15','statement_reference':'fixture-2026-10',
                                       'account_verified':True}}
        conflicting = self.harness.tool('preview_reconciliation_evidence',{'proposals':[proposal,proposal]})
        self.assertFalse(conflicting['confirmable'])
        self.assert_undo({'proposals':[proposal],'scope':self.scope},'reconciliation_evidence','-750.15',original)
        self.assertEqual(self.case.sql('SELECT sum(amount_cents) FROM expense_payments')[0][0],198471)

    def assert_undo(self, spec, tool, delta, original):
        preview = self.harness.tool('preview_'+tool,spec)
        self.assertTrue(preview['confirmable'],preview.get('items'))
        self.assertEqual(preview['adjusted_delta']['BRL']['net_consumption'],delta)
        self.assertTrue(preview['category_changes'])
        body = {'request':spec,'confirmed':True,'idempotency_key':'audit-test-'+tool,
                **{key:preview[key] for key in ('digest','financial_digest','confirmation_token')}}
        done = self.harness.tool('confirm_'+tool,body)
        replay = self.harness.tool('confirm_'+tool,body)
        self.assertTrue(replay['replayed'])
        linked = [row['link_id'] for row in self.audit(kind='MANUAL_IMPORT')['items'] if row['status']=='LINKED']
        self.assertEqual(len(linked),1,done.keys())
        request = {'ids':linked,'reason':'Restore synthetic fixture','scope':self.scope}
        reverse = self.harness.tool('preview_bulk_reconciliation_undo',request)
        self.assertTrue(reverse['confirmable'])
        self.harness.tool('confirm_bulk_reconciliation_undo',
                          {'request':request,'confirmed':True,'idempotency_key':'reverse-'+tool,
                           **{key:reverse[key] for key in ('digest','financial_digest','confirmation_token')}})
        self.assertEqual(self.fixture.totals(),original)
