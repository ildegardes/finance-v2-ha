"""Evidence rules for commercial homonyms."""
from contextlib import closing
from dataclasses import replace
from decimal import Decimal
from hashlib import sha256
import json
import unittest

import test_mcp_management as management
import test_finance_reconciliation_audit as reconciliation

from finance_v2.open_finance_classification import Classifier, Facts, normalize, rule_definition
from finance_v2.open_finance_bulk_rules import _proven_overlap
from finance_v2.open_finance_commercial_evidence import commercial_evidence


def rule(subcategory=None, **commercial):
    return rule_definition({
        'name':'Synthetic retail','description':'','priority':1 if commercial else 999,'enabled':True,
        'conditions':{'connection_id':'synthetic','description':'HOMONIMO PORTO','match':'exact',**commercial},
        'result':{'category':'Alimentacao','nature':'EXPENSE',
                  **({'subcategory':subcategory} if subcategory else {'purpose_resolution':'PROVISIONAL'})},
    })


class CommercialRuleContractTests(unittest.TestCase):
    def test_bulk_commercial_audit_paginates_and_rejects_a_stale_snapshot(self):
        harness = management.ManagementTests()
        self.addCleanup(harness.doCleanups)
        harness.setUp()
        rows = []
        for i in range(2050):
            key = f'synthetic-commercial-{i:04}'
            payload = json.dumps({'id':key,'description':'HOMONIMO PORTO','amount':'55.00',
                                  'currencyCode':'BRL','date':'2026-10-09','status':'POSTED','type':'DEBIT',
                                  'categoryId':'retail' if i%2 else 'restaurant'})
            rows.append(('account-CREDIT',key,payload,sha256(payload.encode()).hexdigest()))
        with closing(harness.app.db()) as db, db:
            db.executemany('''INSERT INTO of_resource_records(connection_id,resource,parent_id,external_id,
                payload_json,payload_hash,state,first_run_id,last_run_id,observed_at)
                SELECT 'bank-test','transactions',?,?,?,?,'PRESENT',id,id,finished_at FROM of_sync_runs
                WHERE connection_id='bank-test' AND state='SUCCEEDED' ORDER BY rowid LIMIT 1''', rows)
        query = {**management.PERIOD,'homonyms_only':True,'search':'Porto','page_size':100}
        result = harness.tool('audit_commercial_classification',query,token=management.READONLY)
        self.assertEqual(result['total'],2050)
        self.assertEqual(result['counts']['homonym_observations'],2050)
        self.assertTrue(result['has_more'])
        self.assertEqual(len(result['items']),100)
        category = {**query,'provider_category_id':'retail'}
        self.assertEqual(harness.tool('audit_commercial_classification',category)['total'],1025)
        last = {**query,'page':21,'snapshot':result['snapshot']}
        final = harness.tool('audit_commercial_classification',last)
        self.assertEqual(len(final['items']),50)
        self.assertFalse(final['has_more'])
        status, rest = harness.fixture.call('classification/commercial-audit',query={**last,'homonyms_only':'1'})
        self.assertEqual(status,200)
        rest.pop('request_id',None)
        self.assertEqual(rest,final)
        row = rows[-1]
        updated = json.dumps({**json.loads(row[2]),'categoryId':'grocery'})
        harness.fixture.case.write('''UPDATE of_resource_records SET payload_json=?,payload_hash=?
            WHERE parent_id=? AND external_id=?''',(updated,sha256(updated.encode()).hexdigest(),*row[:2]))
        self.assertEqual(harness.tool('audit_commercial_classification',last,status=409),'PROJECTION_STALE')

    def test_authorized_exact_revisions_are_prospective_and_keep_the_existing_audit(self):
        harness = management.ManagementTests()
        self.addCleanup(harness.doCleanups)
        harness.setUp()
        definitions = []
        for label,provider_category in (('Loja','synthetic-retail'),('Restaurante','synthetic-food')):
            definition = rule(label,provider_category_id=provider_category)
            definition['name'] = label
            definition['result'].pop('review')
            definition['conditions']['connection_id'] = 'bank-test'
            definitions.append({'revision':0,'rule':definition})
        request = {'rules':definitions}
        self.assertEqual(harness.tool('preview_commercial_classification_rules',request,token=management.READONLY,
                                      status=403),'FORBIDDEN')
        proof = harness.tool('preview_commercial_classification_rules',request)
        self.assertTrue(proof['confirmable'],proof)
        body = {'request':request,'digest':proof['digest'],'confirmation_token':proof['confirmation_token'],
                'confirmed':True,'idempotency_key':'commercial-homonym-fixture'}
        self.assertEqual(harness.tool('confirm_commercial_classification_rules',body,token=management.SECOND,
                                      status=409),'CONFIRMATION_STALE')
        confirmation = harness.tool('confirm_commercial_classification_rules',body)
        self.assertTrue(harness.tool('confirm_commercial_classification_rules',body)['replayed'])
        receipt = harness.tool('get_bulk_classification_rules_result',{'id':confirmation['id']})
        self.assertEqual(receipt['state'],'CONFIRMED')
        self.assertEqual(receipt['count'],2)


class CommercialEvidenceTests(unittest.TestCase):
    def test_homonyms_share_amount_card_and_description(self):
        classifier=Classifier.__new__(Classifier)
        classifier.overrides={}
        classifier.cutoff=100
        classifier.operational_cutoff=100
        classifier.normalize_text=normalize
        classifier.disabled_natives=set()
        classifier.rules={'synthetic':{
            'store':[(101,1,rule('Loja',provider_category_id='synthetic-retail'),'homonimo porto')],
            'food':[(101,1,rule('Restaurante',provider_category_id='synthetic-food'),'homonimo porto')],
            'general':[(99,1,rule('Subcategoria genérica'),'homonimo porto')],
        }}

        def observation(category, sequence, status='POSTED'):
            return Facts.from_observation(
                ('synthetic','same-card',category or 'unknown'),
                {'descriptionRaw':'HOMONIMO PORTO','categoryId':category,'type':'DEBIT',
                 'currencyCode':'BRL','status':status,'amount':'55.00','date':'2026-11-05'},
                'Synthetic issuer','CREDIT','missing',(None,None,'synthetic-binding'),sequence,'run')
        store,restaurant,unknown=(observation(category,102) for category in ('synthetic-retail','synthetic-food',None))
        self.assertEqual(classifier.classify(store,'missing')['subcategory'],'Loja')
        self.assertEqual(classifier.classify(restaurant,'missing')['subcategory'],'Restaurante')
        self.assertNotIn('subcategory',classifier.classify(unknown,'missing'))
        self.assertEqual(classifier.classify(replace(restaurant,sequence=100),'missing')['subcategory'],'Subcategoria genérica')
        self.assertEqual(classifier.classify(unknown,'missing')['purpose_resolution'],'PROVISIONAL')
        self.assertEqual(classifier.classify(unknown,'missing')['commercial_review'],'NO_MATCHING_COMMERCIAL_RULE')
        pending=replace(store,status='PENDING')
        self.assertEqual(pending.key,store.key)
        classifier.overrides[store.key]=(7,{'category':'Alimentacao','subcategory':'Manual','nature':'EXPENSE','origin':'MANUAL'})
        self.assertEqual(classifier.classify(store,'missing')['subcategory'],'Manual')
        self.assertFalse(_proven_overlap(rule(provider_category_id='synthetic-retail')['conditions'],
                                        rule(provider_category_id='synthetic-food')['conditions']))

    def test_conflicting_mcc_and_private_document_have_separate_provenance(self):
        evidence=commercial_evidence({'merchant':{'cnpj':'11.222.333/0001-81','mcc':'5411'},
                                      'creditCardMetadata':{'payeeMCC':'5812'}},'synthetic-binding')
        self.assertEqual(evidence['state'],'CONFLICTING_MCC_OBSERVATIONS')
        self.assertIsNone(evidence['mcc'])
        self.assertEqual(len(evidence['merchant_fingerprint']),64)
        self.assertNotIn('11.222.333/0001-81',str(evidence))
        self.assertIsNone(commercial_evidence({'paymentData':{'payer':{'documentNumber':'12345678901'}}})['merchant_fingerprint'])


class ResidualEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.audit = reconciliation.ReconciliationAuditTests()
        self.addCleanup(self.audit.doCleanups)
        self.audit.setUp()
        self.harness = self.audit.harness
        self.fixture = self.audit.fixture
        self.case = self.audit.case

    def authorize(self, domain, request, key):
        proof = self.harness.tool('preview_'+domain,request)
        body = {'request':request,'digest':proof['digest'],'financial_digest':proof['financial_digest'],
                'confirmation_token':proof['confirmation_token'],
                'confirmed':True,'idempotency_key':key}
        return proof,body

    def instrument(self, proposal, key):
        proof = self.harness.tool('preview_instrument_evidence',proposal)
        return self.harness.tool('confirm_instrument_evidence',{'request':proposal,'digest':proof['digest'],
            'confirmation_token':proof['confirmation_token'],'idempotency_key':key,'confirmed':True})['event']

    def test_pending_outflow_import_requires_exact_current_binding(self):
        key, day, label, amount = 'synthetic-duplicate','2026-10-06','Velarium Assurance','8.21'
        self.audit.manual(label,821,day)
        data = {'id':key,'accountId':'account-BANK','description':label,'amount':amount,'date':day,
                'type':'DEBIT','currencyCode':'BRL','status':'POSTED'}
        self.fixture.resource('transactions','account-BANK',key,data)
        before = self.fixture.totals()
        gap = self.audit.audit(kind='MANUAL_IMPORT')['items'][0]
        self.assertIn('PENDING_OUTGOING_BINDING_REQUIRED',gap['alternatives'][0]['risks'])
        proposal = {'action':'ATTEST','instrument':'BANK','local_id':900,'connection_id':'bank-test',
                    'provider_ref':'account-BANK','valid_from':'2026-10-01','owner_attested':True,
                    'evidence':'Synthetic evidence for bank ownership'}
        binding = self.instrument(proposal,'synthetic-instrument-one')
        audit = self.audit.audit(kind='MANUAL_IMPORT')['items'][0]
        self.assertEqual(audit['status'],'PREVIEWABLE',audit)
        self.assertFalse(audit['alternatives'][0]['risks'])
        request = {'proposals':[audit['proposal']],'scope':management.PERIOD}
        proof, confirmation = self.authorize('bulk_reconciliation',request,'synthetic-pending-import')
        self.assertTrue(proof['confirmable'],proof)
        self.instrument({'action':'REVOKE','association_id':binding['association_id'],'evidence':'Synthetic correction'},
                        'synthetic-instrument-revoke')
        self.assertEqual(self.harness.tool('confirm_bulk_reconciliation',confirmation,status=409),'PROJECTION_STALE')
        self.instrument(proposal,'synthetic-instrument-two')
        row = self.audit.audit(kind='MANUAL_IMPORT')['items'][0]
        request['proposals'] = [row['proposal']]
        _, confirmation = self.authorize('bulk_reconciliation',request,'synthetic-pending-import-restaged')
        receipt = self.harness.tool('confirm_bulk_reconciliation',confirmation)
        persisted = self.harness.tool('get_bulk_reconciliation_result',{'id':receipt['id']})
        self.assertEqual(persisted['state'],'CONFIRMED')
        after = self.fixture.totals()
        for field in ('effective_income','net_consumption','gross_contributions'):
            self.assertEqual(after[field],before[field])
        self.assertEqual(Decimal(after['available_result'])-Decimal(before['available_result']),Decimal(amount))
        self.assertEqual(Decimal(before['pending_outgoing'])-Decimal(after['pending_outgoing']),Decimal(amount))
        self.assertEqual(self.audit.audit(kind='MANUAL_IMPORT')['items'][0]['status'],'LINKED')

    def test_six_linked_payments_explain_partial_coverage_without_new_allocations(self):
        for index in range(6):
            amount = str(120+index)
            bill = self.fixture.bill(f'incomplete-{index}',amount)
            bank = self.fixture.transaction(f'payment-{index}',amount,'CARD_PAYMENT' if index else None,
                                            day='2026-10-20')
            self.fixture.transaction(f'item-{index}','90','EXPENSE',account='account-CREDIT',bill=bill[-1])
            self.fixture.link('BILL_PAYMENT',bank,bill,amount)
        matches = [row for row in self.audit.audit(kind='BILL_PAYMENT',page_size=100)['items']
                   if row['reason']=='BILL_PAYMENT_COVERAGE_GAP']
        self.assertEqual(len(matches),6)
        self.assertEqual(sum(Decimal(row['payment_coverage']['amount']) for row in matches),Decimal(195))
        for row in matches:
            coverage = row['payment_coverage']
            self.assertNotIn('proposal',row)
            self.assertEqual(coverage['suppressed'],'90')
            self.assertEqual(coverage['observed_purchases'],'90')
            self.assertEqual(coverage['observed_charges'],'0')
            self.assertEqual(coverage['observed_credits'],'0')
            self.assertEqual(coverage['payment_gross'],coverage['statement_total'])
            self.assertEqual(coverage['financial_coverage'],'PARTIAL_OR_UNPROVEN')
        self.assertEqual(self.case.sql('SELECT count(*) FROM finance_projection_link_events')[0][0],6)
