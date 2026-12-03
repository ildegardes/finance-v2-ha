"""Phase 3.3 fixture and checks layered over the Phase 3.2 synthetic seed."""
from base64 import urlsafe_b64encode
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

from finance_v2.api import Application, Identity
from finance_v2.authorization import FINANCE_SCOPES
from finance_v2.oauth_server import OAuthFailure
from finance_v2.oauth import RESOURCE, AUTHORIZATION_METADATA_PATH, RESOURCE_METADATA_PATH
from finance_v2.open_finance_reconciliation import dispatch as reconcile

CLIENT_ID = 'synthetic-finance-app'
IDENTITY = 'CLIENT:synthetic-finance-app'
REDIRECT = 'https://example.invalid/oauth/callback'
OAUTH_FILE = 'promotion-fixture-oauth.json'
BASE_SCOPES = frozenset(('finance:read', 'finance:write'))
READ_SCOPES = frozenset(('finance:read', 'finance:openfinance:read', 'finance:management:read'))

def settings():
    from finance_v2.config import OAuthClient, PluggyConnection
    return Settings(DB, 'UTC', '127.0.0.1', 8766, 5000, ui_token=OWNER,
                    oauth_clients=(OAuthClient(CLIENT_ID, IDENTITY, (REDIRECT,)),),
                    pluggy_connections=(PluggyConnection('itau', 'Itaú', 'fixture-app',
                        'fixture-legacy-secret', 'fixture-item', True),))


def grant(app, scopes):
    service = app.oauth
    verifier = 'v' * 43
    challenge = urlsafe_b64encode(sha256(verifier.encode()).digest()).decode().rstrip('=')
    args = {'client_id':CLIENT_ID, 'redirect_uri':REDIRECT, 'response_type':'code',
            'resource':RESOURCE, 'state':'promotion-proof', 'code_challenge':challenge,
            'code_challenge_method':'S256'}
    if scopes is not None:
        args['scope'] = ' '.join(sorted(scopes))
    row, binding = service.begin(args)
    _, row = service.act({'request_id':row['request_id'], 'action':'login', 'ui_token':OWNER,
                          'csrf':service.csrf(row,binding,'login')},binding)
    _, location = service.act({'request_id':row['request_id'], 'action':'allow',
                               'csrf':service.csrf(row,binding,'consent')},binding)
    query = parse_qs(urlsplit(location).query)
    assert query['state'] == ['promotion-proof']
    status, token = service.exchange({'grant_type':'authorization_code','client_id':CLIENT_ID,
        'redirect_uri':REDIRECT,'resource':RESOURCE,'code_verifier':verifier,'code':query['code'][0]})
    assert status == 200 and frozenset(token['scope'].split()) == (
        frozenset({'finance:read'}) if scopes is None else scopes)
    return token


def seed_upgrade():
    seed()
    opts_path = ROOT / 'options.json'
    opts = json.loads(opts_path.read_text(encoding='utf-8'))
    opts['oauth_clients'] = encoded({CLIENT_ID:{'identity_client_id':IDENTITY,'redirect_uris':[REDIRECT]}})
    opts['pluggy_santander_enabled'] = True
    opts.update(pluggy_santander_client_id='fixture-santander-app',
                pluggy_santander_client_secret='fixture-santander-secret',
                pluggy_santander_item_id='fixture-santander-item')
    opts_path.write_text(encoded(opts), encoding='utf-8')
    fixed = FixedClock(datetime(2026,10,20,12,tzinfo=timezone.utc),'UTC')
    with closing(connect(DB)) as db:
        binding = sha256(encoded(['fixture-santander-app','fixture-santander-item']).encode()).hexdigest()
        db.execute("""INSERT INTO of_connections(id,institution,enabled,binding_hash,updated_at)
                      VALUES('santander','Santander',1,?,?)""",(binding,STAMP))
        db.execute("""INSERT INTO of_connection_registry(connection_id,source,lifecycle,label,updated_at)
                      VALUES('santander','LEGACY','ACTIVE','Santander',?)""",(STAMP,))
        expense = db.execute("""INSERT INTO expenses(description,amount_cents,expense_date,due_date,planned_payment_method,
                                category_id,account_id,lifecycle_state,created_at,updated_at)
                                VALUES('Liquidação sintética',1250,'2026-10-10','2026-10-10','PIX',99,99,'ACTIVE',?,?)""",
                             (STAMP,STAMP)).lastrowid
        payment = db.execute("""INSERT INTO expense_payments(expense_id,amount_cents,paid_on,payment_method,
                                 account_id,source,correlation_id) VALUES(?,1250,'2026-10-10','PIX',99,'MANUAL','fixture')""",
                             (expense,)).lastrowid
    app = Application(settings(),fixed)
    ui = Identity('UI:local','UI','synthetic-csrf')
    proposal = {'kind':'MANUAL_IMPORT','left':['OF_TRANSACTION','itau','bank-fixture','tx-fixture'],
                'right':['EXPENSE_PAYMENT',str(payment)],'currency':'BRL','amount':'12.50','evidence':'Fixture'}
    preview,_ = reconcile(app,'reconciliation_preview',ui,proposal,{})
    assert preview['valid'],preview['reason']
    link,_ = reconcile(app,'reconciliation_confirm',ui,{'proposal':proposal,
                       'digest':preview['digest'],'confirmed':True},{})
    assert link['state'] == 'CONFIRMED'
    app = Application(settings())
    token = grant(app,BASE_SCOPES)
    (ROOT/OAUTH_FILE).write_text(encoded(token),encoding='utf-8')


def inventory_upgrade():
    result = snapshot()
    with closing(connect(DB)) as db:
        history = [list(row) for row in db.execute('SELECT version,name,sha256,applied_at FROM _finance_v2_schema_migrations ORDER BY version')]
        names = [row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
                 if not row[0].startswith('sqlite_') and row[0] != '_finance_v2_schema_migrations']
        result['inventory'] = {}
        for table in names:
            # All legacy columns plus their values. Migration 019 appends four empty defaults.
            columns = [row[1] for row in db.execute(f'PRAGMA table_info("{table}")')
                       if not (table.startswith('oauth_') and row[1].endswith('management_scopes'))]
            keys = ','.join('"'+column+'"' for column in columns)
            rows = [encoded([v.hex() if isinstance(v,bytes) else v for v in row])
                    for row in db.execute(f'SELECT {keys} FROM "{table}"')]
            result['inventory'][table] = {'rows':len(rows),'sha256':sha256(encoded(sorted(rows)).encode()).hexdigest()}
        if result['schema']==19:
            for table, fields in (('oauth_authorization_requests',('requested_management_scopes','granted_management_scopes')),
                                  ('oauth_access_tokens',('management_scopes',)),('oauth_refresh_tokens',('management_scopes',))):
                for field in fields:
                    assert db.execute(f'SELECT count(*) FROM {table} WHERE {field}<>""').fetchone()[0]==0
    return {**result,'history':history}


def rpc_with(token,method,params=None,expected=200):
    body = encoded({'jsonrpc':'2.0','method':method,'params':params or {},'id':7}).encode()
    try:
        with http('/mcp',{'Content-Type':'application/json','Accept':'application/json',
                          'Authorization':'Bearer '+token},body) as response:
            assert response.status==expected
            return json.load(response)['result']
    except HTTPError as error:
        assert error.code==expected,(method,error.code,expected)
        return json.load(error)['error']


def tool(token,name,args=None,expected=200):
    result=rpc_with(token,'tools/call',{'name':name,'arguments':args or {}},expected)
    return result['structuredContent'] if expected==200 else result


def probe_upgrade():
    result=probe()
    token=json.loads((ROOT/OAUTH_FILE).read_text(encoding='utf-8'))['access_token']
    tools=rpc_with(token,'tools/list')['tools']
    assert len(tools)==17 and sha256(encoded(tools).encode()).hexdigest()==result['tools_sha256']
    view=tool(token,'finance_get_summary',{'month':'2026-10'})
    assert view['summary']==result['dashboard_summary']
    with http('/api/v2/open-finance/adjusted?start=2026-10-01&end=2026-10-31&view=cards',
              {'Authorization':'Bearer '+OWNER}) as response:
        report=json.load(response)
        report.pop('request_id',None)
        assert report['contract']=='FINANCE-ADJUSTED/1'
    with http('/api/v2/context',{'Authorization':'Bearer '+OWNER}) as response:
        assert response.status==200
    return {**result,'legacy_grant_access':'PASS','adjusted_sha256':sha256(encoded(report).encode()).hexdigest()}


def validate_management():
    app=Application(settings())
    for path in (RESOURCE_METADATA_PATH,AUTHORIZATION_METADATA_PATH):
        with http(path) as response:
            assert set(json.load(response)['scopes_supported'])==FINANCE_SCOPES
    original=json.loads((ROOT/OAUTH_FILE).read_text(encoding='utf-8'))
    default=grant(app,None)
    access=default['access_token']
    assert len(rpc_with(access,'tools/list')['tools'])==17
    assert tool(access,'finance_get_adjusted_projection',expected=403)['code']=='FORBIDDEN'
    try:
        app.oauth.exchange({'grant_type':'refresh_token','client_id':CLIENT_ID,'resource':RESOURCE,
                           'refresh_token':original['refresh_token'],'scope':' '.join(sorted(FINANCE_SCOPES))})
    except OAuthFailure as error:
        assert getattr(error,'code',None)=='invalid_scope' or str(error)=='invalid_scope'
    else:
        raise AssertionError('legacy refresh expanded or invalid request was accepted')
    status,refreshed=app.oauth.exchange({'grant_type':'refresh_token','client_id':CLIENT_ID,
                                       'resource':RESOURCE,'refresh_token':original['refresh_token']})
    assert status==200 and set(refreshed['scope'].split())==BASE_SCOPES
    assert len(rpc_with(refreshed['access_token'],'tools/list')['tools'])==17
    scoped=grant(app,READ_SCOPES)['access_token']
    read_names={entry['name'] for entry in rpc_with(scoped,'tools/list')['tools']}
    assert 'finance_get_adjusted_projection' in read_names and 'finance_confirm_classification_batch' not in read_names
    assert tool(scoped,'finance_confirm_classification_batch',expected=403)['code']=='FORBIDDEN'
    full=grant(app,FINANCE_SCOPES)['access_token']
    definitions=rpc_with(full,'tools/list')['tools']
    names={item['name'] for item in definitions}
    legacy_names={item['name'] for item in rpc_with(access,'tools/list')['tools']}
    assert len(definitions)==75 and len(names-legacy_names)==58
    for entry in definitions:
        assert entry['inputSchema']['type']=='object'
        assert all(type(entry['annotations'][key]) is bool for key in ('readOnlyHint','destructiveHint','idempotentHint'))
    assert not next(item for item in definitions if item['name']=='finance_confirm_classification_batch')['annotations']['readOnlyHint']
    assert next(item for item in definitions if item['name']=='finance_preview_classification_batch')['annotations']['readOnlyHint']
    context=tool(full,'finance_get_management_context')
    assert set(context['granted_scopes'])==FINANCE_SCOPES
    period={'start':'2026-10-01','end':'2026-10-31'}
    report=tool(full,'finance_get_adjusted_projection',{**period,'view':'cards'})
    assert report['contract']=='FINANCE-ADJUSTED/1'
    with closing(connect(DB)) as db:
        event=db.execute("SELECT max(id) FROM of_classification_events WHERE transaction_id='tx-fixture'").fetchone()[0]
    request={'selection':[{'identity':{'connection_id':'itau','account_id':'bank-fixture','transaction_id':'tx-fixture'},
                           'event':event}], 'decision':{'nature':'EXPENSE','category':'Rótulo sintético'},'projection':period}
    preview=tool(full,'finance_preview_classification_batch',request)
    confirmation={**request,'digest':preview['digest'],'financial_digest':preview['financial_digest'],
                  'confirmation_token':preview['confirmation_token'],'confirmed':True}
    assert tool(full,'finance_confirm_classification_batch',confirmation)['applied']==1
    assert tool(full,'finance_confirm_classification_batch',confirmation)['replayed']
    return {'legacy_access':17,'renewed_legacy_access':17,'default_scope_access':17,'limited_access':len(read_names),
            'management':58,'all':75,'legacy_refresh_widening_rejected':True,'read_write_denial':True,
            'adjusted':report['contract'],'preview':'PASS','confirmation':'PASS','replay':'PASS'}


def copy_upgrade(source,target):
    transfer(source,target)
    shutil.copy2(source/OAUTH_FILE,target/OAUTH_FILE)


mode = sys.argv[1]
if mode=='seed':
    seed_upgrade()
elif mode=='inventory':
    print(encoded(inventory_upgrade()))
elif mode=='probe':
    print(encoded(probe_upgrade()))
elif mode=='management':
    print(encoded(validate_management()))
elif mode=='ping':
    with http('/api/v2/health') as response:
        assert response.status==200
elif mode=='backup':
    copy_upgrade(ROOT,BACKUP)
elif mode=='restore':
    copy_upgrade(BACKUP,ROOT)
elif mode=='idempotence':
    assert migrations.migrate(DB)==[]
elif mode=='guard':
    assert __version__=='0.1.45-open-finance.1'
    try:
        migrations.require_current_schema(DB)
    except migrations.MigrationError:
        pass
    else:
        raise AssertionError('Schema 19 accepted by 0.1.45')
else:
    raise AssertionError('unknown fixture command')
