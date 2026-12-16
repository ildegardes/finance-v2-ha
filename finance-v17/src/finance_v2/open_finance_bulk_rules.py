"""Explicit, revision-bound batch management of prospective rules."""
from collections import Counter
from contextlib import closing
from decimal import Decimal
from hashlib import sha256
import json

from . import finance_batch_audit as audit
from .open_finance import OpenFinanceService, SyncError
from .open_finance_adjusted_sources import PROJECTION_SECONDS
from .open_finance_bulk import _movements
from .open_finance_classification import COMMERCIAL_CONDITIONS, encode, matches, native, normalize, rule_precedence
from .open_finance_classification_admin import ClassificationAdmin, MAX_REVISIONS, MAX_RULES
from .open_finance_query import read_view
from .open_finance_reconciliation import fields, invalid

OPERATIONS = ('RULES','RULES_UNDO')
MAX_BATCH = 50
VERSION = 'FINANCE-BULK-CLASSIFICATION-RULES/1'


def _definition(rule):
    return {key:value for key,value in rule.items() if key not in ('binding','revision','archived')}


def _proven_overlap(first,second):
    if 'aliases' in first or 'aliases' in second:
        def conditions_for(rule):
            base = {key:value for key,value in rule.items() if key!='aliases'}
            return [base,*({**base,'description':alias} for alias in rule.get('aliases',()))]
        return any(_proven_overlap(left,right) for left in conditions_for(first) for right in conditions_for(second))
    common = ('connection_id','account_id','product','direction','category','operation','currency','connector_id',
              *COMMERCIAL_CONDITIONS)
    if any(key in first and key in second and first[key]!=second[key] for key in common):
        return False
    if first.get('counterparty') and second.get('counterparty') and normalize(first['counterparty'])!=normalize(second['counterparty']):
        return False
    if any('min_amount' in left and 'max_amount' in right
           and Decimal(left['min_amount'])>Decimal(right['max_amount'])
           for left,right in ((first,second),(second,first))):
        return False
    if first.get('optional_prefix')!=second.get('optional_prefix'):
        return False
    modes = (first['match'],second['match'])
    if 'original' in modes:
        return False
    texts = (normalize(first['description']),normalize(second['description']))
    if modes[0]==modes[1] and texts[0]==texts[1]:
        return True

    def accepts(mode,expected,text):
        if mode=='exact':
            return expected==text
        if mode=='prefix':
            return expected==text or text.startswith(expected+' ')
        if mode=='literal_prefix':
            return text.startswith(expected)
        return False

    return ('exact' in modes or all(mode in ('prefix','literal_prefix') for mode in modes)) and any(
        accepts(modes[0],texts[0],text) and accepts(modes[1],texts[1],text) for text in texts)


def _undo_requests(db, request, actor):
    fields(request,('id',))
    batch = db.execute("SELECT id FROM finance_batch_operations WHERE id=? AND operation='RULES' AND actor=?",
                       (request['id'],actor)).fetchone()
    if batch is None:
        invalid('RESOURCE_NOT_FOUND',404)
    operations = []
    for row in db.execute('SELECT event_json FROM finance_batch_items WHERE batch_id=? ORDER BY position',(batch['id'],)):
        info = json.loads(row[0])
        proposed = info['previous'] if info['previous'] else {**info['rule'],'enabled':False}
        operations.append({'id':info['id'],'revision':info['revision'],'rule':_definition(proposed)})
    return operations


def _plan(db, admin, request, undo, actor=None):
    if undo:
        entries = _undo_requests(db,request,actor)
    else:
        fields(request,('rules',))
        entries = request['rules']
    if not isinstance(entries,list) or not 1<=len(entries)<=MAX_BATCH:
        invalid('CLASSIFICATION_LIMIT')
    active = {row['id']:{**json.loads(row['definition_json']),'id':row['id'],'revision':row['revision']}
              for row in db.execute("""SELECT r.id,r.revision,v.definition_json FROM of_classification_rules r
                   JOIN of_classification_rule_revisions v ON v.rule_id=r.id AND v.revision=r.revision
                   WHERE r.id NOT LIKE 'native:%' ORDER BY r.id""")}
    existing = dict(active)
    changes,findings = [],[]
    identifiers = set()
    for index,entry in enumerate(entries):
        canonical = sha256(encode([request,index]).encode()).hexdigest()[:32]
        try:
            id,prior_revision,rule,previous = admin.validate_rule(db,entry,generated_id=canonical)
            if id.startswith('native:') or rule.get('prospective',True) is not True or rule.get('archived'):
                invalid('CLASSIFICATION_INVALID')
        except SyncError as error:
            findings.append({'position':index,'state':'REJECTED','reason':error.code})
            continue
        if id in identifiers:
            findings.append({'position':index,'state':'REJECTED','reason':'RULE_SELECTED_TWICE'})
            continue
        identifiers.add(id)
        existing.pop(id,None)
        identical = [other for other,old in existing.items() if old['enabled'] and rule['enabled']
                     and old['conditions']==rule['conditions'] and old['result']==rule['result']]
        conflicting = [other for other,old in existing.items() if old['enabled'] and rule['enabled']
                       and old['priority']==rule['priority'] and old['conditions']==rule['conditions']
                       and old['result']!=rule['result']]
        if conflicting or identical:
            findings.append({'position':index,'state':'REJECTED','reason':'RULE_CONFLICT' if conflicting else 'RULE_DUPLICATE',
                             'related':conflicting or identical})
            continue
        unchanged = previous is not None and _definition(previous)==_definition(rule)
        existing[id] = rule
        findings.append({'position':index,'id':id,'revision':prior_revision+1,'state':'UNCHANGED' if unchanged else 'ELIGIBLE',
                         'rule':_definition(rule),'observed':{},'native_patterns':[]})
        if not unchanged:
            changes.append((index,entry,id,rule,previous))
    revisions = db.execute('SELECT count(*) FROM of_classification_rule_revisions').fetchone()[0]
    total_rules = db.execute('SELECT count(*) FROM of_classification_rules').fetchone()[0]
    if (total_rules+sum(prior is None for *_,prior in changes)>MAX_RULES
        or revisions+len(changes)>MAX_REVISIONS):
        invalid('CLASSIFICATION_LIMIT',409)
    connection_ids = {rule['conditions']['connection_id'] for _,_,_,rule,_ in changes}
    evidence = sha256()
    for connection in sorted(connection_ids):
        classifier,movements = _movements(db,admin.service.settings,{'connection_id':connection})
        for index,entry,id,rule,previous in changes:
            if rule['conditions']['connection_id']!=connection:
                continue
            finding = findings[index]
            shadowed,competing,natives = set(),set(),set()
            condition = rule['conditions']
            term = normalize(condition['description'])
            possible = [(other,old,normalize(old['conditions']['description'])) for other,old in existing.items()
                        if other!=id and old['enabled'] and old['conditions']['connection_id']==connection]
            potential = {other for other,old,_ in possible if rule['enabled'] and old['result']!=rule['result']
                         and rule_precedence(old)==rule_precedence(rule) and _proven_overlap(condition,old['conditions'])}
            observed = Counter()
            for movement in movements:
                facts = movement.facts
                if facts.status not in ('POSTED','PENDING') or not matches(condition,facts,term):
                    continue
                observed[facts.status]+=1
                observed['protected']+=movement.protected
                baseline = native(facts,classifier.normalize_text,operational=True)
                if baseline and baseline['nature']!=rule['result']['nature']:
                    natives.add(baseline['rule_id'])
                for other,old,normalized in possible:
                    if matches(old['conditions'],facts,normalized):
                        if rule_precedence(old)>rule_precedence(rule):
                            shadowed.add(other)
                        elif rule_precedence(old)==rule_precedence(rule) and old['result']!=rule['result']:
                            competing.add(other)
                evidence.update(encode([index,facts.key,movement.fingerprint,movement.protected]).encode())
            finding.update(observed=dict(observed),native_patterns=sorted(natives),shadowed_by=sorted(shadowed),
                           potential_overlaps=sorted(potential),
                           overlaps=sorted(competing))
            if competing and not undo:
                finding.update(state='REJECTED',reason='OBSERVED_RULE_CONFLICT')
            elif potential and not undo:
                finding.update(state='REJECTED',reason='PROSPECTIVE_RULE_OVERLAP')
    cutoff = db.execute('SELECT coalesce(max(sequence),0) FROM of_classification_import_order').fetchone()[0]
    digest = sha256(encode([VERSION,request,cutoff,active,findings,evidence.hexdigest()]).encode()).hexdigest()
    states = Counter(item['state'] for item in findings)
    return {'contract':VERSION,'digest':digest,'counts':dict(states),'items':findings,
            'confirmable':bool(changes) and not states['REJECTED'],'prospective_after_run':cutoff},changes


def preview(app, request, undo=False, actor=None):
    admin = ClassificationAdmin(OpenFinanceService(app.settings,app.clock))
    with closing(app.db()) as db, read_view(db,seconds=PROJECTION_SECONDS):
        return _plan(db,admin,request,undo,actor)[0]


def confirm(app, body, actor, undo=False):
    fields(body,('request','digest','confirmed','idempotency_key'))
    if body['confirmed'] is not True:
        invalid('CLASSIFICATION_CONFIRMATION_REQUIRED')
    key,operation = audit.operation_key(body['idempotency_key']),OPERATIONS[undo]
    service = OpenFinanceService(app.settings,app.clock)
    admin = ClassificationAdmin(service)
    with closing(app.db()) as db:
        version = db.execute('PRAGMA data_version').fetchone()[0]
        with read_view(db,seconds=PROJECTION_SECONDS):
            prior = audit.replay(db,operation,actor,key,body)
            if prior:
                return prior
            result,changes = _plan(db,admin,body['request'],undo,actor)
            if body['digest']!=result['digest']:
                invalid('CLASSIFICATION_STALE',409)
            if not result['confirmable']:
                invalid('CLASSIFICATION_BATCH_REJECTED',409)
        db.execute('PRAGMA query_only=OFF')
        with service._write(db):
            prior = audit.replay(db,operation,actor,key,body)
            if prior:
                return prior
            if db.execute('PRAGMA data_version').fetchone()[0]!=version:
                invalid('CLASSIFICATION_STALE',409)
            stamp = service._time()[1]
            items = []
            for index,entry,id,rule,previous in changes:
                saved = admin.save_rule(db,entry,actor,stamp,generated_id=id)
                event = {**saved,'position':index,'rule':_definition(rule),
                         'previous':_definition(previous) if previous else None}
                items.append((index,id,saved['revision'],event))
            return audit.record(db,operation,actor,key,body,stamp,items)
