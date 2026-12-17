"""Financial 4.9 contract and ownership regressions on synthetic SQLite."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from finance_v2 import migrations
from finance_v2.db import connect
from finance_v2.open_finance_adjusted import Filters
from finance_v2.open_finance_adjusted_sources import Snapshot, Source
from finance_v2.open_finance_reconciliation_audit import imported_overlap, salary_triangles

import test_mcp_management as management


class SchemaUpgradeTests(unittest.TestCase):
    def test_instrument_migration_leaves_fifty_five_ledger_links_and_backup_intact(self):
        with tempfile.TemporaryDirectory() as directory:
            live = Path(directory)/'fixture.sqlite3'
            backup = Path(directory)/'baseline.sqlite3'
            with patch.object(migrations,'MIGRATIONS',migrations.MIGRATIONS[:22]):
                migrations.migrate(live)
            with closing(connect(live)) as db:
                db.executemany("""INSERT INTO finance_projection_link_events
                    (link_id,revision,state,kind,left_ref,right_ref,definition,confirmation_digest,recorded_at,actor)
                    VALUES (?,1,'CONFIRMED','MANUAL_IMPORT','[]','[]','{}',?,'2026-10-01','synthetic')""",
                    ((f'{i:032x}',f'{i:064x}') for i in range(55)))
                db.commit()
                original = [tuple(row) for row in db.execute('SELECT rowid,* FROM finance_projection_link_events ORDER BY rowid')]
                with closing(connect(backup,allow_create=True)) as copy:
                    db.backup(copy)
            self.assertEqual(migrations.migrate(live),[23,24])
            self.assertEqual(migrations.migrate(live),[])
            for path,version in ((live,24),(backup,22)):
                with closing(connect(path)) as db:
                    self.assertEqual(db.execute('PRAGMA user_version').fetchone()[0],version)
                    self.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0],'ok')
                    self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(),[])
                    self.assertEqual([tuple(row) for row in db.execute(
                        'SELECT rowid,* FROM finance_projection_link_events ORDER BY rowid')],original)


class ImportEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.scope = Filters.from_query({'start':['2026-10-01'],'end':['2026-10-31']})

    def source(self, key, account, day, *, direction='incoming', nature='SALARY',
               status='POSTED', description='Synthetic remuneration', evidence=None):
        return Source(('OF_TRANSACTION','bank',account,key),Decimal('731.25'),'BRL',direction,
                      day,day,status,nature,connection='bank',account=account,description=description,
                      classification={'product':'BANK','state':'CLASSIFIED'},provider_event_identity=evidence)

    def snapshot(self, sources):
        return Snapshot({source.ref:source for source in sources},{},[],{},[],{},'2026-10-31',{},0)

    def test_portability_three_legs_require_ownership_without_suppressing_repeated_payroll(self):
        first = self.source('salary','from','2026-10-05')
        debit = self.source('debit','from','2026-10-06',direction='outgoing',nature='INTERNAL',
                            description='Portabilidade sintetica')
        last = self.source('credit','to','2026-10-06',description='Crédito de portabilidade')
        another_salary = self.source('other','other','2026-10-05')
        candidate, = salary_triangles(self.snapshot([first,debit,last,another_salary]),self.scope,2,[])
        self.assertEqual(candidate['reason'],'PORTABILITY_OWNER_CONFIRMATION_REQUIRED')
        self.assertEqual(candidate['intact_paths'],1)
        self.assertEqual({tuple(row['reference']) for row in candidate['alternatives']},{first.ref,debit.ref})
        self.assertIsNone(candidate['impact'])
        self.assertNotIn('proposal',candidate)
        partial, = salary_triangles(self.snapshot([debit,last,another_salary]),self.scope,2,[])
        self.assertEqual(partial['reason'],'PORTABILITY_SALARY_ORIGIN_UNOBSERVED')

    def test_pending_provider_alias_is_reviewed_without_suppressing_the_equal_legitimate_item(self):
        first = self.source('first','account','2026-10-02',status='PENDING',evidence='synthetic-fingerprint')
        posted = self.source('posted','account','2026-10-03',evidence='synthetic-fingerprint')
        other = self.source('other','account','2026-10-03')
        received = {posted.ref:posted.amount,other.ref:other.amount}
        item, = imported_overlap(self.snapshot([first,posted,other]),self.scope,received,set())
        self.assertEqual(item['reason'],'REIMPORTED_PROVIDER_EVENT')
        self.assertEqual(item['source']['status'],'POSTED')
        self.assertEqual(item['alternatives'][0]['status'],'PENDING')
        self.assertFalse(any(row['reference']==list(other.ref) for row in item['alternatives']))
        self.assertIsNone(item['impact'])


class InstrumentEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.manager = management.ManagementTests()
        self.addCleanup(self.manager.doCleanups)
        self.manager.setUp()
        self.fixture = self.manager.fixture
        self.db = self.fixture.case
        self.db.write("INSERT INTO accounts(id,name,active) VALUES(421,'Synthetic account',1)")
        self.db.write("INSERT INTO accounts(id,name,active) VALUES(422,'Other synthetic account',1)")
        self.proposal = {'action':'ATTEST','instrument':'BANK','local_id':421,'connection_id':'bank-test',
                         'provider_ref':'account-BANK','valid_from':'2026-10-01','valid_to':'2026-12-31',
                         'owner_attested':True,'evidence':'Owner checked original synthetic statement'}

    def tool(self, name, payload=None, **options):
        return self.manager.tool(name+'_instrument_evidence', payload, **options)

    def confirm_body(self, proposal, proof, key):
        return {'request':proposal,'digest':proof['digest'],'confirmation_token':proof['confirmation_token'],
                'idempotency_key':key,'confirmed':True}

    def test_authority_replay_conflict_revocation_and_rest_parity(self):
        self.fixture.transaction('unrelated-transaction','29.19','EXPENSE')
        before = self.fixture.totals()
        empty = self.tool('list',token=management.READONLY)
        self.assertFalse(empty['items'])
        self.assertEqual(self.tool('preview',self.proposal,token=management.READONLY,status=403),'FORBIDDEN')
        staged = self.tool('preview',self.proposal)
        status,http = self.fixture.call('reconciliation/instruments/preview',self.proposal)
        self.assertEqual(status,200)
        self.assertEqual(http['digest'],staged['digest'])
        self.assertEqual(http['proposal'],staged['proposal'])
        body = self.confirm_body(self.proposal,staged,'instrument-synthetic-one')
        self.assertEqual(self.tool('confirm',body,token=management.SECOND,status=409),'CONFIRMATION_STALE')
        with ThreadPoolExecutor(2) as pool:
            attempts = list(pool.map(lambda _: self.tool('confirm',body),range(2)))
        self.assertEqual(sorted(result['replayed'] for result in attempts),[False,True])
        applied = attempts[0]
        self.assertEqual(self.tool('preview',{**self.proposal,'local_id':422},status=409),'ASSOCIATION_OVERLAPPING_EVIDENCE')
        self.assertEqual(self.tool('preview',{**self.proposal,'instrument':'CREDIT'},status=409),
                         'ASSOCIATION_LOCAL_INSTRUMENT_UNAVAILABLE')
        event = applied['event']
        reverse = {'action':'REVOKE','association_id':event['association_id'],'evidence':'Incorrect sample association'}
        undo = self.tool('preview',reverse)
        self.tool('confirm',self.confirm_body(reverse,undo,'instrument-synthetic-revoke'))
        history = self.tool('list',token=management.READONLY)
        self.assertEqual([row['action'] for row in history['items']],['REVOKE','ATTEST'])
        status, result = self.fixture.call('reconciliation/instruments')
        result.pop('request_id',None)
        self.assertEqual((status,result),(200,history))
        self.assertEqual(self.fixture.totals(),before)
        self.assertEqual(self.db.sql('SELECT count(*) FROM finance_projection_link_events')[0][0],0)

    def test_one_day_statement_difference_keeps_separate_totals(self):
        self.db.write("INSERT INTO cards(id,name,active,invoice_payment_mode) VALUES(42,'Synthetic card',1,'MANUAL')")
        self.db.write("""INSERT INTO invoices(id,card_id,closing_date,due_date,period_start,period_end,state,
                      closed_total_cents,payment_mode,created_at,closed_at)
                      VALUES(47,42,'2026-10-20','2026-10-26','2026-09-21','2026-10-20',
                             'CLOSED',159090,'MANUAL','2026-09-21T00:00:00Z','2026-10-20T00:00:00Z')""")
        self.fixture.bill('synthetic-observed-bill','3900','2026-10-25')
        card = {**self.proposal,'instrument':'CREDIT','local_id':42,'provider_ref':'account-CREDIT'}
        proof = self.tool('preview',card)
        self.tool('confirm',self.confirm_body(card,proof,'instrument-card-fixture'))
        period = {'start':'2026-10-01','end':'2026-10-31','kind':'BILL_PAYMENT'}
        audit = self.manager.tool('audit_reconciliation',period,token=management.READONLY)
        item = next(row for row in audit['items'] if row['reason']=='STATEMENT_DUE_DATE_DIFFERS')
        self.assertEqual(item['statement']['local_issued_total'],'1590.90')
        self.assertEqual(item['alternatives'][0]['amount'],'3900')
        self.assertEqual(item['alternatives'][0]['days_from_local_due'],-1)
        self.assertEqual(item['source']['card_id'],'local:42')
        self.assertNotIn('proposal',item)
        self.assertIsNone(item['impact'])

    def test_nonoverlapping_successor_preserves_history(self):
        first = self.tool('preview',self.proposal)
        self.tool('confirm',self.confirm_body(self.proposal,first,'instrument-original'))
        successor = {**self.proposal,'local_id':422,'valid_from':'2027-01-01','valid_to':'2027-10-01'}
        next_period = self.tool('preview',successor)
        self.tool('confirm',self.confirm_body(successor,next_period,'instrument-successor'))
        history = self.tool('list')
        self.assertEqual([row['local_account_id'] for row in history['items']],[422,421])
