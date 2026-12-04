"""Regression for literal prefixes through rule revisions, import and confirmation."""
from dataclasses import replace
from decimal import Decimal
import unittest

from finance_v2.api import Application
from finance_v2.open_finance_classification import Facts, matches
import test_mcp_management as management
import test_open_finance_prospective as prospective


DESCRIPTIONS = (
    'ARMAZEM CAMBOINHAS',
    'ARMAZEM CAMBOINHAS NITEROI BRA',
    'ARMAZEM CAMBOINHASNITEROIBRA',
)
STEM = 'ARMAZEM CAMBOINHAS'


class MatchTests(unittest.TestCase):
    def test_word_boundary_and_normalization(self):
        examples = (*DESCRIPTIONS, '  ÁrmAzém,   Camboinhas—Niterói / BRa  ',
                    'Armazém  CAMBOINHASNiteróiBra', 'OUTRO ARMAZEM CAMBOINHASNITEROIBRA',
                    'ARMAZEM CAMBOINHASMERCEARIA')
        expected_word = (True, True, False, True, False, False, False)
        expected_literal = (True, True, True, True, True, False, True)
        for description, word, literal in zip(examples, expected_word, expected_literal):
            with self.subTest(description=description):
                fact = Facts.from_observation(('test','account','transaction'),{'description':description},
                                              '', 'BANK','missing',None,1,None)
                self.assertEqual(matches({'match':'prefix','description':STEM},fact),word)
                self.assertEqual(matches({'match':'literal_prefix','description':'ármAzém, camboínhas'},fact),literal)

    def test_other_modes_keep_their_boundaries(self):
        fact = Facts.from_observation(('test','account','txn'),{'description':'Armazém, CAMBOINHAS Niterói'},
                                      '', 'BANK','missing',None,1,None)
        for mode,description,expected in (
            ('exact','armazem camboinhas niteroi',True), ('exact',STEM,False),
            ('original','Armazém, CAMBOINHAS Niterói',True), ('original',fact.normalized,False),
            ('contains','camboinhas niteroi',True), ('contains','camboinh',False),
            ('suffix','niteroi',True), ('suffix','teroi',False),
            ('terms','niteroi armazem',True), ('terms','niteroi arma',False),
        ):
            with self.subTest(mode=mode,description=description):
                self.assertEqual(matches({'match':mode,'description':description},fact),expected)
        prefixed = replace(fact, normalized='entrada armazem camboinhasniteroibra')
        scope = {'description':STEM, 'optional_prefix':'entrada'}
        self.assertTrue(matches({**scope,'match':'literal_prefix'},prefixed))
        self.assertFalse(matches({**scope,'match':'prefix'},prefixed))
        self.assertFalse(matches({**scope,'match':'literal_prefix','account_id':'another'},prefixed))


class RuleTests(unittest.TestCase):
    def setUp(self):
        self.run_fixture = prospective.ProspectiveTests()
        self.addCleanup(self.run_fixture.doCleanups)
        self.run_fixture.setUp()
        self.case = self.run_fixture.case
        self.db_fixture = self.run_fixture.legacy

    def contents(self, mode, *, category='Mercearia sintética', priority=100):
        rule = self.db_fixture.customize(STEM,category=category,nature='EXPENSE',priority=priority)
        rule['conditions'].update(match=mode,direction='outgoing')
        return rule

    def save(self, mode, key, *, current=None, priority=100, category='Mercearia sintética'):
        args={'rule':self.contents(mode,priority=priority,category=category),
              'idempotency_key':key,'revision':current['revision'] if current else 0}
        if current:
            args['id']=current['id']
        return self.case.tool('save_classification_rule',args)

    def test_discovery_and_rest_save(self):
        status, result = self.case.fixture.call('classification/rule',
            {'rule':self.contents('literal_prefix'),'revision':0})
        self.assertEqual(status,200,result)
        catalog=self.case.tool('get_classification_catalog')
        rule=next(row for row in catalog['rules'] if row['id']==result['id'])
        self.assertEqual(rule['conditions']['match'],'literal_prefix')
        spec=Application.openapi(None)['paths']['/api/v2/open-finance/classification/rule']['post']
        schema=spec['requestBody']['content']['application/json']['schema']['properties']['rule']['properties']
        advertised=schema['conditions']['properties']['match']['enum']
        _, tools=self.case.rpc('tools/list')
        entry=next(row for row in tools['tools'] if row['name']=='finance_save_classification_rule')
        mcp=entry['inputSchema']['properties']['rule']['properties']['conditions']['properties']['match']['enum']
        self.assertEqual(mcp,advertised)
        self.assertIn('literal_prefix',mcp)

    def test_prospective_revision_keeps_history_and_import_audit_is_idempotent(self):
        old=self.save('prefix','literal-prefix-fixture-original')
        for number, description in enumerate(DESCRIPTIONS):
            self.run_fixture.add(f'old-{number}',description,'DEBIT')
        self.run_fixture.sync()
        current=self.run_fixture.movements_by_id()
        self.assertEqual([current[f'old-{i}']['state'] for i in range(3)],['CLASSIFIED','CLASSIFIED','PENDING'])

        new=self.save('literal_prefix','literal-prefix-fixture-revision',current=old)
        self.assertEqual(new['revision'],2)
        self.run_fixture.add('new-concat',DESCRIPTIONS[-1],'DEBIT')
        run=self.run_fixture.sync()
        current=self.run_fixture.movements_by_id()
        self.assertEqual(current['old-2']['state'],'PENDING')
        self.assertEqual(current['old-0']['rule_revision'],1)
        self.assertEqual((current['new-concat']['rule_id'],current['new-concat']['rule_revision']),
                         (old['id'],2))
        audit=self.case.tool('get_classification_audit')['prospective_events']
        new_event=next(entry for entry in audit if entry['transaction_id']=='new-concat')
        self.assertEqual(new_event['run_id'],run)
        self.assertEqual(new_event['decision']['evidence'],STEM)
        self.assertEqual(new_event['decision']['origin'],'CUSTOM')
        self.run_fixture.sync()
        self.assertEqual(self.case.tool('get_classification_audit')['prospective_events'],audit)

    def test_historical_adjusted_preview_confirm_audit_and_undo(self):
        self.run_fixture.add('old-joined',DESCRIPTIONS[-1],'DEBIT',amount=30)
        self.run_fixture.add('old-exact',DESCRIPTIONS[0],'DEBIT',amount=10)
        self.run_fixture.add('manual',DESCRIPTIONS[1],'DEBIT',amount=20)
        self.run_fixture.sync()
        self.db_fixture.label('manual','TAX','Protegido')
        old=self.save('prefix','literal-history-fixture-create')
        scope={**management.PERIOD,'history':False,'currency':'BRL'}
        request={'id':old['id'],'revision':old['revision'],'scope':scope}
        original=self.case.tool('preview_classification_rule_history',request)
        self.assertEqual(original['direct']['counts'],{'matched':2,'manual':1,'apply':1})
        new=self.save('literal_prefix','literal-history-fixture-revise',current=old)
        request['revision']=new['revision']
        preview=self.case.tool('preview_classification_rule_history',request)
        self.assertEqual(preview['direct']['counts'],{'matched':3,'manual':1,'apply':2})
        self.assertEqual(self.run_fixture.movements_by_id()['old-joined']['state'],'PENDING')
        before,after=(Decimal(preview['adjusted'][key]['currencies']['BRL']['net_consumption'])
                      for key in ('before','after'))
        self.assertEqual(after-before,Decimal('40'))
        batch=self.case.confirm('confirm_classification_rule_history',request,preview)
        self.assertEqual(batch['applied'],2)
        self.assertTrue(self.case.confirm('confirm_classification_rule_history',request,preview)['replayed'])
        actual=self.case.tool('get_adjusted_projection',management.PERIOD)['currencies']['BRL']
        self.assertEqual(Decimal(actual['net_consumption']),after)
        audit=self.case.tool('get_classification_audit')
        self.assertTrue(any(row['rule_id']==old['id'] and row['revision']==2 for row in audit['rules']))
        self.assertTrue(any(row['id']==batch['id'] for row in audit['batches']))
        undo={'id':batch['id']}
        reversal=self.case.tool('preview_classification_undo',undo)
        result=self.case.confirm('confirm_classification_undo',undo,reversal,idempotency_key='literal-history-fixture-undo')
        self.assertEqual(result['restored'],2)
        restored=self.case.tool('get_adjusted_projection',management.PERIOD)['currencies']['BRL']
        self.assertEqual(Decimal(restored['net_consumption']),before)
        self.assertEqual(self.run_fixture.movements_by_id()['manual']['category'],'Protegido')

    def test_priority_ties_and_manual_decisions(self):
        first=self.save('literal_prefix','literal-conflict-fixture-first')
        self.save('literal_prefix','literal-conflict-fixture-peer',category='Outra categoria')
        self.run_fixture.add('conflict',DESCRIPTIONS[-1],'DEBIT')
        self.run_fixture.sync()
        self.assertEqual(self.run_fixture.movements_by_id()['conflict']['review'],'CONFLICT')
        final=self.save('literal_prefix','literal-conflict-fixture-priority',current=first,priority=200)
        self.run_fixture.add('higher',DESCRIPTIONS[-1],'DEBIT')
        self.run_fixture.sync()
        row=self.run_fixture.movements_by_id()['higher']
        self.assertEqual((row['rule_id'],row['rule_revision']),(first['id'],final['revision']))
        self.db_fixture.label('higher','TAX','Protegido')
        self.run_fixture.movements['higher']['amount']=11
        self.run_fixture.sync()
        self.assertEqual(self.run_fixture.movements_by_id()['higher']['origin'],'MANUAL')
