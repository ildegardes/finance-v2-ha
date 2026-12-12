"""Synthetic financial batches through REST, MCP and the adjusted projection."""
from decimal import Decimal
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import test_mcp_management as mcp
from finance_v2 import migrations
from finance_v2.db import connect
from finance_v2.open_finance_bulk_reconciliation import append_link
from finance_v2.open_finance_wealth import _activity_view


class UpgradeTests(unittest.TestCase):
    def test_schema22_failure_retry_and_backup_restore(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory)/'candidate.sqlite3'
            backup = Path(directory)/'schema21.sqlite3'
            installed = migrations.MIGRATIONS[:22]
            with patch.object(migrations,'MIGRATIONS',installed[:21]):
                self.assertEqual(migrations.migrate(target)[-1],21)
            with closing(connect(target)) as db:
                db.execute("""INSERT INTO finance_projection_link_events(rowid,link_id,revision,state,kind,left_ref,
                    right_ref,definition,confirmation_digest,recorded_at,actor)
                    VALUES (33,?,1,'CONFIRMED','OWN_TRANSFER','[]','[]','{}',?,'2026-10-05','UI:local')""",
                    ('1'*32,'2'*64))
                db.commit()
                with closing(connect(backup,allow_create=True)) as destination:
                    db.backup(destination)
            migration = installed[-1]
            incomplete = Path(directory)/migration.path.name
            invalid_sql = migration.path.read_bytes()+b"\nINSERT INTO missing_table VALUES(1);\n"
            incomplete.write_bytes(invalid_sql)
            failing = replace(migration,path=incomplete,expected_sha256=sha256(invalid_sql).hexdigest())
            with patch.object(migrations,'MIGRATIONS',(*installed[:21],failing)):
                with self.assertRaises(migrations.MigrationError):
                    migrations.migrate(target)
            with closing(connect(target)) as db:
                self.assertEqual(db.execute('PRAGMA user_version').fetchone()[0],21)
                self.assertEqual(db.execute('SELECT rowid FROM finance_projection_link_events').fetchone()[0],33)
            with patch.object(migrations,'MIGRATIONS',installed):
                self.assertEqual(migrations.migrate(target),[22])
                self.assertEqual(migrations.migrate(target),[])
            with patch.object(migrations,'MIGRATIONS',installed[:21]):
                with self.assertRaises(migrations.MigrationError):
                    migrations.migrate(target)
                self.assertEqual(migrations.migrate(backup),[])
            for db_path,expected in ((target,22),(backup,21)):
                with closing(connect(db_path)) as db:
                    self.assertEqual(db.execute('PRAGMA user_version').fetchone()[0],expected)
                    self.assertEqual(db.execute('SELECT rowid FROM finance_projection_link_events').fetchone()[0],33)
                    self.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0],'ok')
                    self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(),[])


class BatchTests(unittest.TestCase):
    def setUp(self):
        self.manager = mcp.ManagementTests()
        self.addCleanup(self.manager.doCleanups)
        self.manager.setUp()
        self.fixture = self.manager.fixture
        self.case = self.fixture.case
        self.tool = self.manager.tool

    def transfer(self,i,amount='10'):
        left = self.fixture.transaction(f'out-{i}',amount,'OWN_TRANSFER')
        right = self.fixture.transaction(f'in-{i}',amount,'OWN_TRANSFER','CREDIT',account='bank-2')
        return {'kind':'OWN_TRANSFER','left':left,'right':right,'amount':amount,'currency':'BRL',
                'evidence':'Synthetic bilateral attestation','owner_attested':True}

    def _confirmed(self, request, preview, key='phase35-confirm-batch'):
        return {'request':request,'digest':preview['digest'],'financial_digest':preview['financial_digest'],
                'confirmation_token':preview['confirmation_token'],'confirmed':True,'idempotency_key':key}

    def test_operational_shape_confirm_once_and_reverse(self):
        self.fixture.resource('accounts','','bank-2',{'type':'BANK','currencyCode':'BRL'})
        proposals = [self.transfer(i,'20000' if i<10 else '19969.54') for i in range(11)]
        for i in range(9):
            amount = '5000' if i<8 else '8287.48'
            bill = self.fixture.bill(f'payment-bill-{i}',amount)
            bank = self.fixture.transaction(f'payment-bank-{i}',amount,'CARD_PAYMENT')
            self.fixture.transaction(f'purchase-{i}',amount,'EXPENSE',account='account-CREDIT',bill=bill[-1])
            proposals.append({'kind':'BILL_PAYMENT','left':bank,'right':bill,'amount':amount,'currency':'BRL',
                              'evidence':'Synthetic statement and invoice'})
        body = {'proposals':proposals}
        preview = self.tool('preview_bulk_reconciliation',body)
        self.assertEqual(preview['counts'],{'ELIGIBLE':20})
        self.assertEqual(preview['kinds'],{'BILL_PAYMENT':9,'OWN_TRANSFER':11})
        self.assertEqual(Decimal(preview['amounts']['BRL']),Decimal('268257.02'))
        proof = self._confirmed(body,preview)
        self.assertEqual(self.tool('confirm_bulk_reconciliation',proof,token=mcp.SECOND,status=409),'CONFIRMATION_STALE')
        committed = self.tool('confirm_bulk_reconciliation',proof)
        self.assertEqual(committed['count'],20)
        self.assertTrue(self.tool('confirm_bulk_reconciliation',proof)['replayed'])
        audit = self.tool('get_bulk_reconciliation_result',{'id':committed['id']})
        self.assertEqual(len(audit['items']),20)
        self.assertEqual(self.fixture.totals(),preview['adjusted']['after']['currencies']['BRL'])
        undo = {'ids':[item['id'] for item in audit['items']],'reason':'Synthetic rollback'}
        reverse = self.tool('preview_bulk_reconciliation_undo',undo)
        self.tool('confirm_bulk_reconciliation_undo',self._confirmed(undo,reverse,'phase35-confirm-undo'))
        self.assertEqual(self.fixture.totals(),preview['adjusted']['before']['currencies']['BRL'])

    def test_duplicate_and_explicit_selection_with_atomic_failure(self):
        self.fixture.resource('accounts','','bank-2',{'type':'BANK','currencyCode':'BRL'})
        proposals = [self.transfer(0),self.transfer(1)]
        body = {'proposals':[proposals[0],*proposals]}
        preview = self.tool('preview_bulk_reconciliation',body)
        self.assertFalse(preview['confirmable'])
        self.assertNotIn('confirmation_token',preview)
        body['selection'] = [0,2]
        preview = self.tool('preview_bulk_reconciliation',body)
        proof = self._confirmed(body,preview)
        def fail_second(db, item, id, digest, actor, stamp):
            append_link(db,item,id,digest,actor,stamp)
            if item['left']==proposals[1]['right'] or item['left']==proposals[1]['left']:
                raise RuntimeError('Synthetic failure')
        with patch('finance_v2.open_finance_bulk_reconciliation.append_link',side_effect=fail_second):
            self.tool('confirm_bulk_reconciliation',proof,status=500)
        self.assertEqual(self.case.sql('SELECT count(*) FROM finance_projection_link_events'),[(0,)])
        self.assertEqual(self.tool('get_bulk_reconciliation_result',{'idempotency_key':proof['idempotency_key']})['state'],
                         'NOT_RECORDED')
        self.assertEqual(self.tool('confirm_bulk_reconciliation',proof)['count'],2)

    def test_concurrent_retry_expiration_and_authentic_stale_snapshot(self):
        self.fixture.resource('accounts','','bank-2',{'type':'BANK','currencyCode':'BRL'})
        proposal = self.transfer(0)
        body = {'proposals':[proposal]}
        preview = self.tool('preview_bulk_reconciliation',body)
        proof = self._confirmed(body,preview)
        self.assertEqual(self.tool('confirm_bulk_reconciliation',{**proof,'financial_digest':'0'*64},status=409),
                         'CONFIRMATION_STALE')
        with patch('finance_v2.mcp_management_contract.time.time',return_value=preview['expires_at_epoch']+1):
            self.assertEqual(self.tool('confirm_bulk_reconciliation',proof,status=409),'CONFIRMATION_STALE')
        self.fixture.transaction('snapshot-change','20','EXPENSE')
        self.assertEqual(self.tool('confirm_bulk_reconciliation',proof,status=409),'PROJECTION_STALE')
        preview = self.tool('preview_bulk_reconciliation',body)
        proof = self._confirmed(body,preview)
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _:self.tool('confirm_bulk_reconciliation',proof),range(2)))
        self.assertEqual({row['replayed'] for row in results},{False,True})
        self.assertEqual({row['id'] for row in results},{results[0]['id']})
        self.assertEqual(self.case.sql('SELECT count(*) FROM finance_projection_link_events'),[(1,)])

    def test_rules_create_duplicate_and_undo(self):
        rules = []
        for name in ('Loja Alfa','Loja Beta'):
            rule = self.case.customize(name,'Serviços','EXPENSE')
            rule['conditions']['direction'] = 'outgoing'
            rules.append({'revision':0,'rule':rule})
        request = {'rules':rules}
        duplicate = self.tool('preview_bulk_classification_rules',{'rules':[rules[0],rules[0]]})
        self.assertFalse(duplicate['confirmable'])
        preview = self.tool('preview_bulk_classification_rules',request)
        proof = self._confirmed(request,{**preview,'financial_digest':None},'phase35-create-rules')
        proof.pop('financial_digest')
        result = self.tool('confirm_bulk_classification_rules',proof)
        self.assertEqual(result['count'],2)
        self.assertTrue(self.tool('confirm_bulk_classification_rules',proof)['replayed'])
        undo = {'id':result['id']}
        staged = self.tool('preview_bulk_classification_rules_undo',undo)
        reverse = self._confirmed(undo,{**staged,'financial_digest':None},'phase35-reverse-rules')
        reverse.pop('financial_digest')
        self.tool('confirm_bulk_classification_rules_undo',reverse)
        self.assertEqual(self.case.sql('SELECT count(*) FROM of_classification_events'),[(0,)])

    def test_confirmed_settlement_has_explicit_financial_group(self):
        self.fixture.transaction('b3-settlement','100','INVESTMENT_SETTLEMENT','CREDIT')
        report = self.fixture.read()
        item = next(row for row in report['items'] if row['nature']=='INVESTMENT_SETTLEMENT')
        self.assertEqual(item['group'],'adjustment_incoming')
        self.assertEqual(item['rule'],'INVESTMENT_SETTLEMENT_COMPONENTS_UNPROVEN')
        self.assertEqual(report['currencies']['BRL']['effective_income'],'0')

    def test_taxonomy_rest_mcp_and_reversal_preserve_references(self):
        self.fixture.official_expense(2500)
        body = {'kind':'category','id':900,'name':'Nome sintético','active':False,'display_order':30}
        before = self.tool('preview_finance_taxonomy_update',body)
        self.assertEqual(before['references']['expenses'],1)
        self.assertEqual(self.fixture.call('classification/taxonomy/preview',body,auth='session-no-csrf')[0],403)
        status,preview = self.fixture.call('classification/taxonomy/preview',body)
        self.assertEqual(status,200,preview)
        self.assertEqual(preview['digest'],before['digest'])
        proof = {'request':body,'digest':before['digest'],'confirmation_token':before['confirmation_token'],
                 'confirmed':True,'idempotency_key':'phase35-taxonomy-update'}
        saved = self.tool('confirm_finance_taxonomy_update',proof)
        self.assertTrue(self.tool('confirm_finance_taxonomy_update',proof)['replayed'])
        listed = self.tool('list_finance_taxonomy',{'limit':50})
        self.assertEqual(next(row for row in listed['items'] if row['kind']=='category' and row['id']==900)['display_order'],30)
        undo = {'kind':'category','id':900,'reverse_event':saved['event']}
        preview = self.tool('preview_finance_taxonomy_update',undo)
        self.tool('confirm_finance_taxonomy_update',{'request':undo,'digest':preview['digest'],
                  'confirmation_token':preview['confirmation_token'],'confirmed':True,
                  'idempotency_key':'phase35-taxonomy-undo'})
        self.assertEqual(self.case.sql('SELECT category_id FROM expenses WHERE category_id=900'),[(900,)])
        self.assertEqual(self.case.sql('SELECT name,active FROM categories WHERE id=900'),[('Categoria manual',1)])

    def test_partial_refund_applies_to_original_category_and_respects_capacity(self):
        original = self.fixture.transaction('purchase','100','EXPENSE',category='Alimentação')
        credit = self.fixture.transaction('refund','40','REVERSAL','CREDIT','2026-10-08')
        proposal = {'kind':'REVERSAL','left':credit,'right':original,'amount':'40','currency':'BRL',
                    'evidence':'Synthetic reference to the original purchase'}
        request = {'proposals':[proposal]}
        preview = self.tool('preview_bulk_reconciliation',request)
        self.assertTrue(preview['confirmable'],preview['items'])
        result = self.tool('confirm_bulk_reconciliation',self._confirmed(request,preview))
        line = next(item for item in self.fixture.read()['items'] if item['rule']=='CONFIRMED_REVERSAL')
        self.assertEqual((line['category'],line['amount'],line['group']),('Alimentação','-40','consumption'))
        self.assertFalse(self.tool('preview_bulk_reconciliation',request)['confirmable'])
        self.assertEqual(result['count'],1)

    def test_multiple_card_refunds_fully_offset_the_original_without_extra_cash(self):
        bill = self.fixture.bill('refund-bill','100')
        original = self.fixture.transaction('original-card','100','EXPENSE',account='account-CREDIT',
                                            category='Viagens',bill=bill[-1])
        proposals = []
        for index,amount in enumerate(('12','23','25','40')):
            credit = self.fixture.transaction(f'refund-{index}',amount,'REVERSAL','CREDIT','2026-10-09',
                                              account='account-CREDIT',bill=bill[-1])
            proposals.append({'kind':'REVERSAL','left':credit,'right':original,'amount':amount,'currency':'BRL',
                              'evidence':'Synthetic installment refund identifier'})
        before = self.fixture.totals()
        body = {'proposals':proposals}
        preview = self.tool('preview_bulk_reconciliation',body)
        result = self.tool('confirm_bulk_reconciliation',self._confirmed(body,preview))
        self.assertEqual(self.fixture.totals()['net_consumption'],'0')
        self.assertEqual(self.fixture.totals()['effective_income'],'0')
        self.assertEqual(self.fixture.totals()['breakdown']['consumption_credits'],'100')
        ids = [item['id'] for item in self.tool('get_bulk_reconciliation_result',{'id':result['id']})['items']]
        undo = {'ids':ids,'reason':'Synthetic evidence revision'}
        preview = self.tool('preview_bulk_reconciliation_undo',undo)
        self.tool('confirm_bulk_reconciliation_undo',self._confirmed(undo,preview,'phase35-aggregate-undo'))
        self.assertEqual(self.fixture.totals(),before)

    def test_confirmed_payment_guard_requires_coordinated_statement_basis(self):
        bill = self.fixture.bill('synthetic-recomposition','600')
        debit = self.fixture.transaction('synthetic-card-purchase','600','EXPENSE',
                                         account='account-CREDIT',bill=bill[-1])
        credit = self.fixture.transaction('synthetic-card-refund','40',None,'CREDIT','2026-10-08',
                                          account='account-CREDIT',bill=bill[-1])
        payment = self.fixture.transaction('synthetic-bank-payment','600','CARD_PAYMENT',day='2026-10-20')
        self.fixture.link('BILL_PAYMENT',payment,bill,'600')
        before = self.fixture.totals()
        reversal = {'kind':'REVERSAL','left':credit,'right':debit,'amount':'40','currency':'BRL',
                    'evidence':'Observed purchase and original refund'}
        reviewed = self.tool('preview_bulk_reconciliation',{'proposals':[reversal]})
        self.assertFalse(reviewed['confirmable'])
        self.assertEqual(reviewed['financial_findings'][0]['payment_returning_to_pending'],'40')
        evidence = {'kind':'BILL_BASIS','left':bill,'currency':'BRL','evidence':'Official statement with net issued total',
                    'components':{'previous_balance':'0','refinanced_principal':'0','new_charges':'0','credits':'40'}}
        body = {'proposals':[reversal,evidence]}
        preview = self.tool('preview_bulk_reconciliation',body)
        self.assertTrue(preview['confirmable'],preview)
        result = self.tool('confirm_bulk_reconciliation',self._confirmed(body,preview,'phase49-statement-coordinated'))
        events = self.tool('get_bulk_reconciliation_result',{'id':result['id']})['items']
        undo = {'ids':[events[1]['id']],'reason':'Synthetic basis-only unwind'}
        self.assertFalse(self.tool('preview_bulk_reconciliation_undo',undo)['confirmable'])
        undo['ids'].insert(0,events[0]['id'])
        reverse = self.tool('preview_bulk_reconciliation_undo',undo)
        self.assertTrue(reverse['confirmable'])
        self.tool('confirm_bulk_reconciliation_undo',self._confirmed(undo,reverse,'phase49-statement-unwind'))
        self.assertEqual(self.fixture.totals(),before)

    def test_nested_prospective_prefixes_conflict_without_historical_rows(self):
        rules = []
        for name,category,mode in (('Loja sintética','Serviços','prefix'),
                                   ('Loja sintética sem histórico','Alimentação','literal_prefix')):
            rule = self.case.customize(name,category,'EXPENSE')
            rule['conditions'].update(direction='outgoing',match=mode)
            rules.append({'revision':0,'rule':rule})
        preview = self.tool('preview_bulk_classification_rules',{'rules':rules})
        self.assertFalse(preview['confirmable'])
        self.assertTrue(all(row['reason']=='PROSPECTIVE_RULE_OVERLAP' for row in preview['items']))

    def test_remittances_require_broker_cash_and_keep_original_currencies(self):
        self.case.write("""INSERT INTO st_connections(id,institution,brokerage,provider_state,observed_at)
            VALUES ('broker','Corretora sintética','SYNTHETIC','active','2026-10-01')""")
        self.case.write("""INSERT INTO st_accounts(id,connection_id,label,state,observed_at)
            VALUES ('broker-account','broker','Conta sintética','AVAILABLE','2026-10-01')""")
        for name,kind in (('cash-one','TRANSFER'),('cash-two','TRANSFER'),('security-buy','TRADE')):
            self.case.write("""INSERT INTO st_activities(account_id,activity_id,kind,provider_kind,date,currency,amount,observed_at)
                VALUES ('broker-account',?,?,?,'2026-10-07','USD','300','2026-10-07')""",(name,kind,kind))
        proposals = [
            {'kind':'CROSS_CURRENCY_TRANSFER','left':self.fixture.transaction(name,amount,'OWN_TRANSFER'),
             'right':['ST_ACTIVITY','broker-account',target],'amount':amount,'currency':'BRL',
             'destination_amount':'300','destination_currency':'USD','owner_attested':True,
             'intermediary':'Intermediário sintético','evidence':'Synthetic bilateral proof'}
            for name,amount,target in (('brl-one','1111.23','cash-one'),('brl-two','987.47','cash-two'))
        ]
        proposals[0]['identified_fees'] = {'amount':'15','currency':'BRL'}
        status, individual = self.fixture.call('reconciliation/preview',proposals[0])
        self.assertEqual(status,200)
        self.assertTrue(individual['valid'])
        self.assertEqual(individual['confirmation_channel'],'BULK_RECONCILIATION')
        self.assertEqual([leg['currency'] for leg in individual['currency_legs']],['BRL','USD'])
        missing = {k:v for k,v in proposals[0].items() if k!='intermediary'}
        invalid_terms = self.tool('preview_bulk_reconciliation',{'proposals':[missing]})
        self.assertFalse(invalid_terms['confirmable'])
        self.assertEqual(invalid_terms['items'][0]['reason'],'REMITTANCE_TERMS_REQUIRED')
        invalid = {**proposals[0],'right':['ST_ACTIVITY','broker-account','security-buy']}
        self.assertFalse(self.tool('preview_bulk_reconciliation',{'proposals':[invalid]})['confirmable'])
        request = {'proposals':proposals}
        preview = self.tool('preview_bulk_reconciliation',request)
        self.assertTrue(preview['confirmable'],preview['items'])
        for item,proposal in zip(preview['items'],proposals):
            self.assertAlmostEqual(Decimal(item['effective_source_per_destination']),
                                   Decimal(proposal['amount'])/Decimal('300'),places=22)
        result = self.tool('confirm_bulk_reconciliation',self._confirmed(request,preview))
        facts = [item for item in self.fixture.read()['items'] if item['rule']=='CONFIRMED_EXTERNAL_CONTRIBUTION']
        self.assertEqual(sum(Decimal(item['amount']) for item in facts),Decimal('2098.70'))
        audit = self.tool('audit_reconciliation',{'start':'2026-10-01','end':'2026-10-31','kind':'INVESTMENT'})
        balances = audit['patrimonial_scope']['confirmed_external_legs']
        self.assertEqual(balances['BRL']['outgoing'],'2098.70')
        self.assertEqual(balances['USD']['incoming'],'600')
        audited = self.tool('get_bulk_reconciliation_result',{'id':result['id']})
        self.assertEqual(audited['items'][0]['link']['identified_fees'],{'amount':'15','currency':'BRL'})
        undo = {'ids':[item['id'] for item in audited['items']],'reason':'Synthetic reversal'}
        staged = self.tool('preview_bulk_reconciliation_undo',undo)
        self.assertTrue(staged['confirmable'])
        self.tool('confirm_bulk_reconciliation_undo',self._confirmed(undo,staged,'phase35-remittance-undo'))
        self.assertFalse(any(row['rule']=='CONFIRMED_EXTERNAL_CONTRIBUTION' for row in self.fixture.read()['items']))

    def test_unmatched_transfer_with_application_remains_unlinked(self):
        self.fixture.transaction('pix-in','57621.66','OWN_TRANSFER','CREDIT','2026-07-28')
        application = self.fixture.transaction('automatic-out','57621.66','AUTOMATIC_APPLICATION','DEBIT','2026-07-30')
        groups = self.tool('get_bulk_reconciliation_groups',{'kind':'OWN_TRANSFER',
                           'own_accounts':[{'connection_id':'bank-test','account_id':'account-BANK'}]})
        entry = next(row for row in groups['items'] if row['source'][-1]=='pix-in')
        self.assertEqual(entry['reason'],'OWN_TRANSFER_COUNTERPART_UNOBSERVED')
        self.assertEqual(entry['context_evidence']['source'],application)
        self.assertNotIn('proposal',entry)

    def test_external_balance_preserves_classification_and_requires_explicit_partial_evidence(self):
        proposals = []
        for name,amount,direction,nature in (('travel-balance','4784.35','DEBIT','OWN_TRANSFER'),
                                             ('deposit','6000','DEBIT','INTERNAL'),
                                             ('withdrawal','12401.21','CREDIT','REVERSAL')):
            origin = self.fixture.transaction(name,amount,nature,direction)
            proposals.append({'kind':'EXTERNAL_BALANCE_TRANSFER','left':origin,'amount':amount,'currency':'BRL',
                              'owner_attested':True,'intermediary':'Intermediário sintético',
                              'evidence':'Identificação do saldo externo pelo titular, extrato externo indisponível'})
        before = self.case.sql('SELECT decision_json FROM of_classification_events ORDER BY id')
        body = {'proposals':proposals}
        preview = self.tool('preview_bulk_reconciliation',body)
        self.assertTrue(preview['confirmable'],preview['items'])
        self.assertTrue(all(row['external_coverage']=='PARTIAL_BANK_SIDE_ONLY' for row in preview['items']))
        self.tool('confirm_bulk_reconciliation',self._confirmed(body,preview))
        report = self.fixture.read(diagnostics='1')
        self.assertEqual(report['currencies']['BRL']['effective_income'],'0')
        self.assertEqual(report['currencies']['BRL']['net_consumption'],'0')
        self.assertEqual(report['quality']['by_reason']['EXTERNAL_BALANCE_PARTIAL_COVERAGE'],3)
        self.assertEqual(self.case.sql('SELECT decision_json FROM of_classification_events ORDER BY id'),before)

    def test_one_sided_and_two_sided_payroll_have_one_effective_receipt(self):
        self.fixture.resource('accounts','','bank-2',{'type':'BANK','currencyCode':'BRL'})
        destination = self.fixture.transaction('payroll-destination','5000','SALARY','CREDIT',account='bank-2')
        self.case.write("""UPDATE of_resource_records SET payload_json=json_set(payload_json,'$.description',
            'Portabilidade salarial sintética') WHERE external_id='payroll-destination'""")
        query = {'kind':'SALARY_PORTABILITY','own_accounts':[
            {'connection_id':'bank-test','account_id':account} for account in ('account-BANK','bank-2')]}
        entry = self.tool('get_bulk_reconciliation_groups',query)['items'][0]
        self.assertEqual(entry['reason'],'SALARY_ORIGIN_NOT_OBSERVED')
        self.assertEqual(self.fixture.totals()['effective_income'],'5000')
        original = self.fixture.transaction('payroll-origin','5000','SALARY','CREDIT',day='2026-10-05')
        entry = self.tool('get_bulk_reconciliation_groups',query)['items'][0]
        self.assertEqual((entry['proposal']['left'],entry['proposal']['right']),(original,destination))
        body = {'proposals':[entry['proposal']]}
        preview = self.tool('preview_bulk_reconciliation',body)
        self.assertEqual(preview['adjusted']['before']['currencies']['BRL']['effective_income'],'10000')
        self.assertEqual(preview['adjusted']['after']['currencies']['BRL']['effective_income'],'5000')
        self.tool('confirm_bulk_reconciliation',self._confirmed(body,preview))
        self.assertEqual(self.fixture.totals()['effective_income'],'5000')

    def test_provider_merchant_evidence_is_explainable_and_excludes_pending_rows(self):
        for idx,date in enumerate(('2026-08-06','2026-09-06','2026-10-06','2026-10-07')):
            ref = self.fixture.transaction(f'merchant-{idx}','100','EXPENSE' if idx<2 else None,
                                           day=date,category='Serviços')
            self.case.write("""UPDATE of_resource_records SET payload_json=json_set(payload_json,
                '$.merchant',json_object('name','Estabelecimento sintético','mcc','7399')) WHERE external_id=?""",(ref[-1],))
        self.case.write("""UPDATE of_resource_records SET payload_json=json_set(payload_json,'$.status','PENDING')
            WHERE external_id='merchant-3'""")
        groups = self.tool('get_bulk_classification_groups',{'limit':50})['items']
        group = next(row for row in groups if row['reason']=='PROVIDER_MERCHANT_HISTORY')
        self.assertEqual((group['count'],group['confidence'],group['evidence']['similar_confirmed']),(1,'MEDIUM',2))
        self.assertEqual(group['decision']['category'],'Serviços')

    def test_card_bill_in_another_connection_requires_declared_owner_and_credit(self):
        bank = self.fixture.transaction('bank-payment','150','CARD_PAYMENT',day='2026-10-18')
        bill = self.fixture.bill('cross-bill','120')
        credit = self.fixture.transaction('card-credit','150','CARD_PAYMENT','CREDIT','2026-10-24',
                                          account='account-CREDIT',bill='cross-bill')
        self.fixture.transaction('card-purchase','120','EXPENSE',account='account-CREDIT',bill='cross-bill')
        self.case.write("""UPDATE of_resource_records SET payload_json=json_set(payload_json,
            '$.creditCardMetadata.billPostDate','2026-10-19') WHERE external_id='card-credit'""")
        stamp = '2026-10-25T00:00:00Z'
        run = 'a'*32
        self.case.write("""INSERT INTO of_connections(id,institution,enabled,binding_hash,updated_at)
            VALUES ('other-bank','Santander',1,?,?)""",('b'*64,stamp))
        self.case.write("""INSERT INTO of_sync_runs(id,connection_id,actor,started_at,finished_at,state)
            VALUES (?,'other-bank','UI:local',?,?,'SUCCEEDED')""",(run,stamp,stamp))
        self.case.write("""INSERT INTO of_resource_records
            SELECT 'other-bank',resource,parent_id,external_id,payload_json,payload_hash,state,?,?,observed_at
            FROM of_resource_records WHERE external_id IN ('account-CREDIT','cross-bill','card-credit','card-purchase')""",(run,run))
        self.case.write("""INSERT INTO of_resource_links
            (connection_id,source_resource,source_parent_id,source_external_id,kind,referenced_external_id,
             target_parent_id,target_external_id,state,run_id,observed_at)
            SELECT 'other-bank',source_resource,source_parent_id,source_external_id,kind,referenced_external_id,
             target_parent_id,target_external_id,state,?,observed_at FROM of_resource_links
            WHERE source_external_id IN ('card-credit','card-purchase')""",(run,))
        self.case.write("""INSERT INTO of_classification_events
            (connection_id,account_id,transaction_id,action,decision_json,recorded_at,actor)
            SELECT 'other-bank',account_id,transaction_id,action,decision_json,recorded_at,actor
            FROM of_classification_events WHERE transaction_id IN ('card-credit','card-purchase')""")
        self.case.write("""UPDATE of_resource_records SET state='NOT_SEEN' WHERE connection_id='bank-test'
            AND external_id IN ('account-CREDIT','cross-bill','card-credit','card-purchase')""")
        current = self.manager.app.settings
        self.manager.app.settings = replace(current,pluggy_connections=(*current.pluggy_connections,
             replace(current.pluggy_connections[0],id='other-bank',institution='Santander')))
        query = {'kind':'BILL_PAYMENT'}
        self.assertFalse(any('proposal' in item for item in self.tool('get_bulk_reconciliation_groups',query)['items']))
        query['own_accounts'] = [{'connection_id':'bank-test','account_id':bank[2]}]
        query['own_cards'] = [{'connection_id':'other-bank','account_id':credit[2]}]
        chosen = next(item for item in self.tool('get_bulk_reconciliation_groups',query)['items'] if 'proposal' in item)
        self.assertEqual((chosen['reason'],chosen['unallocated_amount']),('PAYMENT_EXCESS_UNALLOCATED','30'))
        proposal = chosen['proposal']
        self.assertEqual(proposal['right'],[bill[0],'other-bank',*bill[2:]])
        rejected = {k:v for k,v in proposal.items() if k not in ('card_credit','owner_attested')}
        self.assertFalse(self.tool('preview_bulk_reconciliation',{'proposals':[rejected]})['confirmable'])
        body = {'proposals':[proposal]}
        preview = self.tool('preview_bulk_reconciliation',body)
        self.assertEqual(preview['adjusted']['after']['currencies']['BRL']['pending_outgoing'],'30')
        self.tool('confirm_bulk_reconciliation',self._confirmed(body,preview))

    def test_international_cash_components_keep_unidentified_funds_separate(self):
        self.case.write("""INSERT INTO st_connections(id,institution,brokerage,provider_state,observed_at)
            VALUES ('broker','Corretora sintética','SYNTHETIC','active','2026-10-01')""")
        self.case.write("""INSERT INTO st_accounts(id,connection_id,label,state,observed_at)
            VALUES ('broker-account','broker','Conta sintética','AVAILABLE','2026-10-01')""")
        for name,kind,provider,amount in (
            ('dividend','DIVIDEND','DIVIDEND','100'),('retention','TAX','DIVIDEND_WITHHOLDING','-27.11'),
            ('adjustment','REVIEW','WITHHOLDING_REVERSAL','3'),('fee','FEE','FEE','-2'),
            ('unidentified','REVIEW','UNKNOWN','17'),('uncertain-tax','TAX','WITHHOLDING','5')):
            self.case.write("""INSERT INTO st_activities(account_id,activity_id,kind,provider_kind,date,currency,amount,observed_at)
                VALUES ('broker-account',?,?,?,'2026-10-07','USD',?,'2026-10-07')""",(name,kind,provider,amount))
        with closing(self.manager.app.db()) as db:
            income = _activity_view(db,{'view':'income','page':1,'page_size':25},{'broker-account':{}},[],None)
        total = income['international_income'][0]
        self.assertEqual(total['amount_after_identified_withholding'],'75.89')
        self.assertEqual(total['components']['UNIDENTIFIED'],'17')
        self.assertEqual(total['components']['UNVERIFIED_TAX_SIGN'],'5')
        self.assertEqual(total['fees_signed'],'-2')
