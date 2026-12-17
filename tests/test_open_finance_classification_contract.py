"""Phase 1 contract, seed identity, direct impact and historical protection."""
from contextlib import closing
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from finance_v2 import migrations
from finance_v2.db import connect
from finance_v2.open_finance import SyncError
from finance_v2.open_finance_classification import Facts, matches, rule_definition
import test_open_finance_classification as fixtures


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.case = fixtures.ClassificationTest()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()

    def transaction(self, key, description, amount='25.25', direction='CREDIT', currency='BRL'):
        self.case.tx(key, description, amount, direction, currency=currency)
        self.case.write("UPDATE of_resource_records SET payload_json=json_remove(payload_json,'$.descriptionRaw') WHERE external_id=?", (key,))

    def item(self, key, **filters):
        report = self.case.report({name:[value] for name,value in filters.items()})
        return next(row for row in report['items'] if row['external_id']==key)

    def select(self, key, event=None):
        return {'identity':self.case.identity(key),'event':event}

    def verify_connector(self):
        self.case.write("""UPDATE of_resource_records SET payload_json=json_set(payload_json,'$.connector.id',98765,
            '$.connector.name','Itaú','$.id',external_id) WHERE connection_id='bank-test' AND resource='item'""")

    def test_participation_is_reversible_and_does_not_mutate_bank_source(self):
        self.transaction('income','Crédito fictício')
        query = "SELECT payload_json,payload_hash FROM of_resource_records WHERE external_id='income' OR resource='accounts' ORDER BY external_id"
        source = self.case.sql(query)
        event = self.case.label('income','INCOME','Receita',participation='EXCLUDE',exclusion_reason='Ajuste manual')['event']
        row = self.item('income',participation='IGNORED')
        self.assertEqual(row['classification_contract']['legacy_nature'],'INCOME')
        self.assertEqual(row['classification_contract']['exclusion_reason'],'Ajuste manual')
        self.assertEqual(row['classification_contract']['origin'],'MANUAL')
        self.case.request('manual',{**self.select('income',event),'decision':{'participation':'INCLUDE'},'partial':True})
        row = self.item('income',participation='INCLUDED')
        self.assertEqual((row['classification_contract']['nature'],row['classification_contract']['included']),('INCOME',True))
        self.assertEqual(self.case.sql(query),source)

    def test_official_category_and_child_are_explicit_and_legacy_text_survives(self):
        self.transaction('income','Crédito fictício')
        self.case.label('income','INCOME','Ajuste textual')
        self.assertEqual(self.item('income')['classification']['category'],'Ajuste textual')
        self.case.write("INSERT INTO categories(name,normalized_name,active) VALUES('Receitas sintéticas','receitas sinteticas',1)")
        cid = self.case.sql("SELECT id FROM categories WHERE name='Receitas sintéticas'")[0][0]
        child = self.case.request('subcategory',{'category_id':cid,'name':'Proventos'})
        self.assertEqual(self.case.request('subcategory',{'category_id':cid,'name':'Proventos'})['id'],child['id'])
        current = self.item('income')['classification']['event']
        self.case.request('manual',{**self.select('income',current),'partial':True,
                                   'decision':{'category_id':cid,'subcategory_id':child['id']}})
        row = self.item('income',category_id=str(cid),subcategory='Proventos')
        self.assertEqual(row['effective_category']['key'],f'finance-id:{cid}')
        self.assertEqual(row['classification_contract']['subcategory_id'],child['id'])

    def test_quality_is_queryable_without_a_zero_or_eligibility(self):
        self.transaction('unusable','Sem data')
        self.case.write("""UPDATE of_resource_records SET payload_json=json_remove(payload_json,'$.date','$.amount')
            WHERE external_id='unusable'""")
        row = self.item('unusable',classification_state='QUALITY',center='1')
        self.assertIsNone(row['classification_contract']['amount'])
        self.assertFalse(row['classification_contract']['eligible_event'])
        self.transaction('toreview','Descrição sintética sem natureza')
        self.assertTrue(self.item('toreview',classification_state='PENDING')['classification_contract']['eligible_event'])

    def test_seeds_require_provider_identity_and_default_to_disabled(self):
        self.case.write("UPDATE of_connection_registry SET label='Itaú' WHERE connection_id='bank-test'")
        with self.assertRaises(SyncError):
            self.case.request('seed',{'connection_id':'bank-test'})
        self.verify_connector()
        self.case.write("UPDATE of_connection_registry SET label='Nome alterado' WHERE connection_id='bank-test'")
        created = self.case.request('seed',{'connection_id':'bank-test'})['created']
        self.assertEqual(len(created),8)
        self.assertEqual(self.case.request('seed',{'connection_id':'bank-test'})['created'],[])
        rules = self.case.request('catalog')['rules']
        self.assertTrue(all(not rule['enabled'] and not rule['prospective'] for rule in rules))
        self.assertTrue(all(rule['conditions']['connector_id']=='98765' for rule in rules))
        for rule in rules:
            condition = rule['conditions']
            description = condition['description']
            direction = 'CREDIT' if condition['direction']=='incoming' else 'DEBIT'
            for prefix in ('',condition['optional_prefix']+' '):
                facts = Facts.from_row({'connection_id':'bank-test','parent_id':'account-BANK','external_id':'test',
                    'data':{'descriptionRaw':prefix+description,'type':direction,'currencyCode':'BRL'}},
                    'Nome alterado','BANK','missing',('98765','Itaú','fixture'))
                with self.subTest(rule=description,prefix=prefix):
                    self.assertTrue(matches(condition,facts))
                    self.assertFalse(matches(condition,replace(facts,connector_id='111')))
                    self.assertFalse(matches(condition,replace(facts,direction='unknown')))
            if description in ('COR OPERACOES B3','COR ITAUCOR LIQUIDACAO'):
                self.assertEqual(rule['result']['review'],'SUGGESTED')
                self.assertNotIn('asset',rule['result'])
            if rule['result']['nature'].startswith('AUTOMATIC_'):
                self.assertEqual(rule['result']['participation'],'EXCLUDE')
        self.transaction('native-provent','Entrada COR DIVIDENDOS ABCD3')
        self.assertEqual(self.item('native-provent')['classification_contract']['asset'],'ABCD3')

    def test_rule_direct_amounts_and_dynamic_tickers_are_separated_by_currency(self):
        for key,money,currency in [('one','10.01','BRL'),('two','20.11','USD')]:
            self.transaction(key,'Crédito de provento '+('ABCD3' if key=='one' else 'WXYZ11'),money,currency=currency)
        definition = self.case.customize('provento','Proventos','INVESTMENT_INCOME',prospective=False)
        definition['conditions']['match']='contains'
        definition['conditions'].pop('currency')
        definition['result'].update(extract_asset=True,provent='dividend',participation='INCLUDE')
        saved = self.case.request('rule',{'revision':0,'rule':definition})
        request = {**saved,'scope':{**fixtures.SCOPE,'currency':'ALL'}}
        count = self.case.sql('SELECT count(*) FROM of_classification_events')
        preview = self.case.request('preview',request)
        self.assertEqual(count,self.case.sql('SELECT count(*) FROM of_classification_events'))
        self.assertEqual({(g['currency'],g['amount']) for g in preview['impact']['groups']},{('BRL','10.01'),('USD','20.11')})
        response = self.case.request('apply',{**request,'digest':preview['digest'],'confirmed':True})
        self.assertEqual(response['applied'],2)
        self.assertEqual(self.item('one',ticker='ABCD3')['classification_contract']['asset'],'ABCD3')
        self.assertEqual(self.item('two',currency='USD',ticker='WXYZ11')['classification_contract']['asset'],'WXYZ11')
        definition['enabled']=False
        self.case.request('rule',{**saved,'archived':True,'rule':definition})
        self.assertTrue(self.case.request('catalog')['rules'][0]['archived'])
        self.assertEqual(self.item('one')['classification_contract']['rule_id'],saved['id'])

    def test_manual_selection_digest_replay_and_later_edit_protection(self):
        self.transaction('one','Primeira','25.25')
        self.transaction('two','Segunda','60.05','DEBIT')
        body = {'selection':[self.select('one'),self.select('two')],
                'decision':{'participation':'EXCLUDE','exclusion_reason':'Movimentos internos de teste'}}
        preview = self.case.request('batch_preview',body)
        self.assertEqual(preview['applicable'],2)
        self.assertEqual({(g['direction'],g['amount']) for g in preview['impact']['groups']},{('incoming','25.25'),('outgoing','60.05')})
        self.assertEqual(self.case.sql('SELECT count(*) FROM of_classification_manual_batches'),[(0,)])
        request = {**body,'digest':preview['digest'],'confirmed':True}
        with self.assertRaises(SyncError):
            self.case.request('batch_apply',{**request,'digest':'0'*64})
        batch = self.case.request('batch_apply',request)
        self.assertEqual(batch['applied'],2)
        self.assertTrue(self.case.request('batch_apply',request)['replayed'])
        row = self.item('one',participation='IGNORED')
        self.case.request('manual',{**self.select('one',row['classification']['event']),
                                   'partial':True,'decision':{'participation':'INCLUDE'}})
        self.assertEqual(self.case.request('undo',{'id':batch['id'],'confirmed':True}),{'restored':1,'conflicts':1})
        self.assertTrue(self.item('one')['classification_contract']['included'])
        self.assertNotEqual(self.item('two')['classification_contract']['origin'],'MANUAL')

    def test_suffix_and_range_fail_closed_for_unknown_amount_or_counterparty(self):
        rule = self.case.customize('Loja Fictícia')
        rule['conditions'].update(match='suffix',min_amount='12.50',max_amount='20.00',counterparty='Empresa Fictícia')
        condition=rule_definition(rule)['conditions']
        facts=Facts(('bank-test','account-BANK','fixture'),'Banco','BANK','incoming','PIX Loja Fictícia','pix loja ficticia',
                    'missing',None,'BRL',0,Decimal('12.50'),None)
        self.assertFalse(matches(condition,facts))
        known=replace(facts,counterparty='empresa ficticia')
        self.assertTrue(matches(condition,known))
        self.assertFalse(matches(condition,replace(known,amount=None)))
        self.assertFalse(matches(condition,replace(known,amount=Decimal('20.01'))))


class ContractMigrationTests(unittest.TestCase):
    def test_schema16_upgrade_and_paired_restore(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'synthetic.sqlite'
            backup=Path(temp)/'backup.sqlite'
            before=migrations.MIGRATIONS[:16]
            with patch.object(migrations,'MIGRATIONS',before):
                self.assertEqual(migrations.migrate(path)[-1],16)
            with closing(connect(path)) as db, closing(sqlite3.connect(backup)) as saved:
                db.execute("INSERT INTO categories(name,normalized_name,active) VALUES('Histórica','historica',0)")
                db.backup(saved)
            self.assertEqual(migrations.migrate(path),[17,18,19,20,21,22,23,24])
            self.assertEqual(migrations.migrate(path),[])
            with closing(connect(path)) as db:
                self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(),[])
                self.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0],'ok')
                self.assertEqual(db.execute("SELECT name FROM categories").fetchone()[0],'Histórica')
            with patch.object(migrations,'MIGRATIONS',before):
                with self.assertRaises(migrations.MigrationError):
                    migrations.require_current_schema(path)
                migrations.require_current_schema(backup)
