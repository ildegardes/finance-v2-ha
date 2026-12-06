"""Explain adjusted facts and report invoice evidence without changing appropriation."""
from collections import Counter, defaultdict
from dataclasses import replace
from decimal import Decimal

from .open_finance_adjusted_facts import _card_value, _quality, _synthetic
from .open_finance_adjusted_sources import ZERO, decimal_text
from .open_finance_classification import money

SAMPLE_LIMIT = 100


def _ratio(count, total):
    return decimal_text(Decimal(count)/Decimal(total)) if total else None


def _sum_by_reference(facts, references):
    result = defaultdict(lambda:defaultdict(lambda:ZERO))
    for fact in facts:
        if fact.source.ref in references:
            result[fact.source.ref][fact.disposition] += fact.amount
            if fact.rule=='EXTERNAL_CARD_ESTIMATED_CONSUMPTION':
                result[fact.source.ref]['estimated'] += fact.amount
    return result


def _scope(filters):
    # Coverage describes invoices and payments as observed, independently of category drill-down.
    keys = {'currency','institution','account_id','card_id','connection_id'}
    return replace(filters,conditions={k:v for k,v in filters.conditions.items() if k in keys})


def _payments(snapshot, scope, facts, links):
    allocations = defaultdict(list)
    for link in links:
        if link['kind']=='BILL_PAYMENT':
            allocations[tuple(link['left'])].append(link)
    payments = []
    selected = []
    scenarios = defaultdict(lambda:[ZERO,ZERO,ZERO,0])
    by_bill = defaultdict(list)
    for source in snapshot.sources.values():
        if source.ref[0]=='LOCAL_INVOICE_PAYMENT' and source.bill in snapshot.bills and source.valid and not source.reversed_on:
            by_bill[source.bill].append((source,{'amount':decimal_text(source.amount)}))
        if not source.is_bank or source.direction!='outgoing' or (source.nature!='CARD_PAYMENT' and source.ref not in allocations):
            continue
        accepted = allocations.get(source.ref,[])
        for allocation in accepted:
            by_bill[tuple(allocation['right'])].append((source,allocation))
        if scope.matches(source,unknown=True):
            selected.append((source,accepted))
    amounts = _sum_by_reference(facts,{source.ref for source,_ in selected})
    for source,accepted in selected:
        linked = sum((money(link['amount']) for link in accepted),ZERO)
        applied = amounts[source.ref]
        unresolved = source.amount-linked if source.amount is not None else None
        if source.amount is None or not source.valid or source.date>snapshot.today:
            status = 'UNDETERMINED'
        elif not accepted:
            status = 'UNLINKED'
        elif unresolved>0:
            status = 'PARTIAL_LINK'
        else:
            status = 'LINKED'
        payments.append({'reference':list(source.ref),'connection_id':source.connection,'institution':source.institution,
                         'account_id':source.account,'source_date':source.original_date,'currency':source.currency,
                         'amount':decimal_text(source.amount),'status':status,'linked_amount':decimal_text(linked) if source.amount is not None else None,
                         'unlinked_amount':decimal_text(unresolved),'suppressed':decimal_text(applied['suppressed']) if source.amount is not None else None,
                         'included_as_pending':decimal_text(applied['included']-applied['estimated']) if source.amount is not None else None,
                         'estimated_consumption':decimal_text(applied['estimated']) if source.amount is not None else None,
                         'excluded':decimal_text(applied['excluded']) if source.amount is not None else None,
                         'links':[{'id':link['link_id'],'bill':link['right'],'allocation':link['amount']} for link in accepted]})
        if status in ('UNLINKED','PARTIAL_LINK') and unresolved>0 and source.currency:
            totals = scenarios[source.currency]
            totals[0] += unresolved
            represented = max(ZERO,linked-applied['suppressed'])
            pending = min(unresolved,max(ZERO,applied['included']-represented))
            totals[1] += pending
            totals[2] += unresolved-pending
            totals[3] += 1
    return payments,by_bill,{currency:{'count':n,'inclusion_total':decimal_text(full),'exclusion_total':'0',
                                      'separate_undetermined_total':decimal_text(full),
                                      'current_provisional':decimal_text(pending),'current_outside_adjusted':decimal_text(outside),
                                      'verified_association':'EVIDENCE_REQUIRED'}
                             for currency,(full,pending,outside,n) in sorted(scenarios.items())}


def _bill_scope(bill, scope, linked):
    invoice = replace(_synthetic(bill,'DIAGNOSTIC',None),account=bill.card)
    if scope.matches(invoice,unknown=True):
        return True
    # A bank-account filter can find invoices paid by that account, even across institutions.
    if 'account_id' not in scope.conditions or 'card_id' in scope.conditions:
        return False
    for payment,_ in linked:
        if scope.matches(replace(payment,date=bill.date),unknown=True):
            return True
    return False


def _invoice_rows(snapshot, scope, clinic, by_bill):
    source_rows = defaultdict(list)
    for source in snapshot.sources.values():
        if source.bill is not None and source.nature!='CARD_PAYMENT':
            source_rows[source.bill].append(source)
    evidence = {(row['connection_id'],row['resource'],row['account_id']):row['state'] for row in snapshot.coverage}
    rows = []
    for ref,bill in snapshot.bills.items():
        linked = by_bill.get(ref,[])
        if not _bill_scope(bill,scope,linked):
            continue
        members = source_rows[ref]
        values = clinic[ref]
        known = sum(1 for s in members if _quality(s) is None and s.currency==bill.currency and _card_value(s) is not None)
        uncertain = sum(s.classification.get('state')!='CLASSIFIED' for s in members)
        currency_issues = sum(s.currency!=bill.currency for s in members)
        time_issues = sum(s.original_date is None or bill.date is None or s.original_date>bill.date for s in members)
        basis = values['eligible_basis']
        basis_name = 'ATTESTED_NET' if basis is not None else 'OFFICIAL_TOTAL' if ref[0]=='LOCAL_INVOICE' else 'OBSERVED_TOTAL_ONLY'
        comparator = basis if basis is not None else bill.total
        observed = values['net_observed'] if known else None
        complete = known==len(members) and not currency_issues and not time_issues and not uncertain and not values['ambiguous']
        confirmed_net = basis_name in ('ATTESTED_NET','OFFICIAL_TOTAL')
        delta = comparator-observed if comparator is not None and observed is not None else None
        if not members:
            coverage_state = 'NO_DETAIL'
        elif not known or comparator is None:
            coverage_state = 'INDETERMINATE'
        elif delta<ZERO:
            coverage_state = 'DIVERGENT'
        elif delta==ZERO and complete:
            coverage_state = 'FULL' if confirmed_net else 'BALANCED_UNVERIFIED'
        else:
            coverage_state = 'PARTIAL'
        payment_count = len(linked)
        linked_total = sum((money(link['amount']) for _,link in linked),ZERO)
        rows.append({'reference':list(ref),'connection_id':bill.connection,'institution':bill.institution,
                     'card_id':bill.card,'account_id':bill.card,'due_date':bill.date,'currency':bill.currency,
                     'state':coverage_state,'basis':basis_name,'observed_bill_total':decimal_text(bill.total),
                     'eligible_basis':decimal_text(comparator) if confirmed_net else None,
                     'detailed_value':decimal_text(observed),'observed_difference':decimal_text(delta),
                     'residual':decimal_text(values['residual']),
                     'records_observed':len(members),'records_quantified':known,
                     'currency_issues':currency_issues,'temporal_issues':time_issues,'undetermined_classifications':uncertain,
                     'payment_link_count':payment_count,'linked_payment_total':decimal_text(linked_total) if payment_count else None,
                     'transaction_collection':evidence.get((bill.connection,'transactions',bill.card),'UNPROVEN'),
                     'invoice_collection':evidence.get((bill.connection,'bills',bill.card),'UNPROVEN')})
    return sorted(rows,key=lambda row:(row['due_date'] or '',tuple(row['reference'])),reverse=True)


def _metrics(rows):
    state = Counter(row['state'] for row in rows)
    observed = sum(row['records_observed'] for row in rows)
    quantified = sum(row['records_quantified'] for row in rows)
    value = defaultdict(lambda:[ZERO,ZERO,0,0])
    for row in rows:
        if not row['currency']:
            continue
        data = value[row['currency']]
        basis = money(row['eligible_basis'])
        measured = money(row['detailed_value'])
        if basis is None or measured is None or basis<=ZERO or row['currency_issues'] or row['temporal_issues']:
            data[3] += 1
            continue
        data[0] += basis
        data[1] += measured
        data[2] += 1
    return {'invoice_count':len(rows),'states':dict(state),'without_payment_link':sum(not row['payment_link_count'] for row in rows),
            'currency_issues':sum(row['currency_issues'] for row in rows),'temporal_issues':sum(row['temporal_issues'] for row in rows),
            'undetermined_classifications':sum(row['undetermined_classifications'] for row in rows),
            'records_observed':observed,'records_quantified':quantified,
            'quantified_record_ratio':_ratio(quantified,observed),'fully_detailed_invoice_ratio':_ratio(state['FULL'],len(rows)),
            'financial_coverage':{currency:{'eligible_total':decimal_text(basis) if n else None,
                                            'detailed_total':decimal_text(detail) if n else None,
                                            'detailed_ratio':_ratio(detail,basis) if n else None,
                                            'comparable_invoices':n,'invoices_without_comparable_value':missing}
                                  for currency,(basis,detail,n,missing) in sorted(value.items())}}


def _dimensions(rows):
    groups = defaultdict(list)
    for row in rows:
        day = row['due_date'] or ''
        for dimension,key in (('institution',(row['connection_id'],row['institution'])),
                              ('card',(row['connection_id'],row['card_id'])),
                              ('account',(row['connection_id'],row['account_id'])),
                              ('month',(day[:7] or None,)),('year',(day[:4] or None,))):
            groups[(dimension,key)].append(row)
    result = defaultdict(list)
    for (dimension,key),members in groups.items():
        result[dimension].append({'key':key,**_metrics(members)})
    return dict(result)


def _bridge(gross_sources, visible, facts, issues, totals):
    raw_by_ref = {source.ref:source for source in gross_sources}
    reasons = {source.ref:reason for source,reason,_ in issues}
    any_facts = {fact.source.ref for fact in facts}
    remaining = {source.ref:source.amount for source in gross_sources}
    changes = defaultdict(lambda:ZERO)
    counts = Counter()
    def component(currency,direction,code,amount):
        if amount:
            key = (currency,direction,code)
            changes[key] += amount
            counts[key] += 1
    for fact in visible:
        s = fact.source
        raw = raw_by_ref.get(s.ref)
        shared = min(remaining[s.ref],fact.amount) if raw and raw.currency==s.currency and raw.direction==s.direction and fact.amount>0 else ZERO
        if shared:
            remaining[s.ref] -= shared
        if fact.disposition=='included':
            component(s.currency,s.direction,fact.rule,fact.amount-shared)
        elif shared:
            component(s.currency,s.direction,'BANK_EXCLUDED' if fact.disposition=='excluded' else 'BANK_SUPPRESSED',-shared)
    for ref,leftover in remaining.items():
        source = raw_by_ref[ref]
        code = reasons.get(ref) or ('BANK_SCOPE_OR_DATE_DIFFERENCE' if ref in any_facts else None)
        if code:
            component(source.currency,source.direction,code,-leftover)
    results = {}
    for currency in totals:
        values = totals[currency]
        directions = {}
        for direction in ('incoming','outgoing'):
            bank = money(values['bank_gross'][direction])
            adjusted = money(values['adjusted_'+direction])
            rows = [{'code':code,'amount':decimal_text(amount),'count':counts[(c,d,code)]}
                    for (c,d,code),amount in sorted(changes.items()) if (c,d)==(currency,direction) and amount]
            explained = sum((money(row['amount']) for row in rows),ZERO)
            delta = adjusted-bank
            directions[direction] = {'bank':decimal_text(bank),'adjusted':decimal_text(adjusted),'delta':decimal_text(delta),
                                     'explained_delta':decimal_text(explained),'unexplained_delta':decimal_text(delta-explained),
                                     'components':rows}
        results[currency] = directions
    return results


def _invariants(visible, totals, bridge):
    sums = defaultdict(lambda:defaultdict(lambda:ZERO))
    for fact in visible:
        if fact.disposition!='included':
            continue
        values = sums[fact.source.currency]
        values['adjusted_'+fact.source.direction] += fact.amount
        if fact.group in ('salary','other_income','proceeds'):
            values['effective_income'] += fact.amount
        if fact.group=='consumption':
            values['net_consumption'] += fact.amount
    differences = []
    for currency,reported in totals.items():
        values = sums[currency]
        values['available_result'] = values['adjusted_incoming']-values['adjusted_outgoing']
        for field in ('adjusted_incoming','adjusted_outgoing','effective_income','net_consumption','available_result'):
            delta = money(reported[field])-values[field]
            if delta:
                differences.append({'currency':currency,'metric':field,'reason':'TOTAL_DIFFERS_FROM_FACTS',
                                    'amount':decimal_text(delta)})
        for direction,item in bridge[currency].items():
            if money(item['unexplained_delta']):
                differences.append({'currency':currency,'metric':'bank_'+direction,'reason':'BANK_BRIDGE_UNEXPLAINED',
                                    'amount':item['unexplained_delta']})
    return {'basis':'INCLUDED_SIGNED_FACTS_BY_CURRENCY','balanced':not differences,'differences':differences}


def diagnose(snapshot,filters,clinic,links,visible,facts,issues,gross_sources,totals):
    scope = _scope(filters)
    payments,by_bill,comparison = _payments(snapshot,scope,facts,links)
    rows = _invoice_rows(snapshot,scope,clinic,by_bill)
    sample = sorted(payments,key=lambda row:(row['source_date'] or '',row['reference']),reverse=True)[:SAMPLE_LIMIT]
    bridge = _bridge(gross_sources,visible,facts,issues,totals)
    return {'contract':'FINANCE-ADJUSTED-DIAGNOSTICS/1',
            'coverage':{'summary':_metrics(rows),'dimensions':_dimensions(rows),'items':rows[:SAMPLE_LIMIT],
                        'item_total':len(rows),'sample_limit':SAMPLE_LIMIT},
            'payments':{'counts':dict(Counter(row['status'] for row in payments)),'items':sample,'item_total':len(payments),
                        'sample_limit':SAMPLE_LIMIT,'policy_comparison':comparison,
                        'policy':'EVIDENCE_FIRST_WITH_VISIBLE_UNCERTAINTY'},
            'bridge':bridge,'invariants':_invariants(visible,totals,bridge)}
