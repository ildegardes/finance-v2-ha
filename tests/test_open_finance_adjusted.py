"""Synthetic acceptance, allocations and contracts for the adjusted read model."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
import hmac
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import urlencode
from wsgiref.util import setup_testing_defaults

from finance_v2 import migrations
from finance_v2.api import Application
from finance_v2.db import connect
from finance_v2.domain.clock import FixedClock
from finance_v2.open_finance_adjusted import Filters, query_report, report
from finance_v2.open_finance_adjusted_sources import load_snapshot
from finance_v2.open_finance_query import read_view
import test_open_finance_classification as fixtures

TODAY='2026-12-31'
STAMP='2026-10-05T12:00:00Z'
D=Decimal
PREFIX='/api/v2/open-finance/'


class ProjectionTests(unittest.TestCase):
    def setUp(self):
        self.case=fixtures.ClassificationTest()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()
        self.case.write("UPDATE of_resource_records SET state='NOT_SEEN' WHERE resource IN ('transactions','bills')")
        clock=FixedClock(datetime(2026,12,31,12,tzinfo=timezone.utc),'UTC')
        self.app=Application(self.case.settings,clock)
        self.csrf='synthetic-adjusted-session'
        sign=hmac.new(self.case.settings.ui_token.encode(),self.csrf.encode(),sha256).hexdigest()
        self.cookie='finance_v2_session='+self.csrf+'.'+sign
        self.case.admin.service.clock=clock

    def call(self,path,body=None,query=None,auth='session'):
        env={};setup_testing_defaults(env)
        raw=json.dumps(body).encode() if body is not None else b''
        env.update(REQUEST_METHOD='POST' if body is not None else 'GET',PATH_INFO=PREFIX+path,
                   QUERY_STRING=urlencode(query or {}),CONTENT_LENGTH=str(len(raw)),
                   CONTENT_TYPE='application/json',**{'wsgi.input':io.BytesIO(raw)})
        if auth.startswith('session'):
            env['HTTP_COOKIE']=self.cookie
            if auth=='session':
                env['HTTP_X_CSRF_TOKEN']=self.csrf
        else:
            env['HTTP_AUTHORIZATION']='Bearer '+auth
        codes=[]
        payload=b''.join(self.app(env,lambda value,headers:codes.append(int(value[:3]))))
        return codes[0],json.loads(payload)

    def resource(self,kind,parent,key,data):
        self.case.write("""INSERT INTO of_resource_records(connection_id,resource,parent_id,external_id,payload_json,
                               payload_hash,state,first_run_id,last_run_id,observed_at)
            SELECT 'bank-test',?,?,?,?,?,'PRESENT',id,id,finished_at FROM of_sync_runs
                WHERE connection_id='bank-test' AND state='SUCCEEDED' ORDER BY rowid LIMIT 1""",
            (kind,parent,key,json.dumps(data),sha256(json.dumps(data).encode()).hexdigest()))

    def transaction(self,key,amount,nature=None,direction='DEBIT',day='2026-10-06',currency='BRL',
                    account='account-BANK',category=None,bill=None,**decision):
        data={'id':key,'accountId':account,'description':'Movimento '+key,'amount':amount,
              'date':day,'type':direction,'currencyCode':currency,'status':'POSTED'}
        if bill:
            data['creditCardMetadata']={'billId':bill,'installmentNumber':1,'totalInstallments':12}
        self.resource('transactions',account,key,data)
        if nature:
            self.case.request('manual',{'identity':{'connection_id':'bank-test','account_id':account,'transaction_id':key},
                                       'event':None,'decision':{'category':category or key,'nature':nature,**decision}})
        if bill:
            self.case.write("""INSERT INTO of_resource_links(connection_id,source_resource,source_parent_id,
                source_external_id,kind,referenced_external_id,target_parent_id,target_external_id,state,run_id,observed_at)
                SELECT connection_id,'transactions',parent_id,external_id,'TRANSACTION_BILL',?,parent_id,?,'MATCHED',
                last_run_id,observed_at FROM of_resource_records WHERE resource='transactions' AND external_id=?""",
                (bill,bill,key))
        return ['OF_TRANSACTION','bank-test',account,key]

    def bill(self,key,total,due='2026-10-20'):
        self.resource('bills','account-CREDIT',key,{'id':key,'totalAmount':total,'totalAmountCurrencyCode':'BRL','dueDate':due})
        return ['OF_BILL','bank-test','account-CREDIT',key]

    def link(self,kind,left,right=None,amount=None,**fields):
        proposal={'kind':kind,'left':left,'currency':'BRL','evidence':'Comprovante sintético identificado',**fields}
        if right is not None:
            proposal.update(right=right,amount=amount)
        status,preview=self.call('reconciliation/preview',proposal)
        self.assertEqual(status,200,preview)
        self.assertTrue(preview['valid'],preview)
        status,link=self.call('reconciliation/confirm',{'proposal':preview['proposal'],'digest':preview['digest'],'confirmed':True})
        self.assertEqual(status,200,link)
        return link

    def read(self,start='2026-10-01',end='2026-10-31',**fields):
        with closing(connect(self.case.db)) as db:
            query={k:[v] for k,v in {'start':start,'end':end,**fields}.items()}
            return query_report(db,self.case.settings,query,TODAY)

    def totals(self,**fields):
        return self.read(**fields)['currencies']['BRL']

    def official_expense(self,amount,paid=True):
        self.case.write("INSERT OR IGNORE INTO categories(id,name,normalized_name,active) VALUES(900,'Categoria manual','categoria manual',1)")
        self.case.write("INSERT OR IGNORE INTO accounts(id,name,active) VALUES(900,'Conta manual',1)")
        self.case.write("""INSERT INTO expenses(description,amount_cents,expense_date,due_date,planned_payment_method,
                        category_id,account_id,lifecycle_state,created_at,updated_at)
                        VALUES ('Despesa manual',?,'2026-10-04','2026-10-05','PIX',900,900,'ACTIVE',?,?)""",(amount,STAMP,STAMP))
        eid=self.case.sql('SELECT max(id) FROM expenses')[0][0]
        if paid:
            self.case.write("""INSERT INTO expense_payments(expense_id,amount_cents,paid_on,payment_method,account_id,source,correlation_id)
                            VALUES (?,?,'2026-10-05','PIX',900,'MANUAL','fixture')""",(eid,amount))
            return ['EXPENSE_PAYMENT',str(self.case.sql('SELECT max(id) FROM expense_payments')[0][0])]
        return None

    def test_a_monthly_projection_and_single_account_transfer(self):
        self.resource('accounts','','second-bank',{'name':'Outra conta sintética','type':'BANK','currencyCode':'BRL'})
        self.transaction('salary','25000','SALARY','CREDIT')
        self.transaction('dividends','1000','INVESTMENT_INCOME','CREDIT',asset='ABCD3')
        self.transaction('redeem','80000','AUTOMATIC_REDEMPTION','CREDIT')
        incoming=self.transaction('own-in','5000',None,'CREDIT',account='second-bank')
        self.transaction('apply','80000','AUTOMATIC_APPLICATION')
        outgoing=self.transaction('own-out','5000')
        self.transaction('purchase-bank','8000','EXPENSE')
        bill=self.bill('bill-a','6000')
        bank=self.transaction('payment','6000','CARD_PAYMENT')
        card=self.transaction('purchase-card','6000','EXPENSE',account='account-CREDIT',bill='bill-a')
        self.transaction('treasury','5000','APPLICATION')
        self.transaction('stocks','3000','APPLICATION')
        self.link('OWN_TRANSFER',incoming,outgoing,'5000')
        self.link('BILL_PAYMENT',bank,bill,'6000')
        report=self.read()
        t=report['currencies']['BRL']
        self.assertEqual(t['bank_gross'],{'incoming':'111000','outgoing':'107000'})
        self.assertEqual(t['bank_ignored'],{'incoming':'85000','outgoing':'85000'})
        self.assertEqual(t['bank_suppressed']['outgoing'],'6000')
        expected={'effective_income':26000,'net_consumption':14000,'gross_contributions':8000,
                  'adjusted_incoming':26000,'adjusted_outgoing':22000,'available_result':4000,'saving_capacity':12000}
        for name,value in expected.items():
            self.assertEqual(D(t[name]),value,name)
        for name,value in [('investment_rate','0.3077'),('consumption_rate','0.5385'),('saving_rate','0.4615')]:
            self.assertEqual(D(t[name]['value']).quantize(D('0.0001')),D(value))
        purchase=next(row for row in report['items'] if row['sources'][0]==card)
        self.assertEqual(purchase['appropriation_date'],'2026-10-20')
        self.assertIn(bill,purchase['sources'])
        self.assertEqual(self.totals(connection_id='bank-test',account_id='second-bank')['bank_ignored']['incoming'],'5000')

    def test_b_annual_asymmetry_original_rows_and_payoff(self):
        self.transaction('salary-b','240000','SALARY','CREDIT',day='2026-01-02')
        self.transaction('regular-b','180000','EXPENSE',day='2026-01-03')
        self.transaction('redeem-b','1620000','AUTOMATIC_REDEMPTION','CREDIT',day='2026-10-14')
        self.transaction('apply-b','1620000','AUTOMATIC_APPLICATION',day='2026-11-10')
        before=self.case.sql("SELECT payload_json,payload_hash FROM of_resource_records ORDER BY resource,parent_id,external_id")
        result=self.totals(start='2026-01-01',end='2026-12-31')
        self.assertEqual(result['bank_gross'],{'incoming':'1860000','outgoing':'1800000'})
        self.assertEqual(result['available_result'],'60000')
        self.assertEqual(self.totals()['bank_ignored'],{'incoming':'1620000','outgoing':'0'})
        self.assertEqual(self.totals(start='2026-11-01',end='2026-11-30')['bank_ignored'],{'incoming':'0','outgoing':'1620000'})
        self.assertEqual(self.totals()['available_result'],'0')
        self.assertEqual(self.case.sql("SELECT payload_json,payload_hash FROM of_resource_records ORDER BY resource,parent_id,external_id"),before)

    def test_c_residual_migrates_to_detail_payments_are_separate(self):
        bill=self.bill('bill-c','5000')
        self.link('BILL_BASIS',bill,components={'previous_balance':'0','refinanced_principal':'0','new_charges':'0','credits':'0'})
        early=self.transaction('early-c','1000','CARD_PAYMENT',day='2026-09-29')
        part=self.transaction('part-c','1000','CARD_PAYMENT')
        late=self.transaction('late-c','3000','CARD_PAYMENT',day='2026-11-18')
        for movement,amount in ((early,'1000'),(part,'1000'),(late,'3000')):
            self.link('BILL_PAYMENT',movement,bill,amount)
        expected=[('0','5000'),('3500','1500'),('1000','500'),('500','0')]
        for number,(new,residual) in enumerate(expected):
            if new!='0':
                self.transaction('line-'+str(number),new,'EXPENSE',account='account-CREDIT',bill='bill-c')
            report=self.read()
            self.assertEqual(report['currencies']['BRL']['net_consumption'],'5000')
            self.assertEqual(sum((D(row['amount']) for row in report['items'] if row['rule']=='BILL_RESIDUAL'),D(0)),D(residual))
        self.assertEqual(self.totals(start='2026-09-01',end='2026-09-30')['bank_suppressed']['outgoing'],'1000')
        self.assertEqual(self.totals(start='2026-11-01',end='2026-11-30')['bank_suppressed']['outgoing'],'3000')

    def test_c_components_credit_refinance_and_conservative_fallback(self):
        bill=self.bill('components','5100')
        self.transaction('detail-charge','30','CHARGE',account='account-CREDIT',bill='components')
        self.transaction('credit','100','REVERSAL','CREDIT',account='account-CREDIT',bill='components')
        self.transaction('detail-component','3000','EXPENSE',account='account-CREDIT',bill='components')
        self.link('BILL_BASIS',bill,components={'previous_balance':'1000','refinanced_principal':'600',
                                               'new_charges':'100','credits':'100'})
        self.transaction('unknown-payment','200','CARD_PAYMENT')
        t=self.totals()
        self.assertEqual(t['net_consumption'],'3500')
        self.assertEqual(t['pending_outgoing'],'0')
        self.assertIn('PAYMENT_RESIDUAL_LINK_UNPROVEN',self.read()['quality']['by_reason'])
        components={row['rule']:row['amount'] for row in self.read()['items']}
        self.assertEqual(components['BILL_ATTESTED_CHARGES'],'70')
        self.assertEqual(components['CARD_REVERSAL_AT_DUE'],'-100')
        self.assertEqual(components['BILL_RESIDUAL'],'500')
        self.transaction('detail-over','1000','EXPENSE',account='account-CREDIT',bill='components')
        self.assertIn('BILL_NEGATIVE_RESIDUAL',self.read()['quality']['by_reason'])

    def test_d_manual_in_full_then_reversal(self):
        official=self.official_expense(200000)
        self.official_expense(110000,paid=False)
        imported=self.transaction('manual-match','2000','EXPENSE',category='Categoria importada')
        self.assertEqual(D(self.totals()['net_consumption']),4000)
        status,candidates=self.call('reconciliation/candidates',{'source':imported})
        self.assertEqual(status,200)
        self.assertFalse(candidates['confirmed'])
        self.assertEqual(candidates['count'],1)
        link=self.link('MANUAL_IMPORT',imported,official,'2000')
        out=self.read()
        self.assertEqual(D(out['currencies']['BRL']['net_consumption']),2000)
        item=next(r for r in out['items'] if r['rule']=='MANUAL_CONCILIATION')
        self.assertEqual(item['category'],'Categoria manual')
        self.assertEqual(item['appropriation_date'],'2026-10-06')
        self.assertIn(official,item['sources'])
        status,undo=self.call('reconciliation/reverse',{'id':link['id'],'revision':1,'reason':'Revisão de teste','confirmed':True})
        self.assertEqual((status,undo['revision']),(200,2))
        self.assertEqual(D(self.totals()['net_consumption']),4000)
        self.assertEqual(self.case.sql('SELECT amount_cents,reversed_at FROM expense_payments'),[(200000,None)])

    def test_d_partial_competing_preview_stale_and_manual_protected(self):
        official=self.official_expense(200000)
        a=self.transaction('group-a','1600','EXPENSE')
        b=self.transaction('group-b','1200','EXPENSE')
        def proposal(ref,value):
            return {'kind':'MANUAL_IMPORT','left':ref,'right':official,'currency':'BRL','amount':value,'evidence':'Documento de teste'}
        one=proposal(a,'1600');two=proposal(b,'1200')
        _,first=self.call('reconciliation/preview',one)
        _,second=self.call('reconciliation/preview',two)
        operations=[{'proposal':item['proposal'],'digest':item['digest'],'confirmed':True} for item in (first,second)]
        with ThreadPoolExecutor(max_workers=2) as executor:
            outcomes=list(executor.map(lambda body:self.call('reconciliation/confirm',body),operations))
        self.assertEqual(sorted(status for status,_ in outcomes),[200,409])
        winner=operations[0] if outcomes[0][0]==200 else operations[1]
        self.assertTrue(self.call('reconciliation/confirm',winner)[1]['replayed'])
        remainder='400' if outcomes[0][0]==200 else '800'
        self.link('MANUAL_IMPORT',b if outcomes[0][0]==200 else a,official,remainder)
        self.assertEqual(D(self.totals()['net_consumption']),2800)
        # Superseded official evidence releases both analytical allocations for review.
        self.case.write("""UPDATE expense_payments SET reversed_at=?,reversed_on='2026-10-09',
                        reversed_by_actor='fixture',reversal_reason='Estorno sintético'""",(STAMP,))
        report=self.read()
        self.assertEqual(report['quality']['stale_link_count'],2)
        self.assertEqual(D(report['currencies']['BRL']['net_consumption']),2800)

    def test_quality_currency_and_nonpositive_denominators(self):
        self.transaction('quality',None,direction='CREDIT')
        self.transaction('unknown','31',None,'CREDIT',currency='USD')
        self.transaction('spend','80','EXPENSE')
        self.transaction('refund','100','ADJUSTMENT','CREDIT')
        result=self.read()
        self.assertEqual(result['quality']['by_reason']['AMOUNT_UNKNOWN'],1)
        self.assertEqual(result['currencies']['USD']['pending_incoming'],'31')
        self.assertEqual(result['currencies']['BRL']['investment_rate']['state'],'NOT_APPLICABLE')
        self.assertEqual(result['currencies']['BRL']['effective_income'],'0')
        self.assertEqual(result['currencies']['BRL']['net_consumption'],'80')
        self.assertEqual(result['currencies']['BRL']['available_result'],'20')

    def test_financial_preview_matches_applied_projection_and_is_stale_on_new_evidence(self):
        self.transaction('unclassified','900',None,'CREDIT')
        self.official_expense(200000)
        saved=self.case.request('rule',{'revision':0,'rule':self.case.customize('Movimento unclassified')})
        request={**saved,'scope':fixtures.SCOPE}
        status,preview=self.call('classification/financial-preview',request)
        self.assertEqual(status,200,preview)
        self.assertEqual(preview['direct']['impact']['basis'],'DIRECT_CLASSIFICATION')
        self.assertEqual(preview['adjusted']['before']['currencies']['BRL']['effective_income'],'0')
        self.assertEqual(preview['adjusted']['after']['currencies']['BRL']['effective_income'],'900')
        self.assertEqual(self.case.sql('SELECT count(*) FROM of_classification_events'),[(0,)])
        self.official_expense(100000)
        apply={**request,'confirmed':True,'digest':preview['direct']['digest'],'financial_digest':preview['financial_digest']}
        self.assertEqual(self.call('classification/apply',apply)[0],409)
        _,fresh=self.call('classification/financial-preview',request)
        apply.update(digest=fresh['direct']['digest'],financial_digest=fresh['financial_digest'])
        self.assertEqual(self.call('classification/apply',apply)[0],200)
        self.assertEqual(self.totals(),fresh['adjusted']['after']['currencies']['BRL'])

    def test_twelve_purchases_are_booked_only_at_associated_due_date(self):
        for month in range(1,13):
            bill=f'cycle-{month}'
            self.bill(bill,'100',due=f'2026-{month:02d}-15')
            self.transaction(f'inst-{month}','100','EXPENSE',day='2025-12-28',
                             account='account-CREDIT',bill=bill,category='Compra parcelada')
        self.assertEqual(self.read(start='2025-12-01',end='2025-12-31')['total'],0)
        annual=self.read(start='2026-01-01',end='2026-12-31',card_id='account-CREDIT',connection_id='bank-test')
        self.assertEqual(annual['currencies']['BRL']['net_consumption'],'1200')
        self.assertEqual([bucket['totals']['net_consumption'] for bucket in annual['months']],['100']*12)
        self.assertEqual(next(row for row in annual['items'])['source_date'],'2025-12-28')

    def test_confirmed_bill_overpayment_keeps_unrepresented_remainder(self):
        bill=self.bill('limit','300')
        self.transaction('item-300','300','EXPENSE',account='account-CREDIT',bill='limit')
        payment=self.transaction('paid-400','400','CARD_PAYMENT')
        self.link('BILL_PAYMENT',payment,bill,'300')
        t=self.totals()
        self.assertEqual(t['net_consumption'],'300')
        self.assertEqual(t['pending_outgoing'],'100')
        self.assertEqual(t['bank_suppressed']['outgoing'],'300')

    def test_excluded_card_detail_does_not_create_residual_or_payment(self):
        bill=self.bill('excluded-card','500')
        self.link('BILL_BASIS',bill,components={'previous_balance':'0','refinanced_principal':'0',
                                              'new_charges':'0','credits':'0'})
        payment=self.transaction('excluded-pay','500','CARD_PAYMENT')
        self.link('BILL_PAYMENT',payment,bill,'500')
        self.transaction('excluded-detail','400','EXPENSE',account='account-CREDIT',bill='excluded-card',
                         participation='EXCLUDE',exclusion_reason='Exclusão autorizada')
        report=self.read()
        t=report['currencies']['BRL']
        self.assertEqual(t['net_consumption'],'100')
        self.assertEqual(t['totals_by_disposition']['excluded']['outgoing'],'400')
        self.assertEqual(t['bank_suppressed']['outgoing'],'500')
        self.assertEqual([row['amount'] for row in report['items'] if row['rule']=='BILL_RESIDUAL'],['100'])

    def test_reconciliation_can_be_confirmed_again_after_explicit_reversal(self):
        official=self.official_expense(200000)
        imported=self.transaction('repeat','2000','EXPENSE')
        first=self.link('MANUAL_IMPORT',imported,official,'2000')
        self.assertEqual(self.call('reconciliation/reverse',{'id':first['id'],'revision':1,
            'confirmed':True,'reason':'Revisão sintética'})[0],200)
        second=self.link('MANUAL_IMPORT',imported,official,'2000')
        self.assertNotEqual(first['id'],second['id'])
        self.assertEqual(D(self.totals()['net_consumption']),2000)

    def test_financial_preview_of_card_exclusion_keeps_residual_and_payment_suppression(self):
        bill=self.bill('preview-bill','500')
        self.link('BILL_BASIS',bill,components={'previous_balance':'0','refinanced_principal':'0',
                                              'new_charges':'0','credits':'0'})
        payment=self.transaction('preview-pay','500','CARD_PAYMENT')
        self.link('BILL_PAYMENT',payment,bill,'500')
        self.transaction('fixture-card','400',account='account-CREDIT',bill='preview-bill')
        rule=self.case.customize('Movimento fixture-card',category='Categoria cartão',nature='EXPENSE')
        rule['conditions'].update(account_id='account-CREDIT',direction='outgoing',product='CREDIT')
        rule['result'].update(participation='EXCLUDE',exclusion_reason='Exclusão sintética')
        saved=self.case.request('rule',{'revision':0,'rule':rule})
        status,data=self.call('classification/financial-preview',{**saved,'scope':fixtures.SCOPE})
        self.assertEqual(status,200,data)
        self.assertEqual(data['adjusted']['before']['currencies']['BRL']['pending_outgoing'],'400')
        self.assertEqual(data['adjusted']['after']['currencies']['BRL']['adjusted_outgoing'],'100')
        self.assertEqual(data['adjusted']['after']['currencies']['BRL']['bank_suppressed']['outgoing'],'500')

    def test_single_transfer_side_and_inclusion_respects_eligibility(self):
        self.transaction('own-unpaired','500','OWN_TRANSFER','CREDIT',participation='INCLUDE')
        self.transaction('not-posted','300','INCOME','CREDIT',participation='INCLUDE')
        self.case.write("""UPDATE of_resource_records SET payload_json=json_set(payload_json,'$.status','PENDING')
                            WHERE external_id='not-posted'""")
        result=self.read()
        self.assertEqual(result['currencies']['BRL']['adjusted_incoming'],'0')
        self.assertEqual(result['currencies']['BRL']['bank_ignored']['incoming'],'500')
        self.assertEqual(result['quality']['by_reason']['OWN_TRANSFER_COUNTERPART_UNOBSERVED'],1)
        self.assertEqual(result['quality']['by_reason']['NOT_POSTED'],1)

    def test_excluded_import_cannot_be_counted_again_through_manual_ledger(self):
        official=self.official_expense(200000)
        imported=self.transaction('ignored-manual','2000','EXPENSE',participation='EXCLUDE',exclusion_reason='Correção de teste')
        self.link('MANUAL_IMPORT',imported,official,'2000')
        result=self.totals()
        self.assertEqual(D(result['adjusted_outgoing']),0)
        self.assertEqual(result['bank_ignored']['outgoing'],'2000')
        self.assertEqual(D(result['totals_by_disposition']['suppressed']['outgoing']),2000)

    def test_revenue_reversal_below_zero_and_capital_withdrawals(self):
        self.case.write("INSERT OR IGNORE INTO categories(id,name,normalized_name,active) VALUES(900,'Categoria manual','categoria manual',1)")
        self.case.write("INSERT OR IGNORE INTO accounts(id,name,active) VALUES(900,'Conta manual',1)")
        self.case.write("""INSERT INTO revenues(id,description,amount_cents,competence_date,expected_on,category_id,account_id,
            lifecycle_state,created_at,updated_at) VALUES(900,'Receita manual',10000,'2026-09-18','2026-09-18',900,900,'ACTIVE',?,?)""",
            (STAMP,STAMP))
        self.case.write("""INSERT INTO revenue_receipts(revenue_id,amount_cents,received_on,account_id,created_at,reversed_at,
                        reversed_on,reversed_by_actor,reversal_reason,correlation_id)
                        VALUES(900,10000,'2026-09-18',900,?,?,'2026-10-05','fixture','Reversão','fixture')""",(STAMP,STAMP))
        self.transaction('withdrawal','130','REDEMPTION','CREDIT',asset='ABCD3')
        self.transaction('capital-return','20','CAPITAL_RETURN','CREDIT')
        self.transaction('new-contribution','350','APPLICATION')
        result=self.totals()
        self.assertEqual(D(result['effective_income']),-100)
        self.assertEqual(D(result['net_contributions']),200)
        self.assertEqual(D(result['available_result']),-300)
        self.assertEqual(result['investment_rate']['state'],'NOT_APPLICABLE')
        self.assertEqual(self.totals(ticker='ABCD3')['withdrawals'],'130')

    def test_refinanced_principal_and_cancellation_do_not_reenter_consumption(self):
        bill=self.bill('refinance','260')
        self.transaction('net-purchase','40','EXPENSE',account='account-CREDIT',bill='refinance')
        self.transaction('new-iof','20','TAX',account='account-CREDIT',bill='refinance')
        self.transaction('old-principal','200','DEBT_PRINCIPAL',account='account-CREDIT',bill='refinance')
        self.transaction('cancelled','70','EXPENSE',account='account-CREDIT',bill='refinance')
        self.case.write("""UPDATE of_resource_records SET payload_json=json_set(payload_json,'$.status','CANCELLED')
                            WHERE external_id='cancelled'""")
        self.link('BILL_BASIS',bill,components={'previous_balance':'0','refinanced_principal':'200',
                                               'new_charges':'20','credits':'0'})
        result=self.read()
        self.assertEqual(D(result['currencies']['BRL']['net_consumption']),60)
        self.assertEqual(result['currencies']['BRL']['totals_by_disposition']['suppressed']['outgoing'],'200')
        self.assertEqual(result['quality']['by_reason']['STATE_UNKNOWN'],1)

    def test_observations_and_decisions_are_read_from_a_single_snapshot(self):
        self.transaction('pinned','25','EXPENSE')
        with closing(connect(self.case.db)) as db,read_view(db) as deadline:
            pinned=load_snapshot(db,self.case.settings,TODAY,deadline)
            self.transaction('arrived','10','EXPENSE')
            filters=Filters.from_query({'start':['2026-10-01'],'end':['2026-10-31']})
            self.assertEqual(report(pinned,filters)['currencies']['BRL']['net_consumption'],'25')
        self.assertEqual(self.totals()['net_consumption'],'35')

    def test_new_routes_and_legacy_contract_preserved(self):
        filters={'start':'2026-10-01','end':'2026-10-31'}
        self.assertEqual(self.call('adjusted',query=filters)[1]['contract'],'FINANCE-ADJUSTED/1')
        self.assertEqual(self.call('analytics',query=filters)[1]['contract'],'OF-ANALYTICS/1')
        self.assertEqual(self.call('adjusted',query=filters,auth='synthetic-external-only')[0],403)
        self.assertEqual(self.call('reconciliation/preview',{},auth='session-missing-csrf')[0],403)
        self.assertEqual(self.call('reconciliation/links',auth=self.case.settings.ui_token)[0],403)
        self.assertEqual(self.call('adjusted',query={**filters,'card_id':'unscoped'})[0],422)


class MigrationTests(unittest.TestCase):
    def test_schema17_upgrade_and_backup_pair(self):
        with tempfile.TemporaryDirectory() as folder:
            source=Path(folder)/'source.sqlite'
            backup=Path(folder)/'backup.sqlite'
            old=migrations.MIGRATIONS[:17]
            with patch.object(migrations,'MIGRATIONS',old):
                self.assertEqual(migrations.migrate(source)[-1],17)
            with closing(connect(source)) as db, closing(sqlite3.connect(backup)) as paired:
                db.execute("INSERT INTO categories(name,normalized_name,active) VALUES('Histórica','historica',1)")
                db.backup(paired)
            self.assertEqual(migrations.migrate(source),[18,19,20,21,22,23,24])
            self.assertEqual(migrations.migrate(source),[])
            with closing(connect(source)) as db:
                self.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0],'ok')
                self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(),[])
                self.assertEqual(db.execute('SELECT name FROM categories').fetchone()[0],'Histórica')
                self.assertEqual(db.execute('SELECT count(*) FROM finance_projection_link_events').fetchone()[0],0)
            with patch.object(migrations,'MIGRATIONS',old):
                migrations.require_current_schema(backup)
                with self.assertRaises(migrations.MigrationError):
                    migrations.require_current_schema(source)
