"""Synthetic inputs and probes shared by the published old and new containers."""
from contextlib import closing
from datetime import date, datetime, timezone
from hashlib import sha256
import hmac
import json
from pathlib import Path
import shutil
import sqlite3
import sys
from urllib.request import Request, urlopen

from finance_v2 import __version__, migrations
from finance_v2.config import Settings
from finance_v2.db import connect
from finance_v2.domain.clock import FixedClock
from finance_v2.domain.installments import create_installment_series
from finance_v2.domain.recurrence import create_series
from finance_v2.ha_pluggy_options import registry_from_options
from finance_v2.open_finance_registry import load_keyring
from finance_v2.pluggy_credential_protection import ProtectedCredential
from finance_v2.pluggy_keyring import provision

ROOT = Path('/data')
DB = ROOT/'finance_v2.sqlite3'
KEY = ROOT/'pluggy-keyring.json'
BACKUP = Path('/backup')
STAMP = '2026-10-10T12:00:00Z'
SYNC = 'a'*32
OWNER = 'synthetic-upgrade-owner-only'
CLIENT = 'synthetic-upgrade-mcp-only'


def encoded(data):
    return json.dumps(data, ensure_ascii=True, sort_keys=True, separators=(',',':'))


def seed():
    assert __version__=='0.1.43-open-finance.1'
    assert migrations.migrate(DB)==list(range(1,17))
    options = {'timezone':'UTC','ui_token':OWNER,'open_finance_enabled':True,
               'open_finance_auto_sync_enabled':False,'open_finance_auto_sync_interval_hours':'24',
               'pluggy_itau_enabled':True,'pluggy_itau_client_id':'fixture-app',
               'pluggy_itau_client_secret':'fixture-legacy-secret','pluggy_itau_item_id':'fixture-item',
               'external_clients':encoded({'fixture':{'token':CLIENT,'capabilities':['finance:read']}}),
               'oauth_clients':'{}'}
    (ROOT/'options.json').write_text(encoded(options),encoding='utf8')
    settings = Settings(DB,'UTC','127.0.0.1',8766,5000,pluggy_admin_origin='http://127.0.0.1:8766',
                        pluggy_keyring_path=KEY)
    assert provision(settings)=='CREDENTIAL_KEYRING_PROVISIONED'
    record = load_keyring(KEY).seal('fixture-managed',1,'fixture-client','fixture-managed-secret')
    clock = FixedClock(datetime(2026,10,10,12,tzinfo=timezone.utc),'UTC')
    with closing(connect(DB)) as db:
        db.execute("INSERT INTO accounts VALUES (99,'Conta sintética',1)")
        db.execute("INSERT INTO categories VALUES (99,'Categoria sintética','categoria sintetica',1)")
        db.execute("INSERT INTO cards VALUES (99,'Cartão sintético',1,'MANUAL',NULL)")
        db.execute("INSERT INTO card_calendar_versions(card_id,effective_from,closing_day,due_day) VALUES(99,'2026-09-01',10,20)")
        db.execute("""INSERT INTO invoices(id,card_id,closing_date,due_date,period_start,period_end,state,closed_total_cents,
                       payment_mode,created_at,closed_at) VALUES(99,99,'2026-10-10','2026-10-20','2026-09-11','2026-10-10',
                       'CLOSED',1800,'MANUAL',?,?)""",(STAMP,STAMP))
        db.execute("""INSERT INTO expenses(description,amount_cents,expense_date,planned_payment_method,category_id,card_id,invoice_id,
                       lifecycle_state,created_at,updated_at) VALUES('Compra sintética',1800,'2026-10-09','CREDIT_CARD',99,99,99,'ACTIVE',?,?)""",
                   (STAMP,STAMP))
        db.execute("""INSERT INTO revenues(id,description,amount_cents,competence_date,expected_on,category_id,account_id,lifecycle_state,created_at,updated_at)
                       VALUES(99,'Receita sintética',32100,'2026-10-10','2026-10-10',99,99,'ACTIVE',?,?)""",(STAMP,STAMP))
        db.execute("""INSERT INTO revenue_receipts(revenue_id,amount_cents,received_on,account_id,created_at,correlation_id)
                       VALUES(99,32100,'2026-10-10',99,?,'synthetic-upgrade')""",(STAMP,))
        create_series(db,start_date=date(2099,10,5),end_date=date(2099,10,5),description='Recorrência sintética',
                      category_id=99,frequency='MONTHLY',base_day=5,amount_cents=600,payment_method='PIX',
                      account_id=99,card_id=None,due_rule='SAME_DAY',due_offset_days=None,due_day=None,tags=(),
                      actor='fixture',correlation_id='synthetic-series',clock=clock,materialize_through=date(2099,10,5))
        create_installment_series(db,purchase_date=date(2026,10,10),card_id=None,total_cents=1234,count=2,
                                  category_id=99,description='Parcelamento sintético',actor='fixture',
                                  correlation_id='synthetic-installments',clock=clock,payment_method='PIX',
                                  account_id=99,first_due_date=date(2026,10,12))
        for connection,name,binding,access in (
            ('itau','Itaú',sha256(json.dumps(['fixture-app','fixture-item'],separators=(',',':')).encode()).hexdigest(),'LEGACY'),
            ('managed-fixture','Banco sintético','e'*64,'MANAGED'),
        ):
            db.execute('INSERT INTO of_connections(id,institution,enabled,binding_hash,updated_at) VALUES(?,?,?,?,?)',
                       (connection,name,int(access=='LEGACY'),binding,STAMP))
            db.execute('INSERT INTO of_connection_registry(connection_id,source,lifecycle,label,updated_at) VALUES(?,?,?,?,?)',
                       (connection,access,'ACTIVE' if access=='LEGACY' else 'DISABLED',name,STAMP))
        db.execute("INSERT INTO of_sync_preferences VALUES(1,0,24,1)")
        db.execute("INSERT INTO of_sync_preference_events VALUES(1,?,'UI:local',0,24)",(STAMP,))
        db.execute("INSERT INTO of_pluggy_applications VALUES('fixture-managed','Aplicação sintética','PERSONAL')")
        db.execute("INSERT INTO of_connection_credentials VALUES('fixture-managed',1,?,?,?,?)",
                   (record.key_id,record.nonce,record.ciphertext,STAMP))
        db.execute("INSERT INTO of_managed_pluggy_items VALUES('managed-fixture','fixture-managed',1,'fixture-managed-item',0)")
        db.execute("""INSERT INTO of_sync_runs(id,connection_id,actor,started_at,finished_at,state)
                       VALUES(?,'itau','fixture',?,?,'SUCCEEDED')""",(SYNC,STAMP,STAMP))
        db.execute("""INSERT INTO of_accounts(connection_id,external_id,name,type,currency)
                       VALUES('itau','bank-fixture','Conta importada','BANK','BRL')""")
        movement = {'id':'tx-fixture','description':'Compra importada','type':'DEBIT','status':'POSTED',
                    'date':'2026-10-10','amount':'12.50','currencyCode':'BRL'}
        for resource,parent,key,payload in (
            ('accounts','','bank-fixture',{'id':'bank-fixture','type':'BANK','name':'Conta importada'}),
            ('accounts','','card-fixture',{'id':'card-fixture','type':'CREDIT','name':'Cartão importado'}),
            ('transactions','bank-fixture','tx-fixture',movement),
            ('bills','card-fixture','bill-fixture',{'id':'bill-fixture','dueDate':'2026-10-20','totalAmount':'18',
                                                  'totalAmountCurrencyCode':'BRL'}),
        ):
            raw=encoded(payload)
            db.execute("INSERT INTO of_resource_records VALUES('itau',?,?,?,?,?,'PRESENT',?,?,?)",
                       (resource,parent,key,raw,sha256(raw.encode()).hexdigest(),SYNC,SYNC,STAMP))
        db.execute("""INSERT INTO of_transactions(connection_id,external_account_id,external_id,transaction_date,
                     amount_decimal,currency,type,status,description_original,first_seen_at,last_seen_at)
                     VALUES('itau','bank-fixture','tx-fixture','2026-10-10','12.50','BRL','DEBIT','POSTED','Compra importada',?,?)""",
                   (STAMP,STAMP))
        db.execute("""INSERT INTO of_classification_events(connection_id,account_id,transaction_id,action,decision_json,recorded_at,actor)
                       VALUES('itau','bank-fixture','tx-fixture','MANUAL',?,?,'fixture')""",
                   (encoded({'category':'Categoria sintética','nature':'EXPENSE','review':'CONFIRMED','origin':'MANUAL'}),STAMP))
        rule={'name':'Regra sintética desativada','description':'','priority':100,'enabled':False,'prospective':True,
              'conditions':{'connection_id':'itau','description':'Compra importada','match':'exact'},
              'result':{'category':'Categoria sintética','nature':'EXPENSE','review':'CONFIRMED'}}
        db.execute("INSERT INTO of_classification_rules(id,revision) VALUES('fixture-rule',1)")
        db.execute("INSERT INTO of_classification_rule_revisions VALUES('fixture-rule',1,0,?,'fixture',?)",
                   (STAMP,encoded(rule)))
        db.commit()


TABLES = ('accounts','categories','cards','card_calendar_versions','expenses','revenues','revenue_receipts',
          'recurring_series','recurring_series_versions','installment_series','invoices','of_connections',
          'of_accounts','of_transactions','of_resource_records','of_sync_runs','of_connection_registry',
          'of_pluggy_applications','of_connection_credentials','of_managed_pluggy_items',
          'of_sync_preferences','of_sync_preference_events','of_classification_events','of_classification_rules',
          'of_classification_rule_revisions')


def snapshot():
    def normalize(value):
        return value.hex() if isinstance(value,bytes) else value
    with closing(connect(DB)) as db:
        inventory={}
        for table in TABLES:
            keys=[r[1] for r in db.execute(f'PRAGMA table_info({table})') if r[1]!='manual_batch_id']
            rows=sorted(encoded([normalize(v) for v in row]) for row in db.execute(f'SELECT {",".join(keys)} FROM {table}'))
            inventory[table]={'rows':len(rows),'sha256':sha256(encoded(rows).encode()).hexdigest()}
        secret=ProtectedCredential(*db.execute('SELECT key_id,nonce,ciphertext FROM of_connection_credentials').fetchone())
        assert load_keyring(KEY).open('fixture-managed',1,secret)==('fixture-client','fixture-managed-secret')
        assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
        assert db.execute('PRAGMA foreign_key_check').fetchall()==[]
        ver=db.execute('PRAGMA user_version').fetchone()[0]
        history=[r[0] for r in db.execute('SELECT version FROM _finance_v2_schema_migrations ORDER BY version')]
        if ver==18:
            assert db.execute('SELECT count(*) FROM of_classification_manual_batches').fetchone()[0]==0
            assert db.execute('SELECT count(*) FROM finance_projection_link_events').fetchone()[0]==0
        assert all(inventory[table]['rows'] for table in TABLES if table not in
                   ('of_classification_rules','of_classification_rule_revisions'))
        opts=(ROOT/'options.json').read_bytes()
        runtime=registry_from_options(json.loads(opts))
        return {'schema':ver,'migrations':history,'integrity':'ok','fk_violations':0,'inventory':inventory,
                'options_sha256':sha256(opts).hexdigest(),'registry_sha256':sha256(runtime.encode()).hexdigest(),
                'keyring_sha256':sha256(KEY.read_bytes()).hexdigest(),'credential_decryption':'PASS'}


def transfer(source,target):
    assert not (target/DB.name).exists()
    with closing(sqlite3.connect((source/DB.name).as_uri()+'?mode=ro',uri=True)) as src, closing(sqlite3.connect(target/DB.name)) as dst:
        src.backup(dst)
    for name in ('options.json',KEY.name):
        shutil.copy2(source/name,target/name)


def http(path,headers=None,body=None):
    return urlopen(Request('http://127.0.0.1:8766'+path,data=body,headers=headers or {}),timeout=12)


def probe():
    csrf='synthetic-upgrade-session'
    sig=hmac.new(OWNER.encode(),csrf.encode(),sha256).hexdigest()
    owner={'Cookie':f'finance_v2_session={csrf}.{sig}'}
    def get(path):
        with http(path,owner) as r:
            assert r.status==200
            return r.read()
    def rpc(method,params):
        body=encoded({'jsonrpc':'2.0','method':method,'params':params,'id':7}).encode()
        with http('/mcp',{'Content-Type':'application/json','Accept':'application/json','Authorization':'Bearer '+CLIENT},body) as r:
            assert r.status==200
            data=json.load(r)
        assert 'error' not in data, method
        return data['result']
    get('/api/v2/health')
    get('/app/')
    get('/api/v2/open-finance/catalogs')
    dash=json.loads(get('/api/v2/dashboard?month=2026-10'))
    initialized=rpc('initialize',{})
    assert initialized['serverInfo']['version']==__version__
    tools=rpc('tools/list',{})['tools']
    result=rpc('tools/call',{'name':'finance_get_summary','arguments':{'month':'2026-10'}})
    text=json.loads(result['content'][0]['text'])
    assert not result.get('isError') and text['summary']==dash['summary']
    if __version__=='0.1.45-open-finance.1':
        cards=json.loads(get('/api/v2/open-finance/adjusted?start=2026-10-01&end=2026-10-31&view=cards'))
        assert cards['contract']=='FINANCE-ADJUSTED/1' and cards['cards']
        assert b'mountCards' in get('/app/assets/open-finance-cards.js')
    return {'version':__version__,'dashboard_summary':dash['summary'],'tools_sha256':sha256(encoded(tools).encode()).hexdigest(),
            'mcp_summary':'PASS','http':'PASS'}


mode = sys.argv[1]
if mode=='seed':
    seed()
elif mode=='inventory':
    print(encoded(snapshot()))
elif mode=='probe':
    print(encoded(probe()))
elif mode=='ping':
    with http('/api/v2/health') as response:
        assert response.status==200
elif mode=='backup':
    transfer(ROOT,BACKUP)
elif mode=='restore':
    transfer(BACKUP,ROOT)
elif mode=='idempotence':
    assert migrations.migrate(DB)==[]
elif mode=='guard':
    assert __version__=='0.1.43-open-finance.1'
    try:
        migrations.require_current_schema(DB)
    except migrations.MigrationError:
        pass
    else:
        raise AssertionError('Schema 18 accepted by 0.1.43')
