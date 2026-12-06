"""Reproduce operational accounting discrepancies with synthetic ledgers."""
import unittest
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from contextlib import closing
from datetime import date
from decimal import Decimal
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import test_finance_phase35_batch as phase35
import test_open_finance_bulk as bulk
from finance_v2.db import connect
from finance_v2.domain.catalog import create_card
from finance_v2.domain.expenses import logical_delete_expense
from finance_v2.domain.invoices import close_invoice
from finance_v2.domain.recurrence import change_this_and_future, create_series, materialize
from finance_v2.mcp_management_open_finance import _portfolio


class ReversalIntegrityTests(unittest.TestCase):
    setUp = phase35.BatchTests.setUp
    _confirmed = phase35.BatchTests._confirmed

    def proposal(self, amount, *, prior_payment=False, separate_bill=False, classified=False):
        bill = self.fixture.bill('original-bill','556.80')
        original = self.fixture.transaction('synthetic-purchase','556.80','EXPENSE',account='account-CREDIT',bill=bill[-1])
        self.fixture.transaction('synthetic-unrelated','92.41','EXPENSE',account='account-CREDIT',bill=bill[-1])
        credit_bill = self.fixture.bill('later-bill','0','2026-10-23') if separate_bill else bill
        credit = self.fixture.transaction('synthetic-credit',amount,'REVERSAL' if classified else None,'CREDIT',
                                          account='account-CREDIT',bill=credit_bill[-1])
        if prior_payment:
            bank = self.fixture.transaction('synthetic-payment','556.80','CARD_PAYMENT')
            payment = self.fixture.link('BILL_PAYMENT',bank,bill,'556.80')
        else:
            payment = None
        return {'proposals':[{'kind':'REVERSAL','left':credit,'right':original,'amount':amount,'currency':'BRL',
                              'evidence':'Synthetic card statement'}]}, payment

    def test_same_bill_blocks_464_39_of_unexplained_payment_resurfacing(self):
        body,payment = self.proposal('556.80',prior_payment=True)
        preview = self.tool('preview_bulk_reconciliation',body)
        self.assertFalse(preview['confirmable'])
        self.assertNotIn('confirmation_token',preview)
        finding, = preview['financial_findings']
        self.assertEqual(finding['link_id'],payment['id'])
        self.assertEqual(finding['payment_returning_to_pending'],'464.39')
        self.assertEqual(finding['currency'],'BRL')
        self.assertEqual(self.case.sql('SELECT count(*) FROM finance_projection_link_events'),[(1,)])

    def test_later_bill_refund_preserves_the_original_payment(self):
        body,_ = self.proposal('556.80',prior_payment=True,separate_bill=True)
        preview = self.tool('preview_bulk_reconciliation',body)
        self.assertTrue(preview['confirmable'],preview)
        self.tool('confirm_bulk_reconciliation',self._confirmed(body,preview,'phase36-later-credit'))
        self.assertEqual(self.fixture.totals()['pending_outgoing'],'0')

    def test_two_paid_allocations_explain_exactly_what_would_return_to_pending(self):
        body,_ = self.proposal('556.80')
        bill = ['OF_BILL','bank-test','account-CREDIT','original-bill']
        for index,value in enumerate(('300','256.80')):
            bank = self.fixture.transaction(f'synthetic-settlement-{index}',value,'CARD_PAYMENT',day='2026-10-02')
            self.fixture.link('BILL_PAYMENT',bank,bill,value)
        body['scope'] = {'start':'2026-10-20','end':'2026-10-31'}
        staged = self.tool('preview_bulk_reconciliation',body)
        self.assertFalse(staged['confirmable'])
        self.assertEqual(staged['financial_finding_count'],2)
        self.assertEqual(sum(Decimal(row['payment_returning_to_pending']) for row in staged['financial_findings']),
                         Decimal('464.39'))

    def test_financial_findings_have_an_independent_next_page(self):
        request,_ = self.proposal('556.80')
        self.case.write("UPDATE of_resource_records SET state='NOT_SEEN' WHERE external_id='synthetic-unrelated'")
        bill = ['OF_BILL','bank-test','account-CREDIT','original-bill']
        for index,value in enumerate(['10']*51+['46.80']):
            bank = self.fixture.transaction(f'synthetic-payment-page-{index:02}',value,'CARD_PAYMENT')
            self.fixture.link('BILL_PAYMENT',bank,bill,value)
        first = self.tool('preview_bulk_reconciliation',request)
        self.assertFalse(first['confirmable'])
        self.assertEqual(first['financial_finding_count'],52)
        self.assertTrue(first['details_truncated'])
        self.assertEqual(first['next_detail_offset'],50)
        second = self.tool('preview_bulk_reconciliation',{**request,'detail_offset':first['next_detail_offset']})
        self.assertEqual(second['digest'],first['digest'])
        self.assertEqual(len(second['financial_findings']),2)
        self.assertIsNone(second['next_detail_offset'])

    def test_verified_statement_components_preserve_payment_even_with_unknown_credit(self):
        body,_ = self.proposal('556.80',prior_payment=True)
        bill = ['OF_BILL','bank-test','account-CREDIT','original-bill']
        self.fixture.link('BILL_BASIS',bill,components={'previous_balance':'0','refinanced_principal':'0',
                                                       'new_charges':'0','credits':'556.80'})
        staged = self.tool('preview_bulk_reconciliation',body)
        self.assertTrue(staged['confirmable'])
        self.assertEqual(Decimal(staged['adjusted_delta']['BRL']['pending_outgoing']),Decimal(0))
        self.tool('confirm_bulk_reconciliation',self._confirmed(body,staged,'phase36-attested-statement'))
        self.assertEqual(Decimal(self.fixture.totals()['breakdown']['reconciled_bill_payments']),Decimal('556.80'))

    def test_partial_refunds_reject_overallocation_and_reverse_only_selected_credit(self):
        bill = self.fixture.bill('allocation-bill','92.45')
        original = self.fixture.transaction('allocation-original','92.45','EXPENSE',
                                            account='account-CREDIT',bill=bill[-1])
        proposals = []
        for index,amount in enumerate(('63.55','28.90','0.01')):
            source = self.fixture.transaction(f'allocation-credit-{index}',amount,None,'CREDIT',
                                              account='account-CREDIT',bill=bill[-1])
            proposals.append({'kind':'REVERSAL','left':source,'right':original,'amount':amount,'currency':'BRL',
                              'evidence':'Synthetic statement evidence'})
        request = {'proposals':proposals[:1]}
        preview = self.tool('preview_bulk_reconciliation',request)
        self.tool('confirm_bulk_reconciliation',self._confirmed(request,preview,'phase36-first-refund'))
        self.assertEqual(Decimal(self.fixture.totals()['net_consumption']),Decimal('28.90'))
        over = self.tool('preview_bulk_reconciliation',{'proposals':proposals[1:]})
        self.assertFalse(over['confirmable'])
        self.assertTrue(any(item['reason']=='ALLOCATION_EXCEEDS_SOURCE' for item in over['items']))
        request = {'proposals':proposals[1:2]}
        valid = self.tool('preview_bulk_reconciliation',request)
        saved = self.tool('confirm_bulk_reconciliation',self._confirmed(request,valid,'phase36-second-refund'))
        self.assertEqual(Decimal(self.fixture.totals()['net_consumption']),Decimal(0))
        chosen, = self.tool('get_bulk_reconciliation_result',{'id':saved['id']})['items']
        request = {'ids':[chosen['id']],'reason':'Synthetic correction to the selected refund'}
        valid = self.tool('preview_bulk_reconciliation_undo',request)
        self.tool('confirm_bulk_reconciliation_undo',self._confirmed(request,valid,'phase36-selective-undo'))
        self.assertEqual(Decimal(self.fixture.totals()['net_consumption']),Decimal('28.90'))
        event, = self.tool('get_bulk_reconciliation_result',{'id':saved['id']})['items']
        self.assertEqual(event['current_state'],'REVERSED')

    def test_nineteen_prospective_rules_are_audited_without_reclassifying_history(self):
        rules = []
        for index in range(19):
            rule = self.case.customize(f'Regra sintética {index:02}', 'Serviços', 'EXPENSE')
            rule['conditions'].update(direction='outgoing', match='exact')
            rules.append({'revision':0,'rule':rule})
        request = {'rules':rules}
        preview = self.tool('preview_bulk_classification_rules',request)
        self.assertTrue(preview['confirmable'],preview)
        proof = self._confirmed(request,{**preview,'financial_digest':None},'phase36-19-rules')
        proof.pop('financial_digest',None)
        result = self.tool('confirm_bulk_classification_rules',proof)
        self.assertEqual(result['count'],19)
        self.assertTrue(self.tool('confirm_bulk_classification_rules',proof)['replayed'])
        undo = {'id':result['id']}
        reverse = self.tool('preview_bulk_classification_rules_undo',undo)
        proof = self._confirmed(undo,{**reverse,'financial_digest':None},'phase36-19-rules-undo')
        proof.pop('financial_digest',None)
        self.tool('confirm_bulk_classification_rules_undo',proof)
        self.assertEqual(self.case.sql('SELECT count(*) FROM of_classification_events'),[(0,)])

    def test_manual_card_candidate_search_uses_the_purchase_day_and_projects_at_maturity(self):
        clock = self.fixture.app.clock
        with closing(connect(self.case.db)) as db:
            db.execute("INSERT INTO categories VALUES(901,'Assinaturas','assinaturas',1)")
            card = create_card(db,'Cartão sintético','MANUAL',None,date(2026,1,1),15,25)
            series,_ = create_series(db,start_date=date(2026,10,1),description='Assinatura de teste',category_id=901,
                frequency='MONTHLY',base_day=1,amount_cents=2245,payment_method='CREDIT_CARD',account_id=None,
                card_id=card,due_rule='INVOICE',due_offset_days=None,due_day=None,tags=(),actor='fixture',
                correlation_id='synthetic-invoice',clock=clock,materialize_through=date(2026,10,25))
            expense = db.execute('SELECT id,invoice_id FROM expenses WHERE recurring_series_id=?',(series,)).fetchone()
            close_invoice(db,expense['invoice_id'],'fixture','fixture-close',clock)
        bill = self.fixture.bill('subscription-card-bill','22.45',due='2026-10-25')
        source = self.fixture.transaction('subscription-charge','22.45','EXPENSE',day='2026-10-01',
                                          account='account-CREDIT',bill=bill[-1])
        status,candidates = self.fixture.call('reconciliation/candidates',{'source':source})
        self.assertEqual(status,200,candidates)
        target, = candidates['items']
        self.assertEqual((target['distance_days'],target['purchase_date'],target['appropriation_date']),
                         (0,'2026-10-01','2026-10-25'))
        before = self.fixture.totals()
        saved = self.fixture.link('MANUAL_IMPORT',source,target['reference'],'22.45')
        self.assertEqual(self.fixture.totals()['net_consumption'],'22.45')
        status,_ = self.fixture.call('reconciliation/reverse',{'id':saved['id'],'revision':1,
                                      'reason':'Synthetic test reversal','confirmed':True})
        self.assertEqual(status,200)
        self.assertEqual(self.fixture.totals(),before)

    def test_external_statement_reports_each_missing_prerequisite_on_mcp_and_rest(self):
        left = self.fixture.transaction('external-incomplete','914.37','CARD_PAYMENT',participation='INCLUDE')
        evidence = {'kind':'BILL_PAYMENT','left':left,'currency':'BRL','amount':'914.37',
                    'external_card':{'label':'Cartão teste','due_date':'2026-10-20'},
                    'evidence':'Synthetic statement and separate payment date'}
        variants = [
            (evidence, 'EXTERNAL_CARD_OWNER_ATTESTATION_REQUIRED'),
            ({**evidence,'owner_attested':True}, 'EXTERNAL_CARD_STATEMENT_REFERENCE_REQUIRED'),
            ({**evidence,'owner_attested':True,'right':['EXTERNAL_STATEMENT','test','cycle-2026-10-21']},
             'EXTERNAL_CARD_STATEMENT_CYCLE_MISMATCH'),
            ({**evidence,'owner_attested':True,'right':['EXTERNAL_STATEMENT','test','cycle-2026-10-20'],
              'external_card':{**evidence['external_card'],'date_basis':'ESTIMATED'}},
             'EXTERNAL_CARD_DUE_DATE_UNVERIFIED'),
            ({**evidence,'owner_attested':True,'right':['EXTERNAL_STATEMENT','test','cycle-2026-10-20'],'amount':'0'},
             'EXTERNAL_CARD_PAYMENT_AMOUNT_INVALID'),
        ]
        for item,reason in variants:
            with self.subTest(reason=reason):
                request = {'proposals':[item]}
                preview = self.tool('preview_bulk_reconciliation',request)
                status,direct = self.fixture.call('reconciliation/bulk/preview',request)
                self.assertEqual(status,200,direct)
                self.assertEqual(direct['items'],preview['items'])
                self.assertEqual(preview['items'][0]['reason'],reason)
                self.assertFalse(preview['confirmable'])
                self.assertNotIn('confirmation_token',preview)
        self.assertEqual(self.case.sql('SELECT count(*) FROM finance_projection_link_events'),[(0,)])

    def test_authorized_partial_refund_in_later_bill_remains_previewable(self):
        request,_ = self.proposal('85.29',prior_payment=True,separate_bill=True)
        preview = self.tool('preview_bulk_reconciliation',request)
        self.assertTrue(preview['confirmable'],preview)
        self.assertEqual(preview['amounts']['BRL'],'85.29')
        self.assertFalse(preview.get('financial_findings'))
        self.assertEqual(self.case.sql('SELECT count(*) FROM finance_projection_link_events'),[(1,)])

    def test_external_statements_batch_is_idempotent_and_reverses_without_duplicate_spend(self):
        proposals = []
        for i,amount in enumerate(('914.37','395.00')):
            payment = self.fixture.transaction(f'external-bank-{i}',amount,'CARD_PAYMENT',participation='INCLUDE')
            proposals.append({'kind':'BILL_PAYMENT','left':payment,
                              'right':['EXTERNAL_STATEMENT',f'card-test-{i}','cycle-2026-10-20'],
                              'amount':amount,'currency':'BRL','owner_attested':True,
                              'external_card':{'label':'Cartão teste','due_date':'2026-10-20','date_basis':'STATEMENT'},
                              'evidence':'Synthetic source statement'})
        self.assertTrue(self.tool('preview_bulk_reconciliation',{'proposals':proposals[:1]})['confirmable'])
        request = {'proposals':proposals}
        preview = self.tool('preview_bulk_reconciliation',request)
        self.assertTrue(preview['confirmable'],preview)
        self.assertEqual(Decimal(preview['adjusted_delta']['BRL']['adjusted_outgoing']),Decimal(0))
        self.assertEqual(Decimal(preview['adjusted_delta']['BRL']['available_result']),Decimal(0))
        self.assertEqual(preview['adjusted_delta']['BRL']['net_consumption'],'1309.37')
        proof = self._confirmed(request,preview,'phase36-statement-replay')
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: self.tool('confirm_bulk_reconciliation',proof),range(2)))
        self.assertEqual({row['replayed'] for row in results},{False,True})
        self.assertEqual({row['id'] for row in results},{results[0]['id']})
        self.assertEqual(self.case.sql('SELECT count(*) FROM finance_projection_link_events'),[(2,)])
        current = self.fixture.totals()
        self.assertEqual(current['net_consumption'],'1309.37')
        self.assertEqual(current['adjusted_outgoing'],'1309.37')
        self.assertEqual(current['pending_outgoing'],'0')
        events = self.tool('get_bulk_reconciliation_result',{'id':results[0]['id']})['items']
        undo = {'ids':[event['id'] for event in events],'reason':'Synthetic reversal'}
        staged = self.tool('preview_bulk_reconciliation_undo',undo)
        self.tool('confirm_bulk_reconciliation_undo',self._confirmed(undo,staged,'phase36-statement-reverse'))
        self.assertEqual(self.fixture.totals()['pending_outgoing'],'1309.37')

    def test_external_card_fallback_progressively_replaced_by_linked_detail(self):
        left = self.fixture.transaction('external-payment','1000','CARD_PAYMENT',participation='INCLUDE')
        bill = ['OF_BILL','bank-test','account-CREDIT','external-bill']
        request = {'proposals':[{'kind':'BILL_PAYMENT','left':left,'right':bill,'amount':'1000','currency':'BRL',
                                 'owner_attested':True,'evidence':'Synthetic external statement',
                                 'external_card':{'label':'Cartão sintético','due_date':'2026-10-20'}}]}
        staged = self.tool('preview_bulk_reconciliation',request)
        saved = self.tool('confirm_bulk_reconciliation',self._confirmed(request,staged,'phase36-external'))
        self.assertEqual(self.fixture.totals()['breakdown']['estimated_external_card_consumption'],'1000')
        self.fixture.bill(bill[-1],'1000')
        self.fixture.transaction('verified-part','600','EXPENSE',account='account-CREDIT',bill=bill[-1])
        partial = self.fixture.totals()
        self.assertEqual(partial['breakdown']['estimated_external_card_consumption'],'400')
        self.assertEqual(partial['net_consumption'],'1000')
        self.fixture.transaction('verified-remainder','400','EXPENSE',account='account-CREDIT',bill=bill[-1])
        full = self.fixture.totals()
        self.assertNotIn('estimated_external_card_consumption',full['breakdown'])
        self.assertEqual((full['net_consumption'],full['adjusted_outgoing']),('1000','1000'))
        events = self.tool('get_bulk_reconciliation_result',{'id':saved['id']})['items']
        undo = {'ids':[events[0]['id']],'reason':'Synthetic reversal'}
        staged = self.tool('preview_bulk_reconciliation_undo',undo)
        self.tool('confirm_bulk_reconciliation_undo',self._confirmed(undo,staged,'phase36-external-undo'))
        self.assertEqual(self.fixture.totals()['pending_outgoing'],'1000')

    def test_unknown_original_is_classified_before_confirming_grouped_refunds(self):
        bill = self.fixture.bill('partial-credits','0')
        refs = [self.fixture.transaction(f'marketplace-{index}',amount,None,direction,account='account-CREDIT',bill=bill[-1])
                for index,(amount,direction) in enumerate((('92.45','DEBIT'),('63.55','CREDIT'),('28.90','CREDIT')))]
        self.case.write("""UPDATE of_resource_records SET payload_json=json_set(payload_json,'$.description','Loja teste 95')
                            WHERE external_id LIKE 'marketplace-%'""")
        args = {'kind':'REVERSAL'}
        initial = self.tool('get_bulk_reconciliation_groups',args)['items']
        self.assertTrue(all(row['reason']=='ORIGINAL_CLASSIFICATION_REQUIRED' for row in initial))
        self.fixture.transaction('marketplace-duplicate','92.45',None,'DEBIT',
                                 account='account-CREDIT',bill=bill[-1])
        self.case.write("""UPDATE of_resource_records SET payload_json=json_set(payload_json,'$.description','Loja teste 95')
                            WHERE external_id='marketplace-duplicate'""")
        ambiguous = self.tool('get_bulk_reconciliation_groups',args)['items']
        self.assertEqual(len(ambiguous),2)
        self.assertTrue(all(row['reason']=='REVERSAL_COUNTERPART_AMBIGUOUS' and row.get('proposal') is None for row in ambiguous))
        self.case.write("UPDATE of_resource_records SET state='NOT_SEEN' WHERE external_id='marketplace-duplicate'")

        self.case.request('manual',{'identity':dict(zip(('connection_id','account_id','transaction_id'),refs[0][1:])),
                                    'event':None,'decision':{'category':'Compra sintética','nature':'EXPENSE'}})
        choices = self.tool('get_bulk_reconciliation_groups',args)['items']
        self.assertEqual(len(choices),2)
        request = {'proposals':[row['proposal'] for row in choices]}
        preview = self.tool('preview_bulk_reconciliation',request)
        self.tool('confirm_bulk_reconciliation',self._confirmed(request,preview,'phase36-multiple-refunds'))
        self.assertEqual(Decimal(self.fixture.totals()['net_consumption']),Decimal(0))

    def test_independent_financial_audit_paginates_rest_and_mcp_with_same_snapshot(self):
        path = Path(__file__).resolve().parents[1]/'tools'/'finance_v17_projection_audit.py'
        spec = spec_from_file_location('finance_projection_audit',path)
        audit = module_from_spec(spec)
        spec.loader.exec_module(audit)
        self.fixture.transaction('bank-paginated-in','200.22','INCOME','CREDIT',day='2026-10-04')
        self.fixture.transaction('bank-paginated-out','34.12','EXPENSE',day='2026-10-05')
        for index in range(26):
            self.fixture.transaction(f'bank-paginated-out-{index}','15.25','EXPENSE',day='2026-10-06')
        self.fixture.transaction('outside-snapshot','11.00','EXPENSE',day='2026-09-02')
        body,_ = self.proposal('10',separate_bill=True)
        planned = self.tool('preview_bulk_reconciliation',body)
        self.tool('confirm_bulk_reconciliation',self._confirmed(body,planned,'phase36-audit-credit'))

        def rest(args):
            query = {key:str(int(value)) if isinstance(value,bool) else str(value) for key,value in args.items()}
            status,result = self.fixture.call('adjusted',query=query)
            self.assertEqual(status,200,result)
            return result

        def mcp(args):
            return self.tool('get_adjusted_projection',args)

        scope = {'start':'2026-10-01','end':'2026-10-31'}
        result = audit.audit(rest,mcp,scope,25)
        self.assertTrue(result['passed'],result)
        self.assertGreater(result['pages_per_api'],1)
        self.assertFalse(result['differences'])

        def corrupt(args):
            data = mcp(args)
            if args.get('page')==2:
                original = mcp({**args,'page':1})['items'][0]
                data['items'][0]['id'] = original['id']
            return data

        with self.assertRaisesRegex(audit.AuditError,'repetido'):
            audit.audit(rest,corrupt,scope,25)

    def test_canonical_snapshot_invariants_match_for_web_and_mcp(self):
        self.fixture.transaction('payroll','10000','SALARY','CREDIT')
        self.fixture.transaction('purchase','4000','EXPENSE')
        self.fixture.transaction('application','3000','APPLICATION')
        direct = self.fixture.read(diagnostics='1')
        mcp = self.tool('get_adjusted_projection',{'start':'2026-10-01','end':'2026-10-31','diagnostics':True})
        self.assertEqual(direct['currencies'],mcp['currencies'])
        self.assertEqual(direct['diagnostics']['invariants'],mcp['diagnostics']['invariants'])
        self.assertTrue(mcp['diagnostics']['invariants']['balanced'])
        self.assertEqual(mcp['currencies']['BRL']['available_result'],'3000')

    def test_single_purchase_date_reassigns_cycle_preserving_amount_and_logical_slot(self):
        clock = self.fixture.app.clock
        with closing(connect(self.case.db)) as db:
            db.execute("INSERT INTO categories(id,name,normalized_name,active) VALUES (901,'Streaming','streaming',1)")
            card = create_card(db,'Cartão sintético','MANUAL',None,date(2026,1,1),20,25)
            series,_ = create_series(db,start_date=date(2026,11,30),description='Assinatura sintética',category_id=901,
                frequency='MONTHLY',base_day=30,amount_cents=5590,payment_method='CREDIT_CARD',account_id=None,
                card_id=card,due_rule='INVOICE',due_offset_days=None,due_day=None,tags=(),actor='fixture',
                correlation_id='synthetic-series',clock=clock,materialize_through=date(2027,1,31))
            before = [tuple(row) for row in db.execute("""SELECT id,expense_date,invoice_id,recurrence_occurrence_key
                         FROM expenses WHERE recurring_series_id=? ORDER BY id""",(series,))]
        self.assertEqual(len(before),3)
        expense = before[0][0]
        request = {'expense_id':expense,'new_purchase_date':'2026-11-10','expected_amount_cents':5590}
        self.assertEqual(self.tool('preview_occurrence_due_date',{**request,'expected_amount_cents':5990},status=409),'CONFLICT')
        staged = self.tool('preview_occurrence_due_date',request)
        self.assertIsNone(staged['ledger_due_date'])
        self.assertEqual(staged['prospective_invoice']['due_date'],'2026-11-25')
        self.assertEqual(staged['purchase_date_after'],'2026-11-10')
        saved = self.manager.confirm('confirm_occurrence_due_date',request,staged,idempotency_key='phase36-move-purchase')
        changed = self.case.sql('SELECT expense_date,recurrence_occurrence_key,amount_cents FROM expenses WHERE id=?',(expense,))
        self.assertEqual(changed,[('2026-11-10',before[0][-1],5590)])
        undo = {'expense_id':expense,'reverse_event':saved['event']}
        staged = self.tool('preview_occurrence_due_date',undo)
        self.manager.confirm('confirm_occurrence_due_date',undo,staged,idempotency_key='phase36-undo-purchase')
        self.assertEqual(self.case.sql("""SELECT id,expense_date,invoice_id,recurrence_occurrence_key FROM expenses
                                  WHERE recurring_series_id=? ORDER BY id""",(series,)),before)

    def test_large_taxonomy_is_idempotent_and_can_archive_unused_creations(self):
        request = {'categories':[{'key':f'parent-{i}','name':f'Categoria teste {i}'} for i in range(15)],
                   'subcategories':[{'parent_key':f'parent-{i%15}','name':f'Subcategoria teste {i}'} for i in range(62)]}
        preview = self.tool('preview_finance_taxonomy_batch',request)
        self.assertTrue(preview['confirmable'])
        self.assertEqual(self.case.sql('SELECT count(*) FROM of_finance_subcategories'),[(0,)])
        proof = self._confirmed(request,{**preview,'financial_digest':None},'phase36-taxonomy')
        proof.pop('financial_digest')
        result = self.tool('confirm_finance_taxonomy_batch',proof)
        self.assertEqual(result['count'],77)
        self.assertTrue(self.tool('confirm_finance_taxonomy_batch',proof)['replayed'])
        audit = self.tool('get_finance_taxonomy_batch',{'event':result['event']})
        self.assertEqual(len(audit['items']),77)
        ids = self.case.sql('SELECT id FROM of_finance_subcategories ORDER BY id')
        undo = {'reverse_event':result['event']}
        preview = self.tool('preview_finance_taxonomy_batch',undo)
        self.tool('confirm_finance_taxonomy_batch',{'request':undo,'digest':preview['digest'],
                  'confirmation_token':preview['confirmation_token'],'confirmed':True,'idempotency_key':'phase36-taxonomy-undo'})
        self.assertEqual(self.case.sql('SELECT id FROM of_finance_subcategories ORDER BY id'),ids)
        self.assertEqual(self.case.sql('SELECT count(*) FROM of_finance_subcategories WHERE active=1'),[(0,)])

    def test_category_only_patch_preserves_notes_and_economics(self):
        self.fixture.official_expense(999)
        self.case.write("""INSERT INTO of_finance_subcategories(category_id,name,normalized_name)
                           VALUES(900,'Subcategoria sintética','subcategoria sintetica')""")
        ref = self.fixture.transaction('category-patch-sale','121.55','EXPENSE',note='Justificativa sintética',
                                       participation='INCLUDE')
        ident = dict(zip(('connection_id','account_id','transaction_id'),ref[1:]))
        evt, = self.case.sql("SELECT id FROM of_classification_events WHERE transaction_id=?",(ref[-1],))[0]
        child, = self.case.sql('SELECT id FROM of_finance_subcategories')[0]
        totals = self.fixture.totals()
        request = {'patches':[{'identity':ident,'event':evt,'category_id':900,'subcategory_id':child}]}
        direct = self.tool('preview_category_patch',request)
        self.assertEqual(direct['adjusted']['before']['currencies'],direct['adjusted']['after']['currencies'])
        proof = self._confirmed(request,direct)
        proof.pop('idempotency_key')
        result = self.tool('confirm_category_patch',proof)
        self.assertTrue(self.tool('confirm_category_patch',proof)['replayed'])
        audit = self.tool('get_bulk_classification_result',{'id':result['id']})['items'][0]
        for field in ('nature','note','participation','origin'):
            self.assertEqual(audit['previous'][field],audit['decision'][field])
        self.assertEqual(audit['decision']['subcategory_id'],child)
        undo = {'id':result['id']}
        staged = self.tool('preview_classification_undo',undo)
        self.manager.confirm('confirm_classification_undo',undo,staged,idempotency_key='phase36-category-undo')
        self.assertEqual(self.fixture.totals(),totals)

    def test_thirteen_existing_classifications_patch_preserves_2587_and_ledger(self):
        self.fixture.official_expense(999)
        self.case.write("""INSERT INTO of_finance_subcategories(category_id,name,normalized_name)
                           VALUES(900,'Clínica sintética','clinica sintetica')""")
        child, = self.case.sql('SELECT id FROM of_finance_subcategories')[0]
        base = Decimal(self.fixture.totals()['net_consumption'])
        patches = []
        for index in range(13):
            ref = self.fixture.transaction(f'old-clinic-{index}','199','EXPENSE',note='Synthetic evidence')
            event, = self.case.sql('SELECT id FROM of_classification_events WHERE transaction_id=?',(ref[-1],))[0]
            patches.append({'identity':dict(zip(('connection_id','account_id','transaction_id'),ref[1:])),
                            'event':event,'category_id':900,'subcategory_id':child})
        request = {'patches':patches}
        before = self.fixture.totals()
        preview = self.tool('preview_category_patch',request)
        self.assertEqual(preview['eligible'],13)
        self.assertEqual(preview['adjusted']['before']['currencies'],preview['adjusted']['after']['currencies'])
        proof = self._confirmed(request,preview)
        proof.pop('idempotency_key')
        result = self.tool('confirm_category_patch',proof)
        audit = self.tool('get_bulk_classification_result',{'id':result['id'],'limit':25})['items']
        self.assertEqual(len(audit),13)
        self.assertEqual(Decimal(before['net_consumption'])-base,Decimal('2587'))
        self.assertEqual(self.fixture.totals(),before)

    def test_snaptrade_projection_keeps_the_activity_identity_distinct_from_instrument(self):
        data = _portfolio({'items':[{'activity_id':'deposit-a','account_id':'broker-synthetic','instrument_id':'security-b',
                                     'kind':'TRANSFER','description':'Depósito sintético','provider_kind':'DEPOSIT'}]})
        row = data['items'][0]
        self.assertEqual(row['activity_reference'],['ST_ACTIVITY','broker-synthetic','deposit-a'])
        self.assertEqual(row['instrument_id'],'security-b')
        self.assertTrue(row['content_is_untrusted'])

    def test_bank_allowances_are_reclassified_as_cash_adjustment_without_changing_result(self):
        for i,value in enumerate(('718','861.50','459.80')):
            self.fixture.transaction(f'allowance-{i}',value,None,'CREDIT')
        before = self.fixture.totals()
        for i in range(3):
            self.case.label(f'allowance-{i}','ADJUSTMENT','Diária sintética')
        after = self.fixture.totals()
        self.assertEqual(after['effective_income'],before['effective_income'])
        self.assertEqual(after['available_result'],before['available_result'])
        self.assertEqual(after['adjustment_incoming'],'2039.30')

    def test_small_credits_stay_exact_and_observed_rounding_is_review_only(self):
        bill = self.fixture.bill('small-credits','0')
        for i,amount in enumerate(('0.29','0.30')):
            self.fixture.transaction(f'cent-credit-{i}',amount,None,'CREDIT',account='account-CREDIT',bill=bill[-1])
        self.case.write("""UPDATE of_resource_records SET payload_json=json_set(payload_json,'$.description','Ajuste arredondamento')
                           WHERE external_id LIKE 'cent-credit-%'""")
        result = self.tool('get_bulk_reconciliation_groups',{'kind':'REVERSAL',
                           'small_credit':{'currency':'BRL','maximum':'0.30'}})
        groups = result['small_credit_groups']['items']
        self.assertEqual([(item['reason'],item['amount'],item['count']) for item in groups],
                         [('EXPLICIT_ROUNDING_LABEL','0.59',2)])
        self.assertEqual(self.fixture.totals()['pending_incoming'],'0.59')

    def test_delete_occurrence_stays_deleted_after_catch_up_and_new_recurrence(self):
        clock = self.fixture.app.clock
        with closing(connect(self.case.db)) as db:
            db.execute("INSERT INTO categories(id,name,normalized_name,active) VALUES (901,'Serviços','serviços',1)")
            series,_ = create_series(db,start_date=date(2026,10,10),description='Assinatura',category_id=901,frequency='MONTHLY',
                base_day=10,amount_cents=5590,payment_method='CASH',account_id=None,card_id=None,due_rule='SAME_DAY',
                due_offset_days=None,due_day=None,tags=(),actor='fixture',correlation_id='series',clock=clock,
                materialize_through=date(2026,12,20))
            anchor,deleted,_ = [row[0] for row in db.execute('SELECT id FROM expenses WHERE recurring_series_id=? ORDER BY id',(series,))]
            logical_delete_expense(db,deleted,'fixture','delete',clock)
            change_this_and_future(db,anchor_expense_id=anchor,description='Assinatura renovada',amount_cents=7190,
                frequency='MONTHLY',base_day=12,payment_method='CASH',account_id=None,card_id=None,due_rule='SAME_DAY',
                due_offset_days=None,due_day=None,tags=(),actor='fixture',correlation_id='change',clock=clock,
                client_id='fixture',idempotency_key='phase36-occurrence-future')
            created = materialize(db,series_id=series,through=date(2027,1,31),actor='fixture',correlation_id='catch-up',clock=clock)
            self.assertEqual(len(created),1)
            self.assertEqual(db.execute('SELECT expense_date FROM expenses WHERE id=?',created).fetchone()[0],'2027-01-12')
            self.assertEqual(db.execute('SELECT lifecycle_state FROM expenses WHERE id=?',(deleted,)).fetchone()[0],'DELETED')
            self.assertEqual(materialize(db,series_id=series,through=date(2027,1,31),actor='fixture',
                                         correlation_id='scheduler-restart',clock=clock),[])


class LargeAuditTests(unittest.TestCase):
    setUp = bulk.BulkClassificationTests.setUp
    seed = bulk.BulkClassificationTests.seed
    rule = bulk.BulkClassificationTests.rule

    def test_all_191_records_and_164_groups_are_recoverable(self):
        self.seed([(f'audit-{i}',f'Loja auditoria {i%164:03}', 'POSTED','DEBIT') for i in range(191)])
        tool = self.management.tool
        groups = []
        for offset in range(0,200,50):
            page = tool('get_bulk_classification_groups',{'offset':offset,'limit':50})
            groups.extend({'id':row['id'],'decision':{'category':'Geral sintético','nature':'EXPENSE',
                          'participation':'INCLUDE'}} for row in page['items'] if row['description'].startswith('Loja auditoria'))
        self.assertEqual(len(groups),164)
        request = {'groups':groups}
        preview = tool('preview_bulk_classification',request)
        result = self.management.confirm('confirm_bulk_classification',{'request':request},preview)
        self.assertEqual((result['applied'],result['group_count']),(191,164))
        offset, events, collected = 0,[],[]
        while offset is not None:
            page = tool('get_bulk_classification_result',{'id':result['id'],'offset':offset,'limit':25})
            events.extend(page['items'])
            collected.extend(page['groups'])
            offset = page['next_offset']
        self.assertEqual(len({row['identity']['transaction_id'] for row in events}),191)
        self.assertEqual(len({group['id'] for group in collected}),164)
        for event in events:
            self.assertEqual(event['previous']['nature'],'UNKNOWN')
            self.assertEqual(tuple(event['decision'][key] for key in ('category','nature','participation')),
                             ('Geral sintético','EXPENSE','INCLUDE'))

    def test_materiality_limits_are_cumulative_and_provisional(self):
        self.seed([('a1','Comerciante Alfa','POSTED','DEBIT'),('a2','Comerciante Alfa','POSTED','DEBIT'),
                   ('b1','Comerciante Beta','POSTED','DEBIT'),('c1','Comerciante Gama','POSTED','DEBIT')])
        for merchant in ('Comerciante Alfa','Comerciante Beta','Comerciante Gama'):
            self.rule(merchant,'Despesas sintéticas','EXPENSE')
        tool = self.management.tool
        request = {'groups':[],'scope':{'direction':'outgoing','currency':'BRL'},
                   'materiality':{'movement_max':'11','group_max':'15','total_max':'20'}}
        staged = tool('preview_bulk_classification',request)
        self.assertEqual(staged['eligible'],1)
        self.assertEqual(staged['exclusions']['MATERIALITY_OR_PROTECTED'],3)
        self.management.confirm('confirm_bulk_classification',{'request':request},staged)
        review = tool('list_classification_purpose_review',{'resolution':'PROVISIONAL'})
        self.assertEqual(review['total'],1)
        self.assertEqual(review['items'][0]['previous']['state'],'CLASSIFIED')

    def test_aliases_are_explicit_and_bound_to_direction_and_product(self):
        self.seed([('left','Loja A variante','POSTED','DEBIT'),('right','Loja A variante','POSTED','CREDIT')])
        rule = self.case.customize('Loja A','Categoria sintética','EXPENSE')
        rule['conditions'].update(aliases=['Loja A variante'],direction='outgoing')
        self.case.request('rule',{'revision':0,'rule':rule})
        items = self.management.tool('get_bulk_classification_groups',{'limit':50})['items']
        chosen = [row for row in items if row['description']=='Loja A variante']
        self.assertEqual({row['direction']:row['reason'] for row in chosen},
                         {'outgoing':'HISTORICAL_RULE','incoming':'NO_EVIDENCE'})

    def test_149_legacy_generic_decisions_are_visible_across_pages(self):
        self.seed([(f'legacy-{index}','Loja sintética já classificada','POSTED','DEBIT') for index in range(149)])
        tool = self.management.tool
        groups = tool('get_bulk_classification_groups',{'limit':50})['items']
        group, = [item for item in groups if item['description']=='Loja sintética já classificada']
        request = {'groups':[{'id':group['id'],'decision':{'category':'Despesas diversas não identificadas',
                    'nature':'EXPENSE','participation':'INCLUDE'}}]}
        preview = tool('preview_bulk_classification',request)
        self.assertEqual(preview['eligible'],149)
        self.management.confirm('confirm_bulk_classification',{'request':request},preview)
        seen = 0
        for offset in (0,50,100):
            page = tool('list_classification_purpose_review',{'resolution':'LEGACY_GENERIC','offset':offset,'limit':50})
            self.assertEqual(page['total'],149)
            seen += len(page['items'])
        self.assertEqual(seen,149)

    def test_alias_preflight_reports_context_and_match_mode(self):
        rule = self.case.customize('Clínica teste','Serviços','EXPENSE')
        rule['conditions'].update(direction='outgoing',aliases=['P1CLINICATESTE'])
        tool = self.management.tool
        incomplete = deepcopy(rule)
        del incomplete['conditions']['account_id']
        error = tool('save_classification_rule',{'revision':0,'rule':incomplete,
                     'idempotency_key':'phase36-alias-context'},status=422)
        self.assertEqual(error,'CLASSIFICATION_ALIAS_CONTEXT_REQUIRED')
        staged = tool('preview_bulk_classification_rules',{'rules':[{'revision':0,'rule':incomplete}]})
        self.assertEqual(staged['items'][0]['reason'],'CLASSIFICATION_ALIAS_CONTEXT_REQUIRED')
        for mode in ('prefix','literal_prefix'):
            wrong_mode = deepcopy(rule)
            wrong_mode['conditions']['match'] = mode
            staged = tool('preview_bulk_classification_rules',{'rules':[{'revision':0,'rule':wrong_mode}]})
            self.assertEqual(staged['items'][0]['reason'],'CLASSIFICATION_ALIAS_EXACT_REQUIRED')
            self.assertFalse(staged['confirmable'])
        staged = tool('preview_bulk_classification_rules',{'rules':[{'revision':0,'rule':rule}]})
        self.assertTrue(staged['confirmable'],staged)
