"""Synthetic class overlay and signed management lifecycle."""
from collections import Counter
from decimal import Decimal
import unittest
from unittest.mock import patch
from finance_v2 import asset_classes as classes
import test_mcp_management as management


class ClassTests(unittest.TestCase):
    def setUp(self):
        case = management.ManagementTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        self.tool = case.tool
        self.app = case.app
        self.rows = [dict(provider='SNAPTRADE',instrument_id=str(i),ticker=f'SYN{i}',country='US',
                          kind='stock' if i<41 else 'adr',currency='USD',market_value='1.0001')
                     for i in range(43)]
        def positions(db, *args):
            rows = [dict(row) for row in self.rows]
            classes.annotate(db,rows)
            return rows,[],[],False
        mock = patch('finance_v2.open_finance_wealth._snaptrade',positions)
        mock.start()
        self.addCleanup(mock.stop)
        mock = patch('finance_v2.open_finance_wealth._pluggy',return_value=([],[]))
        mock.start()
        self.addCleanup(mock.stop)

    def audit(self):
        return self.tool('audit_asset_classification')

    def confirm(self, request, key):
        proof = self.tool('preview_asset_classification_batch',request)
        body = {k:proof[k] for k in ('digest','confirmation_token')}
        body.update(request=request,confirmed=True,idempotency_key=key)
        name = 'confirm_asset_classification_batch'
        self.tool(name,body,token=management.READONLY,status=403)
        self.tool(name,{**body,'digest':'0'*64},status=409)
        with patch('finance_v2.mcp_management_contract.time.time',return_value=proof['expires_at_epoch']+1):
            self.tool(name,body,status=409)
        first = self.tool(name,body)
        self.assertFalse(first['replayed'])
        self.assertTrue(self.tool(name,body)['replayed'])
        return first['batch_id']

    def test_commit_and_reversal(self):
        before = self.audit()
        items = [{'asset_key':x['asset_key'],'target':'REIT' if x['kind']=='stock' else 'STOCK'}
                 for x in before['items'] if int(x['ticker'][3:])<13 or x['kind']=='adr']
        request = dict(items=items,snapshot=before['snapshot'],evidence='Synthetic attestation')
        uid = self.confirm(request,'synthetic-batch-01')
        after = self.audit()
        self.assertEqual(Counter(x['asset_class'] for x in after['items']),{'STOCK':30,'REIT':13})
        self.assertEqual(sum(Decimal(x['positions'][0]['market_value']) for x in after['items']),Decimal('43.0043'))
        self.assertEqual(self.tool('audit_asset_classification',{'batch_id':uid})['batch_id'],uid)
        self.tool('preview_asset_classification_batch',request,status=409)
        self.confirm(dict(reverse_batch=uid,snapshot=after['snapshot'],evidence='Synthetic rollback'),'synthetic-batch-02')
        self.assertEqual([x['asset_class'] for x in before['items']],[x['asset_class'] for x in self.audit()['items']])

    def test_pagination_and_duplicate_selection(self):
        self.rows.extend([{**self.rows[0],'instrument_id':str(i),'ticker':f'SYN{i}'} for i in range(43,52)])
        first = self.audit()
        name = 'audit_asset_classification'
        self.tool(name,{'page':2},status=409)
        second = self.tool(name,{'page':2,'snapshot':first['snapshot']})
        self.assertEqual(len(first['items']),50)
        self.assertEqual(len(second['items']),2)
        self.assertEqual(len({x['asset_key'] for x in first['items']+second['items']}),52)
        item = {'asset_key':first['items'][0]['asset_key'],'target':'REIT'}
        self.tool('preview_asset_classification_batch',dict(snapshot=first['snapshot'],evidence='Test',
                                                           items=[item,item]),status=409)
        self.assertEqual(self.audit(),first)

    def test_fii_and_competing_revisions(self):
        self.rows = [dict(provider='PLUGGY',instrument_id='a',ticker='SYN11',exchange='B3',
                          kind='EQUITY',currency='BRL',market_value='1.005')]
        data = self.audit()
        item = {'asset_key':data['items'][0]['asset_key'],'target':'FII'}
        first = dict(snapshot=data['snapshot'],evidence='Synthetic prospectus',items=[item])
        uid = self.confirm(first,'synthetic-fii-01')
        after = self.audit()
        self.assertEqual(after['items'][0]['asset_class'],'FII')
        self.assertEqual(after['items'][0]['kind'],'EQUITY')
        revised = dict(snapshot=after['snapshot'],evidence='Synthetic revision',items=[{**item,'target':'BR_STOCK'}])
        proof = self.tool('preview_asset_classification_batch',revised)
        body = {k:proof[k] for k in ('digest','confirmation_token')}
        self.tool('confirm_asset_classification_batch',dict(**body,request=revised,confirmed=True,
                  idempotency_key='synthetic-fii-01'),status=409)
        self.confirm(revised,'synthetic-fii-02')
        current = self.audit()
        self.tool('preview_asset_classification_batch',dict(snapshot=current['snapshot'],reverse_batch=uid,
                                                           evidence='Synthetic reversal'),status=409)
        self.assertEqual(self.audit(),current)

    def test_reimport_and_corporate_action(self):
        original = dict(self.rows[0],isin='US0000000001')
        self.rows = [original]
        before = self.audit()
        item = dict(asset_key=before['items'][0]['asset_key'],target='REIT')
        request = dict(snapshot=before['snapshot'],items=[item],evidence='Synthetic prospectus')
        uid = self.confirm(request,'synthetic-reimport')
        self.rows = [dict(original,market_value='2'),dict(original,market_value='3')]
        current = self.audit()
        self.assertEqual(len(current['items']),1)
        self.assertEqual(len(current['items'][0]['positions']),2)
        self.assertEqual(current['items'][0]['asset_class'],'REIT')
        for field in ('ticker','isin','instrument_id','exchange'):
            with self.subTest(field=field):
                self.rows = [dict(original,**{field:'CHANGED'})]
                updated = self.audit()
                self.assertNotEqual(updated['items'][0]['asset_key'],item['asset_key'])
                self.assertNotEqual(updated['items'][0]['asset_class'],'REIT')
                self.tool('preview_asset_classification_batch',
                          dict(reverse_batch=uid,snapshot=updated['snapshot'],evidence='Stale identity'),status=409)
        self.rows = [dict(original)]
        self.assertEqual(self.audit()['items'][0]['asset_class'],'REIT')

    def test_market_and_zero(self):
        self.rows = [dict(provider='PLUGGY',instrument_id='a',ticker='SYN11',exchange=market,
                          kind='EQUITY',currency='BRL',market_value=Decimal('0')) for market in ('ONE','TWO')]
        data = self.audit()
        self.assertEqual(data['total'],2)
        for x in data['items']:
            self.assertTrue(x['review'])
            self.assertEqual(x['asset_class'],'EQUITY_UNCLASSIFIED')
            self.assertEqual(x['provider_asset_class'],'PLUGGY:EQUITY')
            self.tool('preview_asset_classification_batch',dict(snapshot=data['snapshot'],evidence='Test',
                items=[{'asset_key':x['asset_key'],'target':'FII'}]),status=422)

class OverviewTests(unittest.TestCase):
    def setUp(self):
        self.case = management.ManagementTests()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()

    def test_parity(self):
        fixture = self.case.fixture
        fixture.test_a_monthly_projection_and_single_account_transfer()
        filters = dict(start='2026-10-01',end='2026-10-31',currency='BRL')
        status, body = fixture.call('adjusted/overview',query=filters)
        self.assertEqual(status,200,body)
        full = self.case.tool('get_adjusted_projection',filters)
        overview = self.case.tool('get_adjusted_overview',filters)
        for key in ('currencies','hierarchy','snapshot'):
            self.assertEqual(body[key],full[key])
            self.assertEqual(overview[key],full[key])
        self.assertEqual(overview['currencies']['BRL']['effective_income'],'26000')
        economic = self.case.tool('get_open_finance_overview',filters)
        self.assertIn('presentation_view',economic)
        self.assertNotIn('items',economic)
        status, data = fixture.call('portfolio/classes/audit',body={})
        self.assertEqual(status,200,data)
        self.assertEqual(data['snapshot'],self.case.tool('audit_asset_classification')['snapshot'])

    def test_invoices_not_truncated(self):
        from contextlib import closing
        with closing(self.case.app.db()) as db:
            category = db.execute("INSERT INTO categories(name,normalized_name,active) VALUES('Pilot','pilot',1)").lastrowid
            for i in range(6):
                card = db.execute("INSERT INTO cards(name,active,invoice_payment_mode) VALUES(?,1,'MANUAL')",
                                  ('Synthetic '+str(i),)).lastrowid
                invoice = db.execute("""INSERT INTO invoices(card_id,closing_date,due_date,period_start,period_end,state,
                    payment_mode,created_at) VALUES(?,'2026-10-10','2026-10-18','2026-09-11','2026-10-10',
                    'OPEN','MANUAL','2026-10-01T00:00:00Z')""",(card,)).lastrowid
                db.execute("""INSERT INTO expenses(description,amount_cents,expense_date,planned_payment_method,
                    category_id,card_id,invoice_id,lifecycle_state,created_at,updated_at)
                    VALUES('Pilot',?,'2026-10-02','CREDIT_CARD',?,?,?,'ACTIVE',
                    '2026-10-01T00:00:00Z','2026-10-01T00:00:00Z')""",(100+i,category,card,invoice))
            result = self.case.app.dashboard_data(db,{'month':['2026-10']})
            self.assertGreaterEqual(len(result['invoices']),6)
            self.assertGreaterEqual(result['summary']['invoice_open_cents'],615)
            self.assertEqual(result['summary']['invoice_open_cents'],sum(x['amount_cents'] for x in result['invoices']))
