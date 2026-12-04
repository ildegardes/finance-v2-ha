"""Idempotency and results shared by confirmed financial batches."""
import json
import re
from uuid import uuid4

from .idempotency import canonical_payload_hash
from .open_finance import SyncError
from .open_finance_classification import encode


def operation_key(value):
    if not isinstance(value,str) or not re.fullmatch(r'[!-~]{16,128}',value):
        raise SyncError('INVALID_IDEMPOTENCY_KEY',422)
    return value


def replay(db, operation, actor, key, body):
    prior = db.execute('''SELECT request_hash,result_json FROM finance_batch_operations
                          WHERE operation=? AND actor=? AND operation_key=?''',(operation,actor,key)).fetchone()
    if not prior:
        return None
    if prior['request_hash']!=canonical_payload_hash(body):
        raise SyncError('IDEMPOTENCY_CONFLICT',409)
    return {**json.loads(prior['result_json']),'replayed':True}


def record(db, operation, actor, key, body, stamp, items):
    id = uuid4().hex
    result = {'id':id,'operation':operation,'state':'REVERSED' if operation.endswith('_UNDO') else 'CONFIRMED',
              'count':len(items),'recorded_at':stamp}
    db.execute('INSERT INTO finance_batch_operations VALUES (?,?,?,?,?,?,?,?,?)',
               (id,operation,actor,key,canonical_payload_hash(body),body['digest'],body.get('financial_digest'),
                encode(result),stamp))
    db.executemany('INSERT INTO finance_batch_items VALUES (?,?,?,?,?)',
                   ((id,position,resource,revision,encode(event)) for position,resource,revision,event in items))
    return {**result,'replayed':False}


def result(db, body, actor, operations):
    if (not isinstance(body,dict) or body.keys()-{'id','idempotency_key','offset','limit'}
        or ('id' in body)==('idempotency_key' in body)):
        raise SyncError('PROJECTION_INVALID',422)
    offset,limit = body.get('offset',0),body.get('limit',25)
    if type(offset) is not int or not 0<=offset<=10000 or type(limit) is not int or not 1<=limit<=50:
        raise SyncError('PROJECTION_INVALID',422)
    filter_sql = 'id=?'
    if 'id' in body:
        value = body['id']
        if not isinstance(value,str) or not re.fullmatch(r'[0-9a-f]{32}',value):
            raise SyncError('PROJECTION_INVALID',422)
    else:
        value = operation_key(body['idempotency_key'])
        filter_sql = 'operation_key=? AND actor=?'
    parameters = (value,) if 'id' in body else (value,actor)
    rows = db.execute(f'''SELECT id,actor,digest,financial_digest,result_json FROM finance_batch_operations
                          WHERE {filter_sql} AND operation IN (?,?) ORDER BY rowid DESC LIMIT 2''',
                      (*parameters,*operations)).fetchall()
    if not rows:
        if 'id' in body:
            raise SyncError('RESOURCE_NOT_FOUND',404)
        return {'state':'NOT_RECORDED','items':[]}
    if len(rows)>1:
        raise SyncError('IDEMPOTENCY_CONFLICT',409)
    row = rows[0]
    recorded = json.loads(row['result_json'])
    entries = db.execute('''SELECT batch.event_json,CASE WHEN ? THEN (
            SELECT state FROM finance_projection_link_events link WHERE link.link_id=batch.resource_id
            ORDER BY revision DESC LIMIT 1) END AS link_state
        FROM finance_batch_items batch WHERE batch.batch_id=? ORDER BY batch.position LIMIT ? OFFSET ?''',
        (recorded['operation'].startswith('RECONCILIATION'),row['id'],limit+1,offset)).fetchall()
    items = [{**json.loads(entry['event_json']),**({'current_state':entry['link_state']} if entry['link_state'] else {})}
             for entry in entries[:limit]]
    return {**recorded,'actor':row['actor'],'digest':row['digest'],
            'financial_digest':row['financial_digest'],'items':items,
            'next_offset':offset+limit if len(entries)>limit else None}
