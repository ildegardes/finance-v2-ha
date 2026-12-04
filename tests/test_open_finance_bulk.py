"""Exercise group review through HTTP, MCP and the transactional journal."""
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import sqlite3
import unittest
from unittest.mock import patch

from finance_v2.db import connect
from finance_v2.open_finance import SyncError
import test_mcp_management as mcp


class BulkClassificationTests(unittest.TestCase):
    def setUp(self):
        self.management = mcp.ManagementTests()
        self.addCleanup(self.management.doCleanups)
        self.management.setUp()
        self.fixture = self.management.fixture
        self.case = self.fixture.case

    def seed(self, rows):
        with closing(connect(self.case.db)) as db,db:
            run,stamp = db.execute("""SELECT id,finished_at FROM of_sync_runs WHERE connection_id='bank-test'
                AND state='SUCCEEDED' ORDER BY rowid LIMIT 1""").fetchone()
            entries = []
            for key,description,status,direction in rows:
                data = json.dumps({'id':key,'description':description,'amount':'10.20','date':'2026-10-10',
                                   'type':direction,'status':status,'currencyCode':'BRL'})
                entries.append(('bank-test','transactions','account-BANK',key,data,
                                sha256(data.encode()).hexdigest(),'PRESENT',run,run,stamp))
            db.executemany('INSERT INTO of_resource_records VALUES (?,?,?,?,?,?,?,?,?,?)',entries)

    def rule(self,description,category,nature,direction='outgoing',priority=100):
        rule = self.case.customize(description,category,nature,priority)
        rule['conditions']['direction'] = direction
        rule['conditions']['match'] = 'literal_prefix'
        return self.case.request('rule',{'revision':0,'rule':rule})

    def digest(self,request):
        preview = self.case.request('bulk_preview',request)
        return preview,{'request':request,'digest':preview['digest'],'financial_digest':preview['financial_digest'],
                        'confirmed':True}

    def test_multicategory_over_one_thousand_atomic_projection_replay_and_undo(self):
        self.seed([(f'a{i}','Armazém Camboinhas' if i%2 else 'ARMAZEM CAMBOINHASNITEROIBRA','POSTED','DEBIT')
                   for i in range(1001)]+[('b','Escola Exemplo','POSTED','DEBIT'),
                   ('pending','Escola Exemplo','PENDING','DEBIT'),('protected','Armazém Camboinhas','POSTED','DEBIT'),
                   ('investment','Cor liquidação teste','POSTED','CREDIT')])
        self.case.label('protected','EXPENSE','Decisão original')
        self.rule('Armazém Camboinhas','Alimentação','EXPENSE')
        self.rule('Escola Exemplo','Educação','EXPENSE')
        self.rule('Cor liquidação teste','Investimentos','INVESTMENT_SETTLEMENT','incoming')
        status,groups = self.fixture.call('classification/bulk/groups',{})
        self.assertEqual(status,200,groups)
        self.assertEqual(groups['counts']['POSTED'],1003)
        self.assertEqual(groups['counts']['PENDING'],1)
        self.assertEqual(groups['counts']['protected'],1)
        first = groups['items'][0]
        self.assertEqual(first['count'],1001)
        _,details = self.fixture.call('classification/bulk/groups',{'group':first['id'],'limit':2})
        self.assertEqual(len(details['items']),2)
        self.assertIn(details['items'][0]['description'],{'Armazém Camboinhas','ARMAZEM CAMBOINHASNITEROIBRA'})
        request = {'groups':[],'exclude':[self.case.identity('a0')]}
        direct,confirm = self.digest(request)
        self.assertEqual(direct['eligible'],1002)
        self.assertEqual(direct['counts']['category'],{'Alimentação':1000,'Educação':1,'Investimentos':1})
        self.assertEqual(direct['counts']['nature'],{'EXPENSE':1001,'INVESTMENT_SETTLEMENT':1})
        self.assertEqual(direct['exclusions'],{'EXPLICIT_EXCLUSION':1,'BANK_PENDING':1})
        before = self.fixture.totals()
        _,done = self.fixture.call('classification/bulk/apply',confirm)
        self.assertEqual(done['applied'],1002)
        _,audited = self.fixture.call('classification/bulk/result',{'id':done['id'],'limit':2})
        self.assertEqual(audited['next_offset'],2)
        self.assertEqual(len(audited['items']),2)
        self.assertEqual(self.fixture.totals(),direct['adjusted']['after']['currencies']['BRL'])
        self.assertTrue(self.case.request('bulk_apply',confirm)['replayed'])
        with self.assertRaisesRegex(SyncError,'CLASSIFICATION_CONFIRMATION_REQUIRED'):
            self.case.request('undo',{'id':done['id'],'confirmed':True})
        _,undo = self.fixture.call('classification/bulk/undo-preview',{'id':done['id']})
        status,result = self.fixture.call('classification/bulk/undo-confirm',
            {'id':done['id'],'digest':undo['digest'],'confirmed':True,'idempotency_key':'synthetic-bulk-undo-test'})
        self.assertEqual(status,200,result)
        self.assertEqual(result['restored'],1002)
        self.assertEqual(self.fixture.totals(),before)

    def test_priority_conflict_and_protected_sources(self):
        self.seed([('a','Armazém Camboinhas','POSTED','DEBIT'),('b','Mercado Pago','POSTED','DEBIT')])
        self.rule('Armazém','A','EXPENSE',priority=90)
        self.rule('Armazém Camboinhas','B','EXPENSE')
        groups = self.case.request('bulk_groups')
        self.assertEqual({g['reason'] for g in groups['items']},{'HISTORICAL_RULE','GENERIC_DESCRIPTION'})
        self.assertEqual(self.case.request('bulk_coverage')['items'][0]['count'],1)
        self.rule('Armazém Camboinhas','C','EXPENSE')
        groups = self.case.request('bulk_groups')
        conflict = next(g for g in groups['items'] if g['reason']=='HISTORICAL_RULE_CONFLICT')
        self.assertEqual(conflict['confidence'],'LOW')
        with self.assertRaisesRegex(SyncError,'CLASSIFICATION_EMPTY_SELECTION'):
            self.case.request('bulk_preview',{'groups':[]})
        direct,confirm = self.digest({'groups':[{'id':conflict['id'],'decision':{'category':'A','nature':'EXPENSE'}}]})
        self.assertEqual(direct['eligible'],1)
        self.case.label('a','EXPENSE','Escolha protegida')
        with self.assertRaisesRegex(SyncError,'CLASSIFICATION_STALE'):
            self.case.request('bulk_apply',confirm)

    def test_concurrency_and_rollback_after_second_append_failure(self):
        self.seed([('one','Mercado sintético','POSTED','DEBIT'),('two','Mercado sintético','POSTED','DEBIT')])
        self.rule('Mercado sintético','Alimentação','EXPENSE')
        _,confirm = self.digest({'groups':[]})
        from finance_v2.open_finance_bulk import _append
        with patch('finance_v2.open_finance_bulk._append') as append:
            def append_then_fail(*args,**kwargs):
                if append.call_count>1:
                    raise sqlite3.IntegrityError('synthetic')
                return _append(*args,**kwargs)
            append.side_effect=append_then_fail
            with self.assertRaises(sqlite3.IntegrityError):
                self.case.request('bulk_apply',confirm)
        self.assertEqual(self.case.sql('SELECT count(*) FROM of_classification_manual_batches'),[(0,)])
        self.assertEqual(self.case.sql('SELECT count(*) FROM of_classification_events'),[(0,)])
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _:self.case.request('bulk_apply',confirm),range(2)))
        self.assertEqual(len({result['id'] for result in results}),1)
        self.assertEqual({result['replayed'] for result in results},{False,True})

    def test_mcp_confirmation_token_binds_client_and_request(self):
        self.seed([('a','Armazém Camboinhas','POSTED','DEBIT')])
        self.rule('Armazém Camboinhas','Alimentação','EXPENSE')
        tool = self.management.tool
        self.assertEqual(tool('get_bulk_classification_groups',{},token=mcp.READONLY)['counts']['POSTED'],1)
        self.assertEqual(tool('preview_bulk_classification',{'groups':[]},token=mcp.READONLY,status=403),'FORBIDDEN')
        proposal = {'groups':[]}
        direct = tool('preview_bulk_classification',proposal)
        confirm = {'request':proposal,'digest':direct['digest'],'financial_digest':direct['financial_digest'],
                   'confirmation_token':direct['confirmation_token'],'confirmed':True}
        self.assertEqual(tool('confirm_bulk_classification',confirm,token=mcp.SECOND,status=409),'CONFIRMATION_STALE')
        result = tool('confirm_bulk_classification',confirm)
        self.assertEqual(result['applied'],1)
        self.assertEqual(tool('get_bulk_classification_result',{'id':result['id']})['applied'],1)
        self.assertTrue(tool('confirm_bulk_classification',confirm)['replayed'])

    def test_peer_commit_between_confirmation_snapshot_and_write_reservation(self):
        self.seed([('one','Mercado sintético','POSTED','DEBIT')])
        self.rule('Mercado sintético','Alimentação','EXPENSE')
        _,confirm = self.digest({'groups':[]})
        from finance_v2.open_finance_bulk import preview

        def preview_with_peer(*args,**kwargs):
            result = preview(*args,**kwargs)
            self.case.label('one','EXPENSE','Decisão concorrente')
            return result

        with patch('finance_v2.open_finance_bulk.preview',side_effect=preview_with_peer):
            with self.assertRaisesRegex(SyncError,'CLASSIFICATION_STALE'):
                self.case.request('bulk_apply',confirm)
        self.assertEqual(self.case.sql('SELECT count(*) FROM of_classification_manual_batches'),[(0,)])
        self.assertEqual(self.case.sql("SELECT json_extract(decision_json,'$.category') FROM of_classification_current"),
                         [('Decisão concorrente',)])

    def test_card_preview_extends_to_bill_due_date(self):
        self.fixture.bill('november','25',due='2026-11-10')
        self.fixture.transaction('card-purchase','25',account='account-CREDIT',bill='november')
        groups = self.case.request('bulk_groups',{'scope':{'product':'CREDIT'}})
        id = groups['items'][0]['id']
        staged,confirm = self.digest({'scope':{'product':'CREDIT'},'groups':[
            {'id':id,'decision':{'category':'Serviço','nature':'EXPENSE'}}]})
        self.assertEqual(staged['end'],'2026-10-06')
        self.assertEqual(staged['adjusted']['filters']['end'],'2026-11-10')
        self.assertEqual(staged['adjusted']['after']['currencies']['BRL']['net_consumption'],'25')
        self.case.request('bulk_apply',confirm)
        self.assertEqual(self.fixture.totals(start='2026-11-01',end='2026-11-30')['net_consumption'],'25')
