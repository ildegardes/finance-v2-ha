"""Audit a single canonical projection snapshot using REST and MCP reads."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal, localcontext
import json
import os
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

CONTRACT = 'FINANCE-ADJUSTED/1'
DIMENSIONS = ('currency','direction','group','disposition')
PARTS = ('id','sources','source_date','appropriation_date','direction','amount','currency','group',
         'disposition','nature','rule','link_id','invoice_due_date','original_amount')
EFFECTIVE = ('salary','other_income','proceeds')


class AuditError(Exception):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None


def transport(url, token, payload=None):
    headers = {'Accept':'application/json','Authorization':'Bearer '+token}
    if payload is not None:
        headers['Content-Type'] = 'application/json'
    request = Request(url, data=json.dumps(payload).encode() if payload is not None else None,headers=headers)
    try:
        with build_opener(NoRedirect).open(request,timeout=45) as response:
            return json.load(response)
    except HTTPError as error:
        raise AuditError(f'HTTP {error.code}. Em 409 repita o recorte inteiro com novo snapshot.') from None


def base_url(value):
    parsed = urlsplit(value)
    secure = parsed.scheme=='https' or parsed.scheme=='http' and parsed.hostname in ('127.0.0.1','::1','localhost')
    if not secure or not parsed.hostname or parsed.username or parsed.query or parsed.fragment:
        raise AuditError('Use HTTPS ou um endereço HTTP de loopback, sem credenciais na URL.')
    return value.rstrip('/')


def retrieve_rows(get, cards, scope, size):
    rows = {}
    page = 1
    while True:
        result = get({**scope,'view':'facts','snapshot':cards['snapshot'],'page':page,'page_size':size})
        if (result['contract']!=CONTRACT or result['snapshot']!=cards['snapshot']
            or result['total']!=cards['total'] or result['page']!=page or result['page_size']!=size):
            raise AuditError('Snapshot, paginação ou total divergente.')
        expected = min(size,cards['total']-(page-1)*size)
        if len(result['items'])!=expected or result['has_more']!=(page*size<cards['total']):
            raise AuditError('Página incompleta ou sinalização de continuidade divergente.')
        for item in result['items']:
            identity = item['id']
            if not identity or identity in rows or not item['sources']:
                raise AuditError('Fato sem identidade ou repetido entre páginas.')
            rows[identity] = {key:item.get(key) for key in PARTS}
        if not result['has_more']:
            public = defaultdict(Decimal)
            for item in rows.values():
                public[item['currency']] += Decimal(item['amount'])
            if dict(public)!={key:Decimal(value) for key,value in result['totals'].items()}:
                raise AuditError('Total da coleção de fatos diverge dos valores paginados.')
            return rows, page
        page += 1


def verify(rows, cards, scope):
    books = defaultdict(lambda:defaultdict(Decimal))
    grouped = defaultdict(Decimal)
    counts = defaultdict(Counter)
    for item in rows.values():
        day = item['appropriation_date']
        if not day or not scope['start']<=day<=scope['end'] or day>cards['as_of']:
            raise AuditError('Competência de um fato está fora do recorte.')
        currency,direction,group,disposition = (item[key] for key in DIMENSIONS)
        amount = Decimal(item['amount'])
        if not amount.is_finite():
            raise AuditError('Montante de fato inválido.')
        grouped[(currency,direction,group,disposition)] += amount
        for key in ((currency,None),(currency,day[:7])):
            book = books[key]
            counts[key][disposition] += 1
            book[(disposition,direction)] += amount
            if disposition=='included':
                book[('group',group)] += amount

    differences = []
    actual = {(currency,None):value for currency,value in cards['currencies'].items()}
    actual.update({(item['currency'],item['month']):item['totals'] for item in cards['months']})
    for currency,month in sorted(actual.keys()|books.keys(),key=lambda k:(k[0],k[1] or '')):
        key = (currency,month)
        values = actual.get(key,{})
        book = books[key]
        group_names = values.get('by_group',{}).keys() | {name for kind,name in book if kind=='group'}
        checks = {
            'adjusted_incoming':book[('included','incoming')],
            'adjusted_outgoing':book[('included','outgoing')],
            'available_result':book[('included','incoming')]-book[('included','outgoing')],
            'effective_income':sum((book[('group',name)] for name in EFFECTIVE),Decimal(0)),
            'net_consumption':book[('group','consumption')],
        }
        declared = dict(values)
        for name in group_names:
            checks['by_group.'+name] = book[('group',name)]
            declared['by_group.'+name] = values.get('by_group',{}).get(name,'0')
        for status in ('included','excluded','suppressed'):
            for direction in ('incoming','outgoing'):
                checks[f'{status}.{direction}'] = book[(status,direction)]
                declared[f'{status}.{direction}'] = values.get('totals_by_disposition',{}).get(status,{}).get(direction,'0')
        for field, amount in checks.items():
            card = Decimal(declared.get(field,'0'))
            if card!=amount:
                differences.append({'currency':currency,'month':month,'field':field,'facts':str(amount),'cards':str(card)})
        if dict(counts[key])!=values.get('counts',{}):
            differences.append({'currency':currency,'month':month,'field':'counts'})
    return differences, [{**dict(zip(DIMENSIONS,key)),'amount':str(value)} for key,value in sorted(grouped.items())]


def audit(rest, mcp, scope, page_size):
    with localcontext() as context:
        context.prec = 96
        sets = [get({**scope,'view':'cards','diagnostics':True}) for get in (rest,mcp)]
        cards, remote = sets
        if any(entry['contract']!=CONTRACT for entry in sets):
            raise AuditError('Contrato FINANCE-ADJUSTED/1 ausente.')
        for field in ('snapshot','basis','as_of','total','currencies','months','coverage'):
            if cards[field]!=remote[field]:
                raise AuditError(f'Divergência REST/MCP no campo de cards {field}.')
        if cards.get('patrimonial_scope')!=remote.get('patrimonial_scope'):
            raise AuditError('Divergência REST/MCP nas evidências patrimoniais.')
        rows,pages = retrieve_rows(rest,cards,scope,page_size)
        remote_rows,_ = retrieve_rows(mcp,remote,scope,page_size)
        if rows!=remote_rows:
            mismatch = sum(rows.get(key)!=remote_rows.get(key) for key in rows.keys()|remote_rows.keys())
            raise AuditError(f'Divergência REST/MCP em {mismatch} identidades de fatos.')
        differences,grouped = verify(rows,cards,scope)
        invariants = [entry['diagnostics']['invariants']['balanced'] for entry in sets]
        stale = [entry['quality']['stale_link_count'] for entry in sets]
        if stale[0]!=stale[1]:
            raise AuditError('Contagem de vínculos obsoletos diverge entre REST e MCP.')
        return {
            'contract':CONTRACT,'snapshot':cards['snapshot'],'facts':len(rows),'pages_per_api':pages,
            'coverage':cards['coverage']['state'],'stale_links':stale[0],
            'grouped_amounts':grouped,'differences':differences,'server_balanced':invariants,
            'passed':not differences and all(invariants) and stale[0]==0,
        }


def audit_reconciliation(rest, mcp, scope, page_size):
    snapshot = None
    ids = set()
    page = 1
    while True:
        query = {**scope,'page':page,'page_size':page_size,**({'snapshot':snapshot} if snapshot else {})}
        left,right = (get(query) for get in (rest,mcp))
        for output in (left,right):
            output.pop('request_id',None)
        if left!=right or left['contract']!='FINANCE-RECONCILIATION-AUDIT/1':
            raise AuditError('Divergência REST/MCP na auditoria de conciliação.')
        pagination = left['pagination']
        if snapshot is None:
            snapshot = left['snapshot']
            total = pagination['total']
        if (left['snapshot']!=snapshot or pagination['page']!=page
            or pagination['per_page']!=page_size or pagination['total']!=total
            or len(left['items'])!=min(page_size,total-(page-1)*page_size)
            or pagination['has_more']!=(page*page_size<total)):
            raise AuditError('Snapshot ou paginação da auditoria mudou.')
        for item in left['items']:
            if not item['id'] or item['id'] in ids:
                raise AuditError('Identidade de auditoria ausente ou repetida.')
            ids.add(item['id'])
        if not pagination['has_more']:
            break
        page += 1
    integrity = left['fact_integrity']
    return {'contract':left['contract'],'coverage':left['coverage'],'candidates':len(ids),'pages_per_api':page,
            'counts':left['counts'],'by_kind':left['by_kind'],'facts':integrity['count'],
            'duplicate_ids':integrity['duplicate_ids'],'stale_links':integrity['stale_links'],
            'passed':len(ids)==total and not integrity['duplicate_ids'] and not integrity['stale_links']}


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--rest-base',required=True)
    parser.add_argument('--mcp-base')
    parser.add_argument('--start',type=date.fromisoformat,required=True)
    parser.add_argument('--end',type=date.fromisoformat,required=True)
    parser.add_argument('--page-size',type=int,choices=(25,50,100),default=50)
    parser.add_argument('--reconciliation',action='store_true')
    parser.add_argument('--sanitized',action='store_true')
    args = parser.parse_args()
    if args.start>args.end:
        parser.error('Início posterior ao fim.')
    try:
        rest_base = base_url(args.rest_base)
        mcp_base = base_url(args.mcp_base or args.rest_base)
        rest_token = os.environ.get('FINANCE_AUDIT_REST_TOKEN')
        mcp_token = os.environ.get('FINANCE_AUDIT_MCP_TOKEN')
        if not rest_token or not mcp_token:
            raise AuditError('Forneça FINANCE_AUDIT_REST_TOKEN e FINANCE_AUDIT_MCP_TOKEN no processo local.')

        route,tool = ('reconciliation/audit','finance_audit_reconciliation') if args.reconciliation else (
            'adjusted','finance_get_adjusted_projection')

        def rest(params):
            query = {k:int(v) if isinstance(v,bool) else v for k,v in params.items()}
            return transport(rest_base+'/api/v2/open-finance/'+route+'?'+urlencode(query),rest_token)

        def mcp(params):
            envelope = transport(mcp_base+'/mcp',mcp_token,{'jsonrpc':'2.0','id':1,'method':'tools/call',
                                 'params':{'name':tool,'arguments':params}})
            if 'error' in envelope:
                raise AuditError('MCP recusou a consulta de projeção.')
            return envelope['result']['structuredContent']

        run = audit_reconciliation if args.reconciliation else audit
        result = run(rest,mcp,{'start':args.start.isoformat(),'end':args.end.isoformat()},args.page_size)
        if args.sanitized and not args.reconciliation:
            result = {key:value for key,value in result.items() if key not in ('snapshot','grouped_amounts','differences')}

        print(json.dumps(result,ensure_ascii=False,indent=2))
        return 0 if result['passed'] else 1
    except (AuditError,OSError,ValueError,KeyError) as error:
        if not isinstance(error,AuditError):
            error = AuditError(f'Falha de transporte ou resposta incompatível ({type(error).__name__}).')
        parser.exit(1,f'{error}\n')


if __name__=='__main__':
    raise SystemExit(main())
