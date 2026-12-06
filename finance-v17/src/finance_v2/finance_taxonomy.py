"""ID-preserving category and subcategory planning and audit."""
from hashlib import sha256
import json

from .domain.idempotent import execute_financial
from .domain.catalog import normalize_name
from .domain.support import audit_event
from .open_finance_classification import encode, string
from .open_finance_reconciliation import fields, invalid

CONTRACT = 'FINANCE-TAXONOMY/1'
TABLES = {'category':'categories','subcategory':'of_finance_subcategories'}


def _row(db, kind, id):
    row = db.execute(f'''SELECT c.*,coalesce(o.position,0) AS display_order FROM {TABLES[kind]} c
        LEFT JOIN finance_taxonomy_order o ON o.{kind}_id=c.id WHERE c.id=?''',(id,)).fetchone()
    if row is None:
        invalid('RESOURCE_NOT_FOUND',404)
    return dict(row)


def _counts(db, kind, id):
    if kind=='category':
        tables = ('expenses','revenues','recurring_series_versions','revenue_recurring_series',
                  'revenue_recurring_series_versions','of_finance_subcategories')
        existing = {row[0] for row in db.execute("SELECT name FROM sqlite_schema WHERE type='table'")}
        counts = {table:db.execute(f'SELECT count(*) FROM {table} WHERE category_id=?',(id,)).fetchone()[0]
                  for table in tables if table in existing}
    else:
        counts = {}
    key = 'category_id' if kind=='category' else 'subcategory_id'
    counts['classification_events'] = db.execute("""SELECT count(*) FROM of_classification_events
        WHERE json_extract(decision_json,?)=? OR json_extract(previous_json,?)=?""",
        ('$.'+key,id,'$.'+key,id)).fetchone()[0]
    counts['rule_revisions'] = db.execute("""SELECT count(*) FROM of_classification_rule_revisions
        WHERE json_extract(definition_json,?)=?""",('$.result.'+key,id)).fetchone()[0]
    return counts


def listing(db, body):
    fields(body,(),('limit','offset'))
    limit,offset = body.get('limit',25),body.get('offset',0)
    if type(limit) is not int or not 1<=limit<=50 or type(offset) is not int or not 0<=offset<=10000:
        invalid()
    # Category and child identifiers have independent namespaces.
    rows = db.execute("""SELECT 'category' as kind,c.id,NULL AS category_id,c.name,c.active,coalesce(o.position,0) AS display_order
        FROM categories c LEFT JOIN finance_taxonomy_order o ON o.category_id=c.id
        UNION ALL SELECT 'subcategory',s.id,s.category_id,s.name,s.active,coalesce(o.position,0)
        FROM of_finance_subcategories s LEFT JOIN finance_taxonomy_order o ON o.subcategory_id=s.id
        ORDER BY category_id,display_order,name,id LIMIT ? OFFSET ?""",(limit+1,offset)).fetchall()
    return {'contract':CONTRACT,'items':[dict(row) for row in rows[:limit]],
            'next_offset':offset+limit if len(rows)>limit else None}


def preview(db, request):
    fields(request,('kind','id'),('name','active','display_order','reverse_event'))
    kind,id = request['kind'],request['id']
    if not isinstance(kind,str) or kind not in TABLES or type(id) is not int or not 0<id<2**63:
        invalid()
    before = _row(db,kind,id)
    changes = {key:request[key] for key in ('name','active','display_order') if key in request}
    latest = db.execute("""SELECT id,event_type,metadata_json FROM lifecycle_events
        WHERE entity_type=? AND entity_id=? ORDER BY id DESC LIMIT 1""",(kind.upper(),id)).fetchone()
    if 'reverse_event' in request:
        if (changes or type(request['reverse_event']) is not int or not latest
            or latest['id']!=request['reverse_event'] or latest['event_type']!='TAXONOMY_UPDATED'):
            invalid('TAXONOMY_STALE',409)
        recorded = json.loads(latest['metadata_json'])
        if any(recorded['after'][key]!=before[key] for key in ('name','active','display_order')):
            invalid('TAXONOMY_STALE',409)
        changes = {key:recorded['before'][key] for key in ('name','active','display_order')}
    active,order = changes.get('active',bool(before['active'])),changes.get('display_order',before['display_order'])
    if type(active) not in (bool,int) or active not in (0,1) or type(order) is not int or not 0<=order<=100000:
        invalid()
    name = string(changes.get('name',before['name']),120).strip()
    normalized = before['normalized_name'] if name==before['name'] else normalize_name(name)
    query = f"SELECT id FROM {TABLES[kind]} WHERE normalized_name=? AND id<>?"
    parameters = (normalized,id)
    if kind=='subcategory':
        query+=' AND category_id=?'
        parameters=(*parameters,before['category_id'])
    if db.execute(query,parameters).fetchone():
        invalid('TAXONOMY_NAME_CONFLICT',409)
    after = {**before,'name':name,'normalized_name':normalized,'active':int(active),'display_order':order}
    counts = _counts(db,kind,id)
    digest = sha256(encode([request,before,after,counts,latest['id'] if latest else None]).encode()).hexdigest()
    return {'contract':CONTRACT,'digest':digest,'before':before,'after':after,'references':counts,
            'confirmable':before!=after,'historical_policy':'PRESERVE_IDS_AND_STORED_DECISIONS'}


def confirm(db, request, digest, actor, clock, key, correlation_id):
    def effect():
        plan = preview(db,request)
        if digest!=plan['digest'] or not plan['confirmable']:
            invalid('TAXONOMY_STALE',409)
        id,kind = request['id'],request['kind']
        after = plan['after']
        db.execute(f'UPDATE {TABLES[kind]} SET name=?,normalized_name=?,active=? WHERE id=?',
                   (after['name'],after['normalized_name'],after['active'],id))
        db.execute(f'''INSERT INTO finance_taxonomy_order({kind}_id,position) VALUES (?,?)
            ON CONFLICT({kind}_id) DO UPDATE SET position=excluded.position''',(id,after['display_order']))
        event = audit_event(db,kind.upper(),id,'TAXONOMY_UPDATED',actor,correlation_id,clock,
                            {'before':plan['before'],'after':after,'reverses':request.get('reverse_event')})
        return kind.upper(),id,{'id':id,'event':event}
    result,replayed = execute_financial(db,client_id=actor,operation='taxonomy_update',key=key,
                                       payload={'request':request,'digest':digest},clock=clock,effect=effect)
    return {**result,'replayed':replayed}


TAXONOMY_LIMIT = 200


def _entry_name(value):
    name = string(value,80).strip()
    if not name:
        invalid('TAXONOMY_INVALID')
    return name,normalize_name(name)


def _bulk_create_plan(db,request):
    fields(request,(),('categories','subcategories'))
    categories,children = request.get('categories',[]),request.get('subcategories',[])
    if not isinstance(categories,list) or not isinstance(children,list) or not 1<=len(categories)+len(children)<=TAXONOMY_LIMIT:
        invalid('TAXONOMY_LIMIT')
    defaults = {row['normalized_name']:dict(row) for row in db.execute('SELECT * FROM categories')}
    subcategories = {(row['category_id'],row['normalized_name']):dict(row)
                     for row in db.execute('SELECT * FROM of_finance_subcategories')}
    parents,seen,categories_out,children_out = {},set(),[],[]
    for entry in categories:
        fields(entry,('key','name'))
        key = string(entry['key'],64).strip()
        name,norm = _entry_name(entry['name'])
        if not key or key in parents or norm in seen:
            invalid('TAXONOMY_DUPLICATE',409)
        stored = defaults.get(norm)
        if stored and not stored['active']:
            invalid('TAXONOMY_PARENT_ARCHIVED',409)
        parents[key] = stored['id'] if stored else key
        seen.add(norm)
        categories_out.append({'kind':'category','key':key,'name':name,'normalized_name':norm,
                               'id':stored['id'] if stored else None,'action':'REUSE' if stored else 'CREATE'})
    seen.clear()
    for entry in children:
        fields(entry,('name',),('category_id','parent_key'))
        if ('category_id' in entry)==('parent_key' in entry):
            invalid('TAXONOMY_INVALID')
        if 'parent_key' in entry:
            parent = parents.get(string(entry['parent_key'],64).strip())
        else:
            parent = entry['category_id']
            if type(parent) is not int or not any(row['active'] and row['id']==parent for row in defaults.values()):
                parent = None
        if parent is None:
            invalid('RESOURCE_NOT_FOUND',404)
        name,norm = _entry_name(entry['name'])
        pair = (parent,norm)
        if pair in seen:
            invalid('TAXONOMY_DUPLICATE',409)
        seen.add(pair)
        stored = subcategories.get(pair)
        if stored and not stored['active']:
            invalid('TAXONOMY_NAME_CONFLICT',409)
        children_out.append({'kind':'subcategory','parent':parent,'name':name,'normalized_name':norm,
                             'id':stored['id'] if stored else None,'action':'REUSE' if stored else 'CREATE'})
    return [*categories_out,*children_out]


def batch_event(db,id):
    row = db.execute("SELECT * FROM lifecycle_events WHERE id=? AND entity_type='TAXONOMY_BATCH'",(id,)).fetchone()
    if row is None:
        invalid('RESOURCE_NOT_FOUND',404)
    return {'event':row['id'],'event_type':row['event_type'],'actor':row['actor'],'recorded_at':row['created_at'],
            **json.loads(row['metadata_json'])}


def _archive_plan(db,request):
    fields(request,('reverse_event',))
    source = batch_event(db,request['reverse_event'])
    if source['event_type']!='BATCH_CREATED' or db.execute("""SELECT 1 FROM lifecycle_events
            WHERE entity_type='TAXONOMY_BATCH' AND event_type='BATCH_REVERSED'
            AND entity_id=?""",(source['event'],)).fetchone():
        invalid('TAXONOMY_STALE',409)
    created = [item for item in source['items'] if item['action']=='CREATE']
    result = []
    for item in reversed(created):
        kind,id = item['kind'],item['id']
        current = _row(db,kind,id)
        counts = _counts(db,kind,id)
        covered_children = sum(child['kind']=='subcategory' and child.get('category_id')==id for child in created)
        if current['name']!=item['name'] or not current['active'] or current['display_order'] or any(
            count>(covered_children if key=='of_finance_subcategories' else 0) for key,count in counts.items()
        ):
            invalid('TAXONOMY_REFERENCES_OR_CHANGE',409)
        result.append({**item,'action':'ARCHIVE'})
    return result


def preview_batch(db,request):
    items = _archive_plan(db,request) if 'reverse_event' in request else _bulk_create_plan(db,request)
    digest = sha256(encode([CONTRACT,request,items]).encode()).hexdigest()
    return {'contract':CONTRACT,'digest':digest,'confirmable':any(item['action']!='REUSE' for item in items),
            'items':items,'count':len(items)}


def confirm_batch(db,request,digest,actor,clock,key,correlation_id):
    def effect():
        plan = preview_batch(db,request)
        if not plan['confirmable'] or plan['digest']!=digest:
            invalid('TAXONOMY_STALE',409)
        parents,items = {},[]
        for item in plan['items']:
            item = dict(item)
            kind,action = item['kind'],item['action']
            if action=='ARCHIVE':
                db.execute(f"UPDATE {TABLES[kind]} SET active=0 WHERE id=?",(item['id'],))
            elif kind=='category':
                if action=='CREATE':
                    item['id'] = db.execute("INSERT INTO categories(name,normalized_name,active) VALUES(?,?,1)",
                                            (item['name'],item['normalized_name'])).lastrowid
                parents[item['key']] = item['id']
            elif kind=='subcategory':
                parent = item.pop('parent')
                item['category_id'] = parents[parent] if isinstance(parent,str) else parent
                if action=='CREATE':
                    item['id'] = db.execute("""INSERT INTO of_finance_subcategories(category_id,name,normalized_name)
                        VALUES(?,?,?)""",(item['category_id'],item['name'],item['normalized_name'])).lastrowid
            item.pop('normalized_name',None)
            items.append(item)
        reverse = request.get('reverse_event')
        event = audit_event(db,'TAXONOMY_BATCH',reverse or 0,'BATCH_REVERSED' if reverse else 'BATCH_CREATED',
                            actor,correlation_id,clock,{'items':items,'digest':digest,'reverse_event':reverse})
        return 'TAXONOMY_BATCH',event,{'event':event,'count':sum(item['action']!='REUSE' for item in items)}
    result,replayed = execute_financial(db,client_id=actor,operation='taxonomy_batch',key=key,
                                       payload={'request':request,'digest':digest},clock=clock,effect=effect)
    if 'event' not in result:
        recorded = batch_event(db,result['resource_id'])
        result = {'event':recorded['event'],'count':sum(item['action']!='REUSE' for item in recorded['items'])}
    return {**result,'replayed':replayed}
