"""Regression tests for the ticker frontier, actual import auditing and precedence."""
from contextlib import closing
import json
from urllib.parse import parse_qs, urlsplit
import unittest
from unittest.mock import patch

from finance_v2 import migrations
from finance_v2.db import connect
from finance_v2.open_finance_classification import imported_tickers
import test_mcp_management as management


class ProspectiveTests(unittest.TestCase):
    def setUp(self):
        self.case = management.ManagementTests()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.fixture = self.case.fixture
        self.legacy = self.fixture.case
        self.coverage = self.legacy.fixture
        self.original_send = self.coverage.provider.send
        self.movements = {}
        self.bank = 'Itaú Empresas'
        self.coverage.provider.send = self.send

    def send(self, method, path, headers, body, timeout):
        base = urlsplit(path)
        if base.path == '/items/item-test':
            status, result = self.original_send(method,path,headers,body,timeout)
            return status, {**result,'connector':{'id':601,'name':self.bank}}
        if base.path == '/v2/transactions' and parse_qs(base.query)['accountId']==['account-BANK']:
            return 200, {'results': list(self.movements.values()), 'next':None}
        return self.original_send(method,path,headers,body,timeout)

    def add(self, id, description, direction='CREDIT', amount=10):
        self.movements[id] = {'id':id,'accountId':'account-BANK','description':description,
                             'amount':amount,'currencyCode':'BRL','date':'2026-10-21',
                             'type':direction,'status':'POSTED'}

    def sync(self):
        run = self.coverage.sync()
        self.assertEqual(run['state'],'SUCCEEDED',run.get('error_code'))
        return run['id']

    def movements_by_id(self):
        answer = self.case.tool('list_imported_movements', {'product':'BANK','page_size':50})
        return {x['external_id']:x['classification'] for x in answer['items']}

    def prospective(self, match, description, *, prefix=None, priority=100, category='Regra sintética'):
        rule = self.legacy.customize(description, category=category, nature='INVESTMENT_INCOME', priority=priority)
        rule['conditions']['match'] = match
        if prefix:
            rule['conditions']['optional_prefix'] = prefix
        rule['result'].update(extract_asset=True,provent='interest_equity')
        return self.legacy.request('rule', {'revision':0,'rule':rule})

    def test_native_bank_patterns_effective_projection_and_catalog(self):
        samples = {
            'dividends':('Entrada COR DIVIDENDOS PETR4','INVESTMENT_INCOME','dividend','PETR4'),
            'jscp':('Entrada COR JSCP ITUB3','INVESTMENT_INCOME','interest_equity','ITUB3'),
            'b3':('Entrada COR JSCP B3SA3','INVESTMENT_INCOME','interest_equity','B3SA3'),
            'fii':('Entrada COR RENDIMENTO MXRF11','INVESTMENT_INCOME','distribution','MXRF11'),
            'aut-income':('Rendimentos REND PAGO APLIC AUT MAIS','INVESTMENT_INCOME','automatic',None),
            'fixed':('COR RENDIMENTOS RENDA FIXA','INVESTMENT_INCOME','fixed_income',None),
            'treasury':('COR JUROS TESOURO DIRETO','INVESTMENT_INCOME','fixed_income',None),
            'apply':('Aplicação APL APLIC AUT MAIS','AUTOMATIC_APPLICATION',None,None),
            'redeem':('Resgate RES APLIC AUT MAIS','AUTOMATIC_REDEMPTION',None,None),
        }
        self.prospective('prefix','COR RENDIMENTOS',priority=900)
        for id,(description,*_) in samples.items():
            self.add(id,description, 'DEBIT' if id=='apply' else 'CREDIT')
        self.sync()
        classified = self.movements_by_id()
        for id,(_,nature,provent,asset) in samples.items():
            with self.subTest(id=id):
                finding = classified[id]
                self.assertEqual((finding['nature'],finding.get('provent'),finding.get('asset')),
                                 (nature,provent,asset), finding)
                self.assertEqual(finding['participation'],'DEFAULT')
                self.assertEqual(finding['state'],'CLASSIFIED')
        self.assertEqual(self.case.tool('get_classification_catalog')['itau_connections'],['bank-test'])
        report = self.case.tool('get_adjusted_projection', {**management.PERIOD,'view':'facts'})
        facts = {row['ticker']:row for row in report['items'] if row['ticker']}
        self.assertEqual(facts['B3SA3']['group'],'proceeds')
        self.assertEqual(facts['B3SA3']['amount'],'10')
        for nature in ('AUTOMATIC_APPLICATION','AUTOMATIC_REDEMPTION'):
            self.assertTrue(any(row['nature']==nature and row['disposition']=='excluded' for row in report['items']))

    def test_santander_verified_scope(self):
        self.bank = 'Banco Santander Brasil S.A.'
        self.add('santander-auto','REMUNERACAO APLICACAO AUTOMATICA')
        self.add('unrelated-itau','Entrada COR JSCP B3SA3')
        self.sync()
        classified = self.movements_by_id()
        self.assertEqual(classified['santander-auto']['provent'],'automatic')
        self.assertEqual(classified['santander-auto']['state'],'CLASSIFIED')
        self.assertEqual(classified['unrelated-itau']['nature'],'UNKNOWN')

    def test_prospective_writer_priority_normalization_pending_and_replay(self):
        self.prospective('prefix','COR JSCP',prefix='entrada',priority=50)
        best = self.prospective('exact','CÓR JSCP B3SA3',prefix='entrada',priority=150)
        self.add('b3','ENTRADA cor jscp b3sa3')
        self.add('pet','cor jscp PETR4')
        self.add('none','Entrada COR JSCP referência')
        self.add('two','Entrada COR JSCP ITUB3 B3SA3')
        self.add('combined','Entrada COR JSCP B3SA312')
        run = self.sync()
        data = self.movements_by_id()
        self.assertEqual((data['b3']['asset'],data['b3']['rule_id'],data['b3']['rule_revision']),
                         ('B3SA3',best['id'],best['revision']))
        self.assertEqual(data['pet']['asset'],'PETR4')
        for item,reason in (('none','ASSET_NOT_IDENTIFIED'),('two','ASSET_AMBIGUOUS'),('combined','ASSET_NOT_IDENTIFIED')):
            self.assertEqual((data[item]['nature'],data[item]['state'],data[item]['asset_review']),('UNKNOWN','PENDING',reason))
            self.assertNotIn('asset',data[item])
        audit = self.case.tool('get_classification_audit')['prospective_events']
        self.assertEqual(len(audit),5)
        record = next(e for e in audit if e['transaction_id']=='b3')
        self.assertEqual((record['run_id'],record['decision']['origin'],record['decision']['rule_id']),
                         (run,'CUSTOM',best['id']))
        self.assertIn('CÓR JSCP B3SA3',record['decision']['evidence'])
        self.sync()
        self.assertEqual(self.case.tool('get_classification_audit')['prospective_events'],audit)
        manual = self.legacy.label('b3','TAX','Protegido')
        self.movements['b3']['amount'] = 11
        self.sync()
        self.assertEqual(self.movements_by_id()['b3']['event'],manual['event'])
        self.assertEqual(self.case.tool('get_classification_audit')['prospective_events'],audit)

    def test_upgrade_fences_history_and_allows_explicit_mcp_correction(self):
        self.add('prior-b3','Entrada COR JSCP B3SA3')
        self.sync()
        with closing(connect(self.legacy.db)) as db:
            # Recreate the schema-19 frontier using the same installed migration code.
            db.execute('DROP TABLE finance_asset_events')
            db.execute('DROP TABLE finance_asset_batches')
            db.execute('DROP TABLE finance_instrument_events')
            db.execute('DROP TABLE finance_batch_items')
            db.execute('DROP TABLE finance_batch_operations')
            db.execute('DROP TABLE finance_taxonomy_order')
            db.execute('DROP TABLE of_classification_prospective_events')
            db.execute('DROP TABLE of_classification_policy_cutoff')
            db.execute('DROP TABLE of_classification_operational_cutoff')
            db.execute('DELETE FROM _finance_v2_schema_migrations WHERE version>=20')
            db.execute('PRAGMA user_version=19')
            before = tuple(db.execute("SELECT payload_json,payload_hash FROM of_resource_records WHERE external_id='prior-b3'").fetchone())
        self.assertEqual(self.movements_by_id()['prior-b3']['nature'],'UNKNOWN')
        self.assertEqual(migrations.migrate(self.legacy.db),[20,21,22,23,24])
        self.assertEqual(self.movements_by_id()['prior-b3']['nature'],'UNKNOWN')
        self.add('new-b3','Entrada COR JSCP B3SA3')
        self.sync()
        self.assertEqual(self.movements_by_id()['new-b3']['asset'],'B3SA3')
        self.assertEqual(self.movements_by_id()['prior-b3']['state'],'PENDING')
        raw = {'selection':[{'identity':self.legacy.identity('prior-b3'),'event':None}], 'decision':{
            'nature':'INVESTMENT_INCOME','category':'JSCP','provent':'interest_equity','asset':'b3sa3','participation':'DEFAULT'}}
        preview = self.case.tool('preview_classification_batch', raw)
        self.assertEqual(preview['items'][0]['proposed']['asset'],'B3SA3')
        self.assertEqual(self.case.confirm('confirm_classification_batch',raw,preview)['applied'],1)
        with closing(connect(self.legacy.db)) as db:
            after=tuple(db.execute("SELECT payload_json,payload_hash FROM of_resource_records WHERE external_id='prior-b3'").fetchone())
            self.assertEqual(before,after)
            self.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0],'ok')
            self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(),[])
        self.assertEqual(self.movements_by_id()['prior-b3']['asset'],'B3SA3')

    def test_explicit_rest_and_lexical_boundaries(self):
        self.add('manual','Movimento sintético')
        self.sync()
        status, result = self.fixture.call('classification/manual',{
            'identity':self.legacy.identity('manual'),'event':None,'decision':{
                'category':'JSCP','nature':'INVESTMENT_INCOME','provent':'interest_equity','asset':'B3SA3'}})
        self.assertEqual(status,200,result)
        self.assertEqual(self.movements_by_id()['manual']['asset'],'B3SA3')
        self.assertEqual(imported_tickers('ABCD3 / (B3SA3) ; mxrf11'),{'ABCD3','B3SA3','MXRF11'})
        self.assertEqual(imported_tickers('vB3SA3 B3SA312 éB3SA3 B3SA3_X B³SA3'),set())
