"""Synthetic qualification of operational classification and reconciliation."""
from contextlib import closing
from dataclasses import replace
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from finance_v2 import migrations
from finance_v2.db import connect
from finance_v2.domain.catalog import create_card
from finance_v2.domain.invoices import close_invoice, effective_total, get_or_create_open_invoice
from finance_v2.domain.occurrence_due_date import preview
from finance_v2.domain.recurrence import create_series
from finance_v2.domain.recurrence_projection import expense_forecast
from finance_v2.open_finance_classification import Classifier, Facts, classification_contract, native
import test_mcp_management as mcp


class OperationalTests(unittest.TestCase):
    def setUp(self):
        self.manager = mcp.ManagementTests()
        self.addCleanup(self.manager.doCleanups)
        self.manager.setUp()
        self.fixture = self.manager.fixture
        self.case = self.fixture.case

    def test_openapi_includes_bulk_and_reconciliation_read_contracts(self):
        paths = self.fixture.app.openapi()['paths']
        for path in ('classification/bulk/groups','classification/bulk/preview','reconciliation/suggestions'):
            schema = paths['/api/v2/open-finance/'+path]['post']['requestBody']['content']['application/json']['schema']
            self.assertEqual(schema['type'],'object')
        schema = paths['/api/v2/recurring-occurrences/{id}/due-date-confirm']['post']['requestBody']['content']['application/json']['schema']
        self.assertIn('digest',schema['required'])

    def test_schema_21_failure_rolls_back_and_retries_without_changing_history(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'upgrade.sqlite3'
            migration = migrations.MIGRATIONS[20]
            with patch.object(migrations,'MIGRATIONS',migrations.MIGRATIONS[:20]):
                self.assertEqual(migrations.migrate(path)[-1],20)
            with closing(connect(path)) as db:
                db.execute("INSERT INTO categories(name,normalized_name,active) VALUES('Fixture 021','fixture 021',1)")
            faulty_path = Path(directory)/migration.path.name
            faulty_sql = migration.path.read_bytes()+b"\nINSERT INTO missing_table VALUES(1);\n"
            faulty_path.write_bytes(faulty_sql)
            faulty = replace(migration,path=faulty_path,expected_sha256=sha256(faulty_sql).hexdigest())
            with patch.object(migrations,'MIGRATIONS',(*migrations.MIGRATIONS[:20],faulty)):
                with self.assertRaises(migrations.MigrationError):
                    migrations.migrate(path)
            with closing(connect(path)) as db:
                self.assertEqual(db.execute('PRAGMA user_version').fetchone()[0],20)
                self.assertIsNone(db.execute("SELECT name FROM sqlite_schema WHERE name='of_classification_operational_cutoff'").fetchone())
            self.assertEqual(migrations.migrate(path),[21,22,23,24])
            self.assertEqual(migrations.migrate(path),[])
            with closing(connect(path)) as db:
                self.assertEqual(db.execute('SELECT name FROM categories').fetchone()[0],'Fixture 021')
                self.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0],'ok')
                self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(),[])

    def test_native_recognition_requires_product_direction_and_verified_connector(self):
        examples = (
            ('Itaú','BANK','DEBIT','Débito automático Fatura Personnalite The One','CARD_PAYMENT'),
            ('Itaú','BANK','DEBIT','Débito automático Fatura Azul Infinite','CARD_PAYMENT'),
            ('Itaú','BANK','DEBIT','Pagamento de fatura Fatura Paga Azul Itau In','CARD_PAYMENT'),
            ('Santander','BANK','DEBIT','DEBITO AUT. FAT.CARTAO MASTER CARD','CARD_PAYMENT'),
            ('Santander','BANK','DEBIT','DEBITO AUTOMATICO CARTAO AMEX','CARD_PAYMENT'),
            ('Itaú','CREDIT','CREDIT','Pagamento recebido','CARD_PAYMENT'),
            ('Itaú','CREDIT','CREDIT','PAGAMENTO DEBITO AUTOMATICO','CARD_PAYMENT'),
            ('Itaú','BANK','CREDIT','Entrada COR FRAÇÃO AÇÕES','INVESTMENT_SETTLEMENT'),
            ('Itaú','BANK','CREDIT','Entrada COR FRACAO ACOES','INVESTMENT_SETTLEMENT'),
            ('Itaú','BANK','CREDIT','Entrada COR OPERAÇÕES B3','INVESTMENT_SETTLEMENT'),
            ('Itaú','BANK','DEBIT','Saída COR OPERACOES B3 B3SA3','INVESTMENT_SETTLEMENT'),
            ('Santander','BANK','CREDIT','Devolução de PIX Mercado Exemplo','REVERSAL'),
            ('Santander','CREDIT','CREDIT','Estorno de anuidade','REVERSAL'),
        )
        for institution,product,direction,description,nature in examples:
            with self.subTest(description=description):
                facts = Facts.from_observation(('bank-test','account','test'),
                    {'description':description,'type':direction,'currencyCode':'BRL','status':'POSTED',
                     'date':'2026-11-01','amount':'10'},institution,product,'missing',('1',institution,'binding'),1,None)
                decision = native(facts,operational=True)
                self.assertEqual(decision['nature'],nature)
                self.assertEqual(decision.get('asset'),'B3SA3' if 'B3SA3' in description else None)
                self.assertIsNone(native(replace(facts,connector_id=None,connector_name=None),operational=True))
                self.assertIsNone(native(replace(facts,currency='USD'),operational=True))
                if nature=='CARD_PAYMENT':
                    contract = classification_contract(decision,replace(facts,status='PENDING'))
                    self.assertEqual(contract['state'],'CLASSIFIED')
                    self.assertFalse(contract['eligible_event'])

    def test_operational_cutoff_preserves_history_and_prospective_native_audit(self):
        from test_open_finance_prospective import ProspectiveTests
        base = ProspectiveTests()
        self.addCleanup(base.doCleanups)
        base.setUp()
        base.add('card-pay','Débito automático Fatura Azul Infinite','DEBIT',1342.13)
        run = base.sync()
        payment = base.movements_by_id()['card-pay']
        self.assertEqual((payment['nature'],payment['state'],payment['rule_revision']),
                         ('CARD_PAYMENT','CLASSIFIED',3))
        events = base.case.tool('get_classification_audit')['prospective_events']
        self.assertEqual([(e['transaction_id'],e['run_id']) for e in events],[('card-pay',run)])
        base.sync()
        self.assertEqual(base.case.tool('get_classification_audit')['prospective_events'],events)
        with closing(connect(self.case.db)) as db:
            db.execute('UPDATE of_classification_operational_cutoff SET after_run=10')
            classifier = Classifier(db,{'bank-test'})
            facts = Facts.from_observation(('bank-test','bank','synthetic-card-payment'),{
                'description':'Débito automático Fatura Azul Infinite','type':'DEBIT','currencyCode':'BRL',
                'status':'POSTED','amount':'1342.13','date':'2026-11-26',
            },'Itaú','BANK','missing',('1','Itaú','binding'),10,None)
            self.assertEqual(classifier.classify(facts,'missing')['nature'],'UNKNOWN')
            self.assertEqual(classifier.classify(replace(facts,sequence=11),'missing')['nature'],'CARD_PAYMENT')

    def test_own_transfers_reject_ambiguity_and_payroll_and_use_inverted_dates(self):
        self.fixture.resource('accounts','','second-bank',{'type':'BANK','currencyCode':'BRL'})
        first = self.fixture.transaction('own-out','5000','OWN_TRANSFER',day='2026-10-07')
        second = self.fixture.transaction('own-in','5000',None,'CREDIT',account='second-bank',day='2026-10-05')
        self.fixture.transaction('salary','5000','SALARY','CREDIT',account='second-bank',day='2026-10-06')
        self.fixture.transaction('other-currency','5000',None,'CREDIT',account='second-bank',currency='USD')
        self.fixture.transaction('other-amount','5001',None,'CREDIT',account='second-bank')
        accounts = [{'connection_id':'bank-test','account_id':account} for account in ('account-BANK','second-bank')]
        body = {'own_accounts':accounts,'kind':'OWN_TRANSFER'}
        tool = self.manager.tool
        self.assertEqual(tool('get_reconciliation_suggestions',{'kind':'OWN_TRANSFER'})['total'],0)
        shown = tool('get_reconciliation_suggestions',body)['items'][0]
        self.assertEqual(shown['source'],first)
        self.assertEqual(shown['candidates'],[second])
        self.assertEqual(shown['status'],'ELIGIBLE')
        self.fixture.transaction('ambiguous','5000',None,'CREDIT',account='second-bank',day='2026-10-06')
        self.assertEqual(tool('get_reconciliation_suggestions',body)['items'][0]['reason'],'OWN_TRANSFER_AMBIGUOUS')
        _,stale = self.fixture.call('reconciliation/preview',shown['proposal'])
        self.assertFalse(stale['valid'])
        self.case.write("UPDATE of_resource_records SET state='NOT_SEEN' WHERE external_id='ambiguous'")
        shown = tool('get_reconciliation_suggestions',body)['items'][0]
        status,prepared = self.fixture.call('reconciliation/preview',shown['proposal'])
        self.assertEqual(status,200,prepared)
        self.assertTrue(prepared['valid'])
        status,linked = self.fixture.call('reconciliation/confirm',
            {'proposal':prepared['proposal'],'digest':prepared['digest'],'confirmed':True})
        self.assertEqual(status,200,linked)
        self.assertEqual(tool('get_reconciliation_suggestions',body)['total'],0)
        self.assertEqual(self.fixture.totals()['bank_ignored'],{'incoming':'5000','outgoing':'5000'})

    def test_bill_payment_revisited_after_posted_partial_and_coverage_unknown(self):
        self.fixture.bill('the-one','7000',due='2026-10-20')
        bank = self.fixture.transaction('the-one-bank','6244.12','CARD_PAYMENT',day='2026-10-18')
        credit = self.fixture.transaction('the-one-card','6244.12','CARD_PAYMENT','CREDIT',
                                          day='2026-10-19',account='account-CREDIT',bill='the-one')
        rows = self.case.sql('SELECT payload_json FROM of_resource_records WHERE external_id=?',(credit[-1],))
        data = json.loads(rows[0][0])

        def status(value):
            data['status'] = value
            raw = json.dumps(data)
            self.case.write('UPDATE of_resource_records SET payload_json=?,payload_hash=? WHERE external_id=?',
                            (raw,sha256(raw.encode()).hexdigest(),credit[-1]))

        status('PENDING')
        _,suggestions = self.fixture.call('reconciliation/suggestions',{'kind':'BILL_PAYMENT'})
        self.assertEqual(suggestions['items'][0]['reason'],'PAYMENT_COUNTERPART_PENDING')
        self.assertEqual(self.fixture.totals()['pending_outgoing'],'6244.12')
        status('POSTED')
        _,suggestions = self.fixture.call('reconciliation/suggestions',{'kind':'BILL_PAYMENT'})
        item = suggestions['items'][0]
        self.assertEqual(item['source'],bank)
        self.assertEqual(item['reason'],'CARD_LEDGER_CONFIRMED_DETAIL_ABSENT')
        _,prepared = self.fixture.call('reconciliation/preview',item['proposal'])
        self.assertTrue(prepared['valid'])
        _,linked = self.fixture.call('reconciliation/confirm',
            {'proposal':prepared['proposal'],'digest':prepared['digest'],'confirmed':True})
        self.assertEqual(linked['state'],'CONFIRMED')
        self.assertEqual(self.fixture.totals()['pending_outgoing'],'6244.12')
        _,result = self.fixture.call('reconciliation/reverse',
            {'id':linked['id'],'revision':1,'reason':'Ensaio de reversão','confirmed':True})
        self.assertEqual(result['state'],'REVERSED')

    def test_refunds_require_exact_merchant_and_do_not_become_ordinary_revenue(self):
        self.fixture.transaction('purchase','30','EXPENSE')
        self.fixture.transaction('refund','10','REVERSAL','CREDIT',day='2026-10-07')
        for key,description in (('purchase','Loja Exemplo'),('refund','Estorno parcial de compra Loja Exemplo')):
            self.case.write("""UPDATE of_resource_records SET payload_json=json_set(payload_json,'$.description',?)
                WHERE external_id=?""",(description,key))
        result = self.manager.tool('get_reconciliation_suggestions',{'kind':'REVERSAL'})
        self.assertEqual(result['items'][0]['reason'],'REVERSAL_PARTIAL_MATCH')
        self.assertEqual(self.fixture.totals()['effective_income'],'0')

    def test_recurring_card_occurrence_preview_mcp_correction_and_reversal(self):
        clock = self.fixture.app.clock
        with closing(connect(self.case.db)) as db:
            db.execute("INSERT INTO categories(id,name,normalized_name,active) VALUES(900,'Streaming','streaming',1)")
            card = create_card(db,'Elo sintético','MANUAL',None,date(2026,1,1),20,30)
            series,version = create_series(db,start_date=date(2026,10,15),description='Assinatura sintética',
                category_id=900,frequency='MONTHLY',base_day=15,amount_cents=5990,payment_method='CREDIT_CARD',
                account_id=None,card_id=card,due_rule='INVOICE',due_offset_days=None,due_day=None,tags=(),
                actor='test',correlation_id='synthetic-series',clock=clock,materialize_through=date(2026,12,20))
            rows = db.execute('SELECT id,expense_date,invoice_id FROM expenses WHERE recurring_series_id=? ORDER BY id',
                              (series,)).fetchall()
            self.assertEqual(len(rows),3)
            expense,source = rows[1]['id'],rows[1]['invoice_id']
            target = get_or_create_open_invoice(db,card,date(2026,9,15),clock)
            db.execute("UPDATE invoices SET due_date='2026-11-10' WHERE id=?",(target,))
            close_invoice(db,source,'test','synthetic-close',clock)
            plan = preview(db,expense,date(2026,11,10))
            self.assertEqual((plan['before'],plan['after']),('2026-11-30','2026-11-10'))
            self.assertEqual(plan['amount_cents'],5990)
        tool = self.manager.tool
        args = {'expense_id':expense,'new_due_date':'2026-11-10'}
        staged = tool('preview_occurrence_due_date',args)
        saved = self.manager.confirm('confirm_occurrence_due_date',args,staged,idempotency_key='synthetic-due-date-move')
        with closing(connect(self.case.db)) as db:
            self.assertEqual(effective_total(db,source),0)
            self.assertEqual(effective_total(db,target),5990)
            self.assertEqual(expense_forecast(db,series,date(2026,11,1))['next_due_date'],'2026-11-10')
            current = db.execute('SELECT * FROM expenses WHERE id=?',(expense,)).fetchone()
            self.assertEqual((current['card_id'],current['recurring_version_id'],current['category_id']),(card,version,900))
            self.assertEqual(current['expense_date'],'2026-11-15')
        reverse = {'expense_id':expense,'reverse_event':saved['event']}
        staged = tool('preview_occurrence_due_date',reverse)
        self.manager.confirm('confirm_occurrence_due_date',reverse,staged,idempotency_key='synthetic-due-date-undo')
        with closing(connect(self.case.db)) as db:
            self.assertEqual(effective_total(db,source),5990)
            self.assertEqual(effective_total(db,target),0)
            self.assertEqual([tuple(row) for row in db.execute(
                'SELECT id,expense_date,invoice_id FROM expenses WHERE recurring_series_id=? ORDER BY id',(series,))],
                [tuple(row) for row in rows])
            self.assertEqual(db.execute("SELECT count(*) FROM lifecycle_events WHERE event_type LIKE 'OCCURRENCE_DUE_DATE_%'").fetchone()[0],2)
