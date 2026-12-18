"""Read-only Sankey representation of the existing adjusted financial projection."""
from collections import Counter, defaultdict
from dataclasses import replace
from decimal import Decimal, localcontext
from hashlib import sha256
import json
import re

from .finance_sankey_graph import CONTRACT, conserved, edge, financial_graph, node, ratio
from .open_finance_adjusted import EFFECTIVE, Filters, Totals, _traced, report
from .open_finance_adjusted_facts import build
from .open_finance_adjusted_sources import PROJECTION_SECONDS, ZERO, load_snapshot, decimal_text
from .open_finance_query import read_view
from .open_finance_reconciliation import invalid, snapshot_token

VIEWS = ('economic', 'cash', 'categories', 'details', 'comparison', 'quality')
ORDERS = ('date_desc', 'date_asc', 'amount_desc', 'amount_asc', 'description_asc')
OPTIONS = {'mode', 'a_start', 'a_end', 'selection', 'child', 'expanded', 'order', 'search',
           'classification', 'reconciliation', 'reason', 'expected_snapshot'}
METRICS = ('effective_income', 'net_consumption', 'saving_capacity', 'adjusted_incoming',
           'adjusted_outgoing', 'available_result')


def identity(*parts):
    return sha256(json.dumps(parts, ensure_ascii=False).encode()).hexdigest()


def category_key(source):
    return identity('category', source.category_id if source.category_id is not None else source.category)


def child_key(source):
    return identity('subcategory', category_key(source),
                    source.subcategory_id if source.subcategory_id is not None else source.subcategory)


def validate(query):
    options = {}
    for key in OPTIONS & query.keys():
        values = query[key]
        if len(values) != 1 or not values[0] or len(values[0]) > 160 or not values[0].isprintable():
            invalid()
        options[key] = values[0]
    mode = options.get('mode', 'economic')
    if (mode not in VIEWS or options.get('order', 'date_desc') not in ORDERS or
        options.get('expanded', '0') not in ('0', '1') or
        options.get('reconciliation', 'all') not in ('all', 'CONFIRMED', 'UNLINKED')):
        invalid()
    for key in ('selection', 'child', 'expected_snapshot'):
        if key in options and not re.fullmatch(r'[0-9a-f]{64}', options[key]):
            invalid()
    canonical = {key: value for key, value in query.items() if key not in OPTIONS}
    if {'view', 'snapshot', 'diagnostics'} & canonical.keys():
        invalid()
    canonical['view'] = ['cards']
    filters = Filters.from_query(canonical)
    if filters.conditions['currency'] == 'all':
        invalid('SANKEY_SINGLE_CURRENCY_REQUIRED')
    first = None
    if mode == 'comparison':
        first = Filters.from_query({**canonical, 'start': [options.get('a_start', '')],
                                    'end': [options.get('a_end', '')]})
    return mode, options, filters, first


def visible_facts(facts, filters, today):
    return [fact for fact in facts if fact.source.date <= today and filters.matches(fact.source, fact.group)]


def summarize(facts, key, label, identifier):
    records = {}
    for fact in facts:
        source = fact.source
        bucket = records.setdefault(key(source), [None, ZERO, 0, set()])
        if label(source):
            bucket[3].add(label(source))
        bucket[0] = identifier(source)
        bucket[1] += fact.amount
        bucket[2] += 1
    return sorted(
        ((key, sorted(names)[0] if names else None, tax_id, amount, count)
         for key, (tax_id, amount, count, names) in records.items()),
        key=lambda item: (-item[3], item[0]),
    )


def categories(facts, currency, consumption, options, *, contextual=False):
    raw = summarize(facts, category_key, lambda s: s.category, lambda s: s.category_id)
    nodes = [node('consumption', consumption, currency, 'junction', 0, tone='income',
                  count=len(facts), selection={'group': 'consumption'})]
    links = []
    branches = []
    selected = options.get('selection') or next((item[0] for item in raw), None)
    if contextual:
        visible = [item for item in raw if item[0] == selected]
    else:
        visible = raw if options.get('expanded') == '1' else raw[:7]
    if selected and all(selected != item[0] for item in visible):
        visible += [item for item in raw if item[0] == selected]
    rendered = {item[0] for item in visible}
    others = [item for item in raw if item[0] not in rendered]
    if others:
        visible += [('others', 'Demais categorias', None, sum((item[3] for item in others), ZERO),
                     sum(item[4] for item in others))]
    for key, label, tax_id, amount, count in visible:
        selection = {'group': 'consumption', 'selection': key} if key != 'others' else None
        active = key == selected
        nodes.append(node(key, amount, currency, 'junction' if active else 'sink', 1,
                          label=label or 'Sem categoria', denominator='net_consumption', base=consumption,
                          count=count, selection=selection, category_id=tax_id,
                          tone='consumption' if active else 'income'))
        if amount:
            links.append(edge('consumption', key, abs(amount), 'category' if amount > ZERO else 'category_credit', amount))
        if active:
            members = [fact for fact in facts if category_key(fact.source) == key]
            for child, name, child_id, subtotal, child_count in summarize(
                    members, child_key, lambda s: s.subcategory, lambda s: s.subcategory_id):
                item = node(child, subtotal, currency, 'sink', 2, label=name or 'Sem subcategoria',
                            tone='consumption', denominator='category', base=amount, count=child_count,
                            selection={**selection, 'child': child}, category_id=tax_id, subcategory_id=child_id)
                nodes.append(item)
                branches.append(item)
                if subtotal:
                    links.append(edge(key, child, abs(subtotal), 'subcategory' if subtotal > ZERO else 'subcategory_credit', subtotal))
    nodes[0]['kind'] = 'source'
    reason = None
    if any(item[3] < ZERO for item in raw) or any(item['amount'].startswith('-') for item in branches):
        reason = 'CATEGORY_CREDIT_REQUIRES_TABLE'
    elif len(nodes) > 70:
        reason = 'TOO_MANY_CATEGORIES_FOR_DIAGRAM'
    elif not conserved(nodes, links):
        reason = 'CANONICAL_TOTALS_DO_NOT_CONSERVE'
    return {'nodes': nodes, 'edges': [] if reason else links, 'fallback_reason': reason, 'selected': selected,
            'has_others': bool(others), 'category_count': len(raw)}


def expand_consumption(graph, hierarchy):
    if graph['fallback_reason'] or hierarchy['fallback_reason'] or not graph['edges']:
        return
    # Keep the economic view concise while reconciling all represented consumption.
    groups = [item for item in hierarchy['nodes'] if item['column'] == 1]
    if not groups or not any(link['target'] == 'consumption' for link in graph['edges']):
        return
    terminal = next(item for item in graph['nodes'] if item['id'] == 'consumption')
    groups = [dict(item, kind='sink', column=3, tone='consumption') for item in groups]
    visible, remainder = groups[:4], groups[4:]
    if remainder:
        amount = sum((Decimal(item['amount']) for item in remainder), ZERO)
        visible.append(node('others', amount, terminal['currency'], 'sink', 3, label='Demais categorias',
                            count=sum(item['count'] for item in remainder), tone='consumption',
                            denominator='net_consumption', base=Decimal(terminal['amount'])))
    edges = [edge('consumption', item['id'], Decimal(item['amount']), 'category')
             for item in visible if Decimal(item['amount']) > ZERO]
    candidate = [dict(item, kind='junction') if item is terminal else item for item in graph['nodes']] + visible
    if conserved(candidate, graph['edges'] + edges):
        graph.update(nodes=candidate, edges=graph['edges'] + edges)


def revenue_hierarchy(included, totals):
    members = defaultdict(list)
    for fact in included:
        if fact.group in EFFECTIVE:
            members[fact.group].append(fact)
    return {group: {
        'amount': totals['by_group'][group],
        'categories': [
            {'id': key, 'label': label or 'Sem categoria', 'category_id': tax_id,
             'amount': decimal_text(amount), 'count': count, 'selection': {'group': group, 'selection': key}}
            for key, label, tax_id, amount, count in summarize(
                members[group], category_key, lambda source: source.category, lambda source: source.category_id)
        ],
    } for group in EFFECTIVE}


def current_view(snapshot, prepared, filters, mode, options):
    facts, issues, *_ = prepared
    currency = filters.conditions['currency']
    is_quality = mode == 'quality'
    context = filters
    if mode == 'details':
        context = replace(filters, conditions={key: value for key, value in filters.conditions.items()
                                              if key != 'group'})
    source = report(snapshot, replace(context, diagnostics=is_quality),
                    include_detail=is_quality, prepared=prepared)
    totals = source['currencies'].get(currency) or Totals().public()
    scoped = visible_facts(facts, context, snapshot.today)
    included = [fact for fact in scoped if fact.disposition == 'included']
    consumption = [fact for fact in included if fact.group == 'consumption']
    tally = Counter(fact.group for fact in included)
    coverage = source['coverage']
    output = {'period': {'start': filters.start, 'end': filters.end, 'as_of': snapshot.today},
              'currency': currency, 'totals': totals,
              'coverage': {key: coverage[key] for key in ('state', 'collection_counts', 'period_completeness_established')},
              'count': len(scoped), 'quality': {key: source['quality'][key] for key in ('count', 'by_reason', 'stale_link_count')}}
    if mode in ('economic', 'comparison', 'cash', 'details'):
        output['revenue_hierarchy'] = revenue_hierarchy(included, totals)
        output['calculations'] = {
            'effective_income': {'terms': list(EFFECTIVE), 'operation': 'addition'},
            'saving_capacity': {'terms': ['effective_income', 'net_consumption'], 'operation': 'subtraction'},
            'available_result': {'terms': ['adjusted_incoming', 'adjusted_outgoing'], 'operation': 'subtraction'},
        }
    if mode in ('economic', 'comparison', 'cash'):
        output['graph'] = financial_graph(currency, totals, tally, 'cash' if mode == 'cash' else 'economic')
    if mode in ('economic', 'categories', 'details', 'comparison'):
        hierarchy = categories(consumption, currency, Decimal(totals['net_consumption']), options,
                               contextual=mode == 'details' and bool(options.get('selection')))
        if mode in ('economic', 'comparison'):
            expand_consumption(output['graph'], hierarchy)
        if mode != 'comparison':
            output['hierarchy'] = hierarchy
    if mode == 'details':
        output['details'] = detail_view(snapshot, visible_facts(scoped, filters, snapshot.today), issues, filters, options)
    for key in ('graph', 'hierarchy'):
        if key in output:
            for item in output[key]['nodes']:
                item['coverage_state'] = coverage['state']
    if is_quality:
        diagnostic = source['diagnostics']
        output['quality'].update(invariants=diagnostic['invariants'], bridge=diagnostic['bridge'].get(currency),
                                 invoice_coverage=diagnostic['coverage']['summary'],
                                 payment_counts=diagnostic['payments']['counts'],
                                 classifications=dict(Counter(fact.source.classification.get('state') or 'UNAVAILABLE' for fact in scoped)),
                                 purposes=dict(Counter(
                                     str(fact.source.classification.get('purpose_resolution', {}).get('state') or 'UNAVAILABLE')
                                     if isinstance(fact.source.classification.get('purpose_resolution'), dict) else
                                     str(fact.source.classification.get('purpose_resolution') or 'UNAVAILABLE')
                                     for fact in scoped)),
                                 reconciliation=dict(Counter('CONFIRMED' if fact.link else 'UNLINKED' for fact in scoped)))
    return output, consumption


def competence_range(dates):
    dates = [value for value in dates if value]
    return {'start': min(dates), 'end': max(dates)} if dates else None


def detail_view(snapshot, facts, issues, filters, options):
    selection, child, reason = (options.get(name) for name in ('selection', 'child', 'reason'))
    matching_references = {s.ref for s, code, _ in issues if code == reason and filters.matches(s, unknown=True)
                           and (s.date is None or s.date <= snapshot.today)} if reason else None
    if reason:
        # Diagnosis counts occurrences. The list preserves occurrences even when there is no canonical fact.
        matches = [s for s, code, _ in issues if code == reason and s.ref in matching_references]
        matches.sort(key=lambda s: (s.date or '', s.ref), reverse=True)
        start = (filters.page - 1) * filters.page_size
        page = matches[start:start + filters.page_size]
        rows = [{'id': identity(s.ref, reason, start + index), 'description': s.description, 'nature': s.nature,
                 'amount': None, 'source_date': s.original_date, 'appropriation_date': s.date,
                 'currency': s.currency, 'institution': s.institution, 'reason': reason, 'sources': [list(s.ref)]}
                for index, s in enumerate(page)]
        return {'items': rows, 'total': len(matches), 'selection_total': None, 'page_total': None,
                'competence_range': competence_range(item.date for item in matches),
                'page': filters.page, 'page_size': filters.page_size, 'has_more': start + len(page) < len(matches)}
    state, reconciliation = options.get('classification'), options.get('reconciliation', 'all')
    search = options.get('search', '').casefold()
    matching = [fact for fact in facts
                if (filters.disposition == 'all' or fact.disposition == filters.disposition)
                and (not selection or selection == category_key(fact.source))
                and (not child or child == child_key(fact.source))
                and (not state or state == fact.source.classification.get('state'))
                and (reconciliation == 'all' or (reconciliation == 'CONFIRMED') == bool(fact.link))
                and (not search or search in (fact.source.description or '').casefold())]
    order = options.get('order', 'date_desc')
    def sort_key(fact):
        source = fact.source
        key = (fact.amount if order.startswith('amount') else (source.description or '').casefold()
               if order.startswith('description') else source.date)
        return key, source.ref, fact.rule
    matching.sort(key=sort_key, reverse=order.endswith('_desc'))
    start = (filters.page - 1) * filters.page_size
    page = matching[start:start + filters.page_size]
    rows = []
    for fact in page:
        data = _traced(fact, snapshot)
        source = fact.source
        account = source.card or source.account
        row = {key: data[key] for key in ('id', 'source_date', 'appropriation_date', 'invoice_due_date', 'amount',
               'currency', 'group', 'nature', 'category', 'category_id', 'subcategory', 'subcategory_id', 'institution', 'original_amount',
               'reconciliation', 'disposition', 'reason', 'rule', 'sources', 'link_id')}
        row.update(description=source.description, account_label=('•••' + account[-4:]) if account else None,
                   classification_state=source.classification.get('state'),
                   classification_origin=source.classification.get('origin'),
                   classification_review=source.classification.get('review'),
                   purpose=source.classification.get('purpose_resolution'))
        rows.append(row)
    return {'items': rows, 'total': len(matching), 'page': filters.page, 'page_size': filters.page_size,
            'competence_range': competence_range(fact.source.date for fact in matching),
            'has_more': start + len(page) < len(matching),
            'selection_total': decimal_text(sum((fact.amount for fact in matching), ZERO)),
            'page_total': decimal_text(sum((fact.amount for fact in page), ZERO))}


def compare(first, second, before, after):
    deltas = {}
    for key in METRICS:
        old, new = (Decimal(period['totals'][key]) for period in (first, second))
        deltas[key] = {'absolute': decimal_text(new-old), 'relative': ratio(new-old, abs(old))}
    rates = [item['totals']['saving_rate']['value'] for item in (first, second)]
    deltas['saving_rate'] = {'percentage_points': decimal_text((Decimal(rates[1])-Decimal(rates[0]))*100)
                             if all(value is not None for value in rates) else None}
    books = [{key: (label, amount) for key, label, _, amount, _ in summarize(
        facts, category_key, lambda s: s.category, lambda s: s.category_id)} for facts in (before, after)]
    changes = []
    for key in books[0].keys() | books[1].keys():
        old_label, old = books[0].get(key, (None, ZERO))
        label, new = books[1].get(key, (None, ZERO))
        changes.append((new-old, key, label or old_label or 'Sem categoria', new, old))
    ranking = [{'id': key, 'label': label, 'absolute': decimal_text(delta), 'first': decimal_text(old),
                'second': decimal_text(new), 'relative': ratio(delta, abs(old))}
               for delta, key, label, new, old in sorted(changes, key=lambda row: (-row[0], row[1])) if delta]
    return {'first': first, 'deltas': deltas, 'increases': [row for row in ranking if not row['absolute'].startswith('-')][:10],
            'decreases': [row for row in reversed(ranking) if row['absolute'].startswith('-')][:10]}


def query_sankey(db, settings, query, today):
    mode, options, filters, first = validate(query)
    with read_view(db, seconds=PROJECTION_SECONDS) as deadline, localcontext() as context:
        context.prec = 96
        snapshot = load_snapshot(db, settings, today, deadline)
        token = snapshot_token(snapshot)
        if options.get('expected_snapshot', token) != token:
            invalid('PROJECTION_STALE', 409)
        prepared = build(snapshot, diagnose=mode == 'quality')
        result, selected = current_view(snapshot, prepared, filters, mode, options)
        if first:
            baseline, before = current_view(snapshot, prepared, first, 'comparison', options)
            result['comparison'] = compare(baseline, result, before, selected)
        snapshot.guard()
        return {'contract': CONTRACT, 'source_contract': 'FINANCE-ADJUSTED/1', 'mode': mode,
                'snapshot': token, 'basis': 'APPROPRIATION',
                'filters': {**filters.conditions, 'history': filters.history}, **result}
