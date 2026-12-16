"""Read-only consistency and duplicate audit over the canonical snapshot."""
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal, localcontext
from hashlib import sha256

from .open_finance_adjusted import PARAMS, Filters
from .open_finance_adjusted_facts import _group, build
from .open_finance_adjusted_sources import PROJECTION_SECONDS, ZERO, Source, decimal_text, load_snapshot
from .open_finance_audit_evidence import broker_rows, brokerage, brokerage_balances, local_statement_payments, local_statements, patrimonial_scope, recurrence_rows, recurring
from .open_finance_classification import encode, normalize
from .open_finance_instrument_evidence import candidate_binding
from .open_finance_operational_reconciliation import _days, _salary_suggestions, operational_entries
from .open_finance_query import civil, read_view
from .open_finance_reconciliation import (
    Allocations, OFFICIAL, accepted_links, invalid, manual_audit_reason, snapshot_token, verified_statement_cycle,
)

CONTRACT = 'FINANCE-RECONCILIATION-AUDIT/1'
MAX_ALTERNATIVES = 12
EXTRA = {'window', 'status', 'kind', 'origin', 'confidence', 'snapshot'}
ORIGINS = ('OFFICIAL', 'OF_TRANSACTION', 'OF_BILL', 'ST_ACTIVITY', 'LOCAL_INVOICE_PAYMENT')
STATES = ('PREVIEWABLE', 'REVIEW', 'AMBIGUOUS', 'LINKED', 'INELIGIBLE')
KINDS = ('MANUAL_IMPORT', 'OWN_TRANSFER', 'SALARY_PORTABILITY', 'BILL_PAYMENT', 'REVERSAL', 'INVESTMENT',
         'RECURRENCE', 'SOURCE_QUALITY', 'IMPORTED_OVERLAP')
CONFIDENCE = {'PREVIEWABLE':'EVIDENCE_TO_REVIEW', 'REVIEW':'UNPROVEN', 'AMBIGUOUS':'CONFLICTING',
              'LINKED':'EXPLICITLY_CONFIRMED', 'INELIGIBLE':'UNAVAILABLE'}
LOCAL_ORIGINS = OFFICIAL | {'LOCAL_INVOICE', 'REVENUE_OCCURRENCE', 'EXPENSE_OCCURRENCE'}
NOISE = frozenset(('pix', 'ted', 'pagamento', 'compra', 'cartao', 'debito', 'credito', 'transferencia',
                   'recebido', 'enviado', 'ltda', 'santander', 'itau', 'banco', 'ref', 'mensalidade'))


def terms(description):
    return {word for word in normalize(description or '').split() if len(word) >= 3 and any(c.isalpha() for c in word)
            and word not in NOISE}


def identifier(*fields):
    return sha256(encode(fields).encode()).hexdigest()


def describe(source):
    return {'reference': list(source.ref), 'origin': 'OFFICIAL' if source.ref[0] in LOCAL_ORIGINS else source.ref[0],
            'description': source.description, 'amount': decimal_text(source.amount), 'currency': source.currency,
            'direction': source.direction,
            'date': source.date, 'original_date': source.original_date, 'institution': source.institution,
            'account_id': source.account, 'card_id': source.card, 'nature': source.nature, 'status': source.status,
            'bill': list(source.bill) if source.bill else None, 'installment': list(source.installment) if source.installment else None}


def result_row(kind, status, reason, source, alternatives=(), **extra):
    refs = [item['reference'] for item in alternatives]
    return {'id': identifier(kind, source.ref, refs, reason, extra.get('link_id')), 'kind': kind, 'status': status,
            'reason': reason, 'confidence': CONFIDENCE[status], 'source': describe(source),
            'alternatives': list(alternatives), **extra}


def cycle_date(snapshot, source):
    bill = snapshot.bills.get(source.bill)
    return bill.date if bill and bill.currency == source.currency else None


def manual_matches(snapshot, scope, days, token, included, links, spent):
    by_day = defaultdict(list)
    by_term = defaultdict(list)
    by_taxonomy = defaultdict(list)
    by_merchant = defaultdict(list)
    confirmed_names = defaultdict(set)
    words = {}
    names = {}
    manual = []
    linked = defaultdict(list)
    for link in links:
        if link['kind'] == 'MANUAL_IMPORT':
            linked[tuple(link['right'])].append(link)
            imported = snapshot.sources.get(tuple(link['left']))
            booked = snapshot.sources.get(tuple(link['right']))
            if (imported and booked and imported.description and booked.description
                and imported.amount==Decimal(link['amount']) and terms(booked.description) and terms(imported.description)):
                book_key = (booked.card or booked.account,booked.direction,normalize(booked.description))
                confirmed_names[book_key].add((imported.connection,imported.card or imported.account,
                                               normalize(imported.description)))
    for source in snapshot.sources.values():
        if (source.ref[0] not in OFFICIAL | {'OF_TRANSACTION'} or not source.currency or not source.amount
                or not source.date or source.date > snapshot.today or source.historical and not scope.history):
            continue
        words[source.ref] = terms(source.description)
        names[source.ref] = normalize(source.description or '')
        if source.ref[0] in OFFICIAL:
            manual.append(source)
            continue
        comparison_day = source.original_date if source.card else source.date
        if not comparison_day:
            continue
        key = (source.direction, source.currency, bool(source.card), comparison_day)
        by_day[key, source.amount].append(source)
        if words[source.ref]:
            by_merchant[key,source.connection,source.card or source.account,names[source.ref]].append(source)
        for term in words[source.ref]:
            by_term[key, term].append(source)
        if source.category_id is not None and source.subcategory_id is not None and source.classification.get('state')=='CLASSIFIED':
            by_taxonomy[key,source.category_id,source.subcategory_id].append(source)

    rows = []
    claims = Counter()
    unsafe_claims = set()
    seen_oversize = set()
    for booked in manual:
        snapshot.guard()
        current = linked.get(booked.ref, ())
        if current:
            for link in current:
                imported = snapshot.sources.get(tuple(link['left']))
                if imported and (matches(scope, booked) or matches(scope, imported)):
                    rows.append(result_row('MANUAL_IMPORT', 'LINKED', 'CONFIRMED_MANUAL_IMPORT', booked,
                                            [describe(imported)], link_id=link['link_id'], impact=None))
            continue
        if booked.reversed_on or not booked.valid:
            if matches(scope, booked):
                rows.append(result_row('MANUAL_IMPORT','INELIGIBLE','MANUAL_REVERSED_OR_UNAVAILABLE',booked,impact=None))
            continue
        start = booked.original_date if booked.card else booked.date
        if not start:
            continue
        candidates = {}
        alias_key = (booked.card or booked.account,booked.direction,names[booked.ref])
        aliases = sorted(confirmed_names.get(alias_key,()), key=lambda alias:tuple(value or '' for value in alias))
        overflow = len(aliases)>MAX_ALTERNATIVES
        for day in _days(start, days):
            key = (booked.direction, booked.currency, bool(booked.card), day)
            buckets = [by_day[key, booked.amount], *(by_term[key, term] for term in sorted(words[booked.ref]))]
            if booked.category_id is not None and booked.subcategory_id is not None:
                buckets.append(by_taxonomy[key,booked.category_id,booked.subcategory_id])
            buckets.extend(by_merchant[(key,*alias)] for alias in aliases[:MAX_ALTERNATIVES])
            for bucket in buckets:
                if len(bucket) > MAX_ALTERNATIVES:
                    overflow = True
                    if id(bucket) not in seen_oversize:
                        unsafe_claims.update(item.ref for item in bucket)
                        seen_oversize.add(id(bucket))
                for observed in bucket[:MAX_ALTERNATIVES]:
                    if observed.reversed_on or observed.ref in spent:
                        continue
                    common = words[booked.ref] & words[observed.ref]
                    amount_matches = booked.amount == observed.amount
                    binding = candidate_binding(snapshot,booked,observed)
                    same_taxonomy = booked.category_id is not None and booked.category_id==observed.category_id
                    prior_alias = (observed.connection,observed.card or observed.account,
                                   names[observed.ref]) in confirmed_names.get(alias_key,())
                    semantic = same_taxonomy and (bool(binding) or bool(booked.subcategory_id and
                                booked.subcategory_id==observed.subcategory_id))
                    if not common and not semantic and not prior_alias and (not amount_matches or day != start):
                        continue
                    signals = ['ATTESTED_INSTRUMENT'] if binding else []
                    risks = [] if binding else ['ACCOUNT_BINDING_NOT_PROVEN']
                    if same_taxonomy:
                        signals.append('SHARED_CANONICAL_CATEGORY')
                    if prior_alias:
                        signals.append('PREVIOUSLY_CONFIRMED_BENEFICIARY_PAIR')
                    if common:
                        signals.append('BENEFICIARY_TOKEN')
                    else:
                        risks.append('BENEFICIARY_NOT_PROVEN')
                    if amount_matches:
                        signals.append('EXACT_AMOUNT')
                    else:
                        risks.append('AMOUNT_DIVERGENCE')
                    if day == start:
                        signals.append('EXACT_EVENT_DATE')
                    else:
                        risks.append('EVENT_DATE_DIVERGENCE')
                    if _group(observed)=='pending_outgoing' and not binding:
                        risks.append('PENDING_OUTGOING_BINDING_REQUIRED')
                    if booked.card:
                        if cycle_date(snapshot, booked) and cycle_date(snapshot, booked) == cycle_date(snapshot, observed):
                            signals.append('MATCHING_STATEMENT_DUE_DATE')
                        elif binding and verified_statement_cycle(snapshot,observed,booked):
                            signals.append('ATTESTED_NEIGHBORING_STATEMENTS')
                        else:
                            risks.append('CARD_CYCLE_NOT_PROVEN')
                        if not binding:
                            risks.append('CARD_BINDING_NOT_PROVEN')
                    if not observed.valid:
                        risks.append('IMPORT_NOT_POSTED_OR_INELIGIBLE')
                    if observed.nature not in ('EXPENSE','INCOME','UNKNOWN','CHARGE','TAX') and observed.nature != booked.nature:
                        risks.append('NATURE_MISMATCH')
                    accounted = (included.get(booked.ref) == booked.amount and included.get(observed.ref) == observed.amount)
                    if not accounted:
                        risks.append('DOUBLE_COUNT_NOT_PROVEN')
                    entry = {**describe(observed), 'signals':signals, 'risks':risks,
                             'amount_difference':decimal_text(observed.amount-booked.amount),
                             'distance_days':abs((date.fromisoformat(day)-date.fromisoformat(start)).days)}
                    if binding:
                        entry['instrument_association'] = binding['association_id']
                    rank = (not common,not amount_matches,not binding,entry['distance_days'],observed.ref)
                    candidates[observed.ref] = (rank, entry, observed)
        if not candidates and not overflow:
            continue
        ordered = sorted(candidates.values())
        for _, _, observed in ordered:
            claims[observed.ref] += 1
        rows.append((booked, ordered, overflow or len(ordered) > MAX_ALTERNATIVES))

    for row in rows:
        if isinstance(row, dict):
            yield row
            continue
        booked, ordered, overflow = row
        if not (matches(scope, booked) or any(matches(scope, observed) for _, _, observed in ordered)):
            continue
        alternatives = [entry for _, entry, _ in ordered[:MAX_ALTERNATIVES]]
        ambiguous = overflow or len(ordered) > 1 or any(
            claims[observed.ref] > 1 or observed.ref in unsafe_claims for _, _, observed in ordered)
        status, reason, proposal, impact = 'REVIEW', 'MANUAL_EVENT_EVIDENCE_REQUIRED', None, None
        if ambiguous:
            status, reason = 'AMBIGUOUS', 'COMPETING_OR_TRUNCATED_CANDIDATES'
        elif alternatives:
            _, entry, observed = ordered[0]
            if 'AMOUNT_DIVERGENCE' in entry['risks']:
                reason = 'MANUAL_AMOUNT_DIVERGES'
            if not booked.card and set(entry['risks']) <= {'ACCOUNT_BINDING_NOT_PROVEN'}:
                proposed = {'kind': 'MANUAL_IMPORT','left': list(observed.ref),'right': list(booked.ref),
                            'amount': decimal_text(booked.amount),'currency': booked.currency,
                            'evidence': f'OPERATIONAL:CONSISTENCY_AUDIT:{token}'}
                books = Allocations()
                if not (manual_audit_reason(snapshot,proposed,books) or books.accept(snapshot,proposed)):
                    status, reason, proposal = 'PREVIEWABLE', 'EXACT_EVENT_REQUIRES_OWNER_REVIEW', proposed
                    impact = booked.amount if matches(scope, booked) and matches(scope, observed) else None
        strong = len(alternatives)==1 and not ambiguous and not {
            'IMPORT_NOT_POSTED_OR_INELIGIBLE','NATURE_MISMATCH','CARD_CYCLE_NOT_PROVEN',
        }.intersection(alternatives[0]['risks'])
        yield result_row('MANUAL_IMPORT',status,reason,booked,alternatives,
                         structural_eligibility='POSSIBLE' if strong else 'UNPROVEN',
                         confirmation_state='PREVIEW_REQUIRED' if proposal else 'ADDITIONAL_EVIDENCE_REQUIRED',
                         candidates_total=len(ordered),truncated=overflow,impact=decimal_text(impact),
                         **({'proposal':proposal} if proposal else {}))


def matches(scope, source):
    return scope.matches(source, _group(source) if source.direction in ('incoming', 'outgoing') else None)


def operational_matches(snapshot, scope, days, token, books, links, kind):
    supported = ('OWN_TRANSFER', 'REVERSAL', 'BILL_PAYMENT')
    if kind and kind not in (*supported, 'SALARY_PORTABILITY'):
        return
    sources = [source for source in snapshot.sources.values()
               if source.ref[0] == 'OF_TRANSACTION' and source.date and source.date <= snapshot.today
               and source.currency and source.amount is not None and (scope.history or not source.historical)]
    # Ownership is never inferred from connector labels or imported movements.
    entries, labels = operational_entries(snapshot, books, links, sources, days, kind, set(), set(), enhanced=True)
    if kind in (None, 'SALARY_PORTABILITY'):
        bank_accounts = {source.ref[1:3] for source in sources if source.is_bank}
        used = {ref for ref,value in books.used.items() if value>ZERO}
        for entry in _salary_suggestions(sources, labels, bank_accounts, used, days):
            if entry.pop('proposal', None):
                entry['reason'] = 'SALARY_PORTABILITY_OWNER_UNCONFIRMED'
            entries.append(entry)
    for entry in entries:
        snapshot.guard()
        source = snapshot.sources[tuple(entry['source'])]
        candidates = [snapshot.sources[tuple(ref)] for ref in entry['candidates']]
        if not (matches(scope, source) or any(matches(scope, other) for other in candidates)):
            continue
        status = 'AMBIGUOUS' if entry['candidate_count'] > 1 or 'AMBIGUOUS' in entry['reason'] else 'REVIEW'
        proposal = entry.get('proposal')
        extra = {}
        if proposal and Allocations().accept(snapshot, proposal) is None:
            status = 'PREVIEWABLE'
            extra['proposal'] = {**proposal, 'evidence': f"OPERATIONAL:{entry['reason']}:{token}"}
        yield result_row(entry['kind'], status, entry['reason'], source, [describe(other) for other in candidates],
                         candidates_total=entry['candidate_count'], truncated=len(candidates)<entry['candidate_count'],
                         impact=None, **extra)


def salary_triangles(snapshot, scope, days, links):
    debits = defaultdict(list)
    salary = defaultdict(list)
    credits = []
    active = {tuple(link['right']) for link in links if link['kind']=='SALARY_PORTABILITY'}
    for source in snapshot.sources.values():
        if not(source.is_bank and source.valid and source.date<=snapshot.today
               and (scope.history or not source.historical)):
            continue
        portability = 'portabilidade' in terms(source.description)
        if source.direction=='outgoing' and portability and source.nature in ('OWN_TRANSFER','INTERNAL','UNKNOWN','SALARY'):
            debits[source.currency,source.amount,source.date].append(source)
        elif source.direction=='incoming' and source.nature=='SALARY':
            if portability and source.ref not in active:
                credits.append(source)
            elif not portability:
                salary[source.ref[1:3],source.currency,source.amount,source.date].append(source)
    for credit in credits:
        snapshot.guard()
        pairs = []
        for day in _days(credit.date,days):
            if day>credit.date:
                continue
            for debit in debits.get((credit.currency,credit.amount,day),()):
                if debit.ref[1:3]==credit.ref[1:3]:
                    continue
                snapshot.guard()
                candidates = [item for origin_date in _days(debit.date,days) if origin_date<=debit.date
                              for item in salary.get((debit.ref[1:3],debit.currency,debit.amount,origin_date),())]
                pairs.append((debit,candidates))
        others = {source.ref:source for debit,candidates in pairs for source in (debit,*candidates)}
        if not pairs or not (matches(scope,credit) or any(matches(scope,other) for other in others.values())):
            continue
        completed = sum(len(candidates) for _,candidates in pairs)
        status = 'AMBIGUOUS' if len(pairs)>1 or completed>1 else 'REVIEW'
        reason = ('PORTABILITY_MULTIPLE_CASH_PATHS' if status=='AMBIGUOUS'
                  else 'PORTABILITY_OWNER_CONFIRMATION_REQUIRED' if completed
                  else 'PORTABILITY_SALARY_ORIGIN_UNOBSERVED')
        ordered = sorted(others.values(),key=lambda source:(source.date,source.ref))
        yield result_row('SALARY_PORTABILITY',status,reason,credit,
                         [describe(other) for other in ordered[:MAX_ALTERNATIVES]],impact=None,
                         candidates_total=len(ordered),truncated=len(ordered)>MAX_ALTERNATIVES,
                         intact_paths=completed,bank_debit_observed=True)


def imported_overlap(snapshot, scope, included, spent):
    movements = defaultdict(list)
    identities = defaultdict(list)
    for source in snapshot.sources.values():
        if (source.ref[0] != 'OF_TRANSACTION' or source.ref in spent or source.date is None
            or source.date > snapshot.today or source.historical and not scope.history
            or not source.amount):
            continue
        if source.provider_event_identity and not source.reversed_on and source.status in ('POSTED','PENDING'):
            identities[source.provider_event_identity,source.currency,source.direction,bool(source.card)].append(source)
        if not source.valid or included.get(source.ref) != source.amount:
            continue
        merchant = normalize(source.description or '')
        if not terms(merchant):
            continue
        day = source.original_date if source.card else source.date
        movements[source.currency, source.direction, source.amount, day, bool(source.card), merchant].append(source)
    with_evidence = set()
    for bucket in identities.values():
        snapshot.guard()
        if len(bucket)<2 or not any(matches(scope,source) for source in bucket):
            continue
        ordered = sorted(bucket,key=lambda source:(source.status!='POSTED',source.ref))
        source,*alternatives = ordered
        with_evidence.update(row.ref for row in ordered)
        consistent = all(row.amount==source.amount and row.bill==source.bill and row.installment==source.installment
                         for row in alternatives)
        reason = 'REIMPORTED_PROVIDER_EVENT' if consistent else 'PROVIDER_EVENT_ATTRIBUTES_CONFLICT'
        yield result_row('IMPORTED_OVERLAP','REVIEW' if consistent else 'AMBIGUOUS',reason,source,
                         [describe(row) for row in alternatives[:MAX_ALTERNATIVES]],impact=None,
                         candidates_total=len(alternatives),truncated=len(alternatives)>MAX_ALTERNATIVES)
    for bucket in movements.values():
        snapshot.guard()
        bucket = [source for source in bucket if source.ref not in with_evidence]
        if len(bucket)<2 or not any(matches(scope, source) for source in bucket):
            continue
        ordered = sorted(bucket, key=lambda source: source.ref)
        source, *alternatives = ordered
        accounts = {(item.connection,item.account) for item in ordered}
        yield result_row('IMPORTED_OVERLAP','AMBIGUOUS','REPEATED_IMPORT_WITHOUT_EVENT_ID',source,
                         [describe(item) for item in alternatives[:MAX_ALTERNATIVES]],
                         candidates_total=len(alternatives),truncated=len(alternatives)>MAX_ALTERNATIVES,
                         distinct_accounts=len(accounts),impact=None)


def investment_matches(snapshot, scope, days, brokers, links, spent):
    confirmed = {tuple(link['right']) for link in links if link['kind']=='CROSS_CURRENCY_TRANSFER'}
    cash = defaultdict(list)
    for source in snapshot.sources.values():
        if (source.is_bank and source.valid and source.ref not in spent and source.date<=snapshot.today
            and (scope.history or not source.historical)):
            cash[source.date,source.currency,source.amount,source.nature,source.direction].append(source)
    roles = {
        'BUY':(('INVESTMENT_SETTLEMENT','outgoing'),),
        'SELL':(('INVESTMENT_SETTLEMENT','incoming'),),
        'CONTRIBUTION':(('APPLICATION','outgoing'),('OWN_TRANSFER','outgoing')),
        'DEPOSIT':(('APPLICATION','outgoing'),('OWN_TRANSFER','outgoing')),
        'WITHDRAWAL':(('REDEMPTION','incoming'),('CAPITAL_RETURN','incoming'),('OWN_TRANSFER','incoming')),
        'DIVIDEND':(('INVESTMENT_INCOME','incoming'),),
        'SUBSTITUTE_DIVIDEND':(('INVESTMENT_INCOME','incoming'),),
        'INTEREST':(('INVESTMENT_INCOME','incoming'),),
        'FEE':(('CHARGE','outgoing'),),
        'TAX':(('TAX','outgoing'),),
        'WITHHOLDING':(('TAX','outgoing'),),
        'TAX_WITHHOLDING':(('TAX','outgoing'),),
    }
    internal_operations = {'BUY','SELL','DIVIDEND','SUBSTITUTE_DIVIDEND','INTEREST','REI','REINVESTMENT',
                           'FEE','TAX','WITHHOLDING','TAX_WITHHOLDING','SPLIT','REVERSE_SPLIT'}
    for source, detail in broker_rows(brokers):
        snapshot.guard()
        if source.ref in confirmed:
            continue
        settlement = civil(detail['settlement_date'])
        day = settlement or civil(source.date)
        candidates = []
        count = 0
        if day and source.currency and source.amount and detail['provider_kind'] in roles:
            for candidate_day in _days(day,days):
                for nature,direction in roles[detail['provider_kind']]:
                    hits = cash.get((candidate_day,source.currency,source.amount,nature,direction), ())
                    count += len(hits)
                    candidates.extend(hits[:MAX_ALTERNATIVES-len(candidates)])
        if not (scope.matches(source, unknown=True) or any(matches(scope, candidate) for candidate in candidates)):
            continue
        status = 'AMBIGUOUS' if count>1 else 'REVIEW'
        if count:
            reason = 'INVESTMENT_CASH_COUNTERPART_UNPROVEN'
        elif detail['provider_kind'] in internal_operations:
            reason = 'BROKER_INTERNAL_OPERATION_NO_BANK_EVIDENCE_EXPECTED'
        elif source.nature in ('UNKNOWN','ADJUSTMENT','OTHER','POS','EXPENSE'):
            reason = 'BROKER_ACTIVITY_CLASSIFICATION_REQUIRED'
        elif not settlement:
            reason = 'BROKER_SETTLEMENT_UNOBSERVED'
        else:
            reason = 'BROKER_BANK_COUNTERPART_UNOBSERVED'
        # Matching amounts and dates establish a search result, not allocation of settlement or fees.
        yield result_row('INVESTMENT',status,reason,source,[describe(other) for other in candidates],
                         impact=None,operation=detail,candidates_total=count,truncated=count>len(candidates),
                         bank_evidence_required=detail['provider_kind'] not in internal_operations)


def transfer_boundary(snapshot, scope, link, left, right):
    if not left or not right:
        return None
    legs = []
    for source in (left,right):
        in_period = source.date is not None and scope.start<=source.date<=min(scope.end,snapshot.today)
        legs.append({**describe(source), 'in_period':in_period,
                     'in_scope':in_period and matches(scope,source)})
    if all(leg['in_scope'] for leg in legs):
        cause = 'BOTH_LEGS_IN_SCOPE'
    elif not all(leg['in_period'] for leg in legs):
        cause = 'PERIOD_BOUNDARY'
    else:
        cause = 'FILTER_BOUNDARY'
    return {'cause':cause,'allocated_amount':link['amount'],'currency':link['currency'],'legs':legs}


def event_inventory(records):
    events = {}
    for row in records:
        # Confirmed allocations are individually identifiable. Unconfirmed
        # reasons can describe one and the same source in several diagnostics.
        key = (row['kind'],tuple(row['source']['reference']),row.get('link_id'))
        event = events.setdefault(key, {'id':identifier(*key),'kind':row['kind'],'reasons':set(),'diagnostics':0})
        event['reasons'].add(row['reason'])
        event['diagnostics'] += 1
        row['event_id'] = event['id']
    return {'unique_events':len(events),'diagnostic_count':len(records),
            'events_by_kind':dict(Counter(event['kind'] for event in events.values())),
            'diagnostics_by_reason':dict(Counter(row['reason'] for row in records)),
            'events_by_reason':dict(Counter(reason for event in events.values() for reason in sorted(event['reasons'])))}


def statement_cycles(snapshot, scope, statements):
    providers = defaultdict(list)
    for bill in snapshot.bills.values():
        if bill.ref[0]=='OF_BILL' and bill.date and not bill.historical:
            providers[bill.connection,bill.card,bill.date].append(bill)
    associations = defaultdict(list)
    for events in snapshot.instrument_associations.values():
        for event in events:
            if event['local_card_id'] and event['binding_hash']==snapshot.bindings.get(event['connection_id']):
                associations[event['local_card_id']].append(event)
    purchase_counts = Counter(source.bill for source in snapshot.sources.values()
                              if source.card and source.bill and source.nature!='CARD_PAYMENT' and source.valid)
    for statement in statements:
        snapshot.guard()
        ref = ('LOCAL_INVOICE',str(statement['id']))
        day = statement['due_date']
        source = Source(ref,None,'BRL','outgoing',statement['closing_date'],day,'POSTED','CARD_PAYMENT',
                        card=f"local:{statement['card_id']}",bill=ref)
        matches_local = matches(scope,source)
        observed = {}
        for event in associations[statement['card_id']]:
            if not event['valid_from']<=statement['closing_date']<=(event['valid_to'] or '9999-12-31'):
                continue
            for nearby in _days(day,7):
                for bill in providers.get((event['connection_id'],event['provider_ref'],nearby),()):
                    observed[bill.ref] = (bill,event['association_id'])
        counterparts = []
        for bill,association in sorted(observed.values(),key=lambda item:(item[0].date,item[0].ref)):
            related = Source(bill.ref,bill.total,bill.currency,'outgoing',None,bill.date,'POSTED','CARD_PAYMENT',
                             connection=bill.connection,institution=bill.institution,card=bill.card,bill=bill.ref)
            if matches_local or matches(scope,related):
                counterparts.append({**describe(related),'instrument_association':association,
                                     'days_from_local_due':(date.fromisoformat(bill.date)-date.fromisoformat(day)).days,
                                     'observed_purchase_count':purchase_counts[bill.ref]})
        if not (matches_local or counterparts):
            continue
        reason = ('LOCAL_CARD_ASSOCIATION_UNPROVEN' if not associations[statement['card_id']]
                  else 'PROVIDER_STATEMENT_UNOBSERVED' if not counterparts
                  else 'STATEMENT_CYCLE_AMBIGUOUS' if len(counterparts)>1
                  else 'STATEMENT_DUE_DATE_DIFFERS' if counterparts[0]['days_from_local_due']
                  else 'STATEMENT_TOTALS_DIFFERENT_SCOPES')
        as_amount = lambda value: decimal_text(Decimal(value).scaleb(-2)) if value is not None else None
        yield result_row('BILL_PAYMENT','AMBIGUOUS' if len(counterparts)>1 else 'REVIEW',reason,source,
                         counterparts[:MAX_ALTERNATIVES],impact=None,
                         statement={'local_due':day,'local_closing':statement['closing_date'],
                                    'local_state':statement['state'],'local_itemized':as_amount(statement['local_itemized']),
                                    'local_issued_total':as_amount(statement['official_total']),
                                    'comparison_basis':'INDEPENDENT_LOCAL_AND_PROVIDER_STATEMENTS'},
                         candidates_total=len(counterparts),truncated=len(counterparts)>MAX_ALTERNATIVES)


def local_settlement_evidence(snapshot, scope, settlements, links):
    allocations = defaultdict(list)
    for link in links:
        if link['kind']=='BILL_PAYMENT' and link.get('right',[None])[0]=='LOCAL_INVOICE':
            allocations[tuple(link['right'])].append(link)
    for entry in settlements:
        source = snapshot.sources.get(('LOCAL_INVOICE_PAYMENT',str(entry['id'])))
        if not source or not matches(scope,source):
            continue
        bill = snapshot.bills.get(source.bill)
        evidence = allocations[source.bill]
        paid = Decimal(entry['amount_cents']).scaleb(-2)
        local_basis = 'SCHEDULED_LOCAL_SETTLEMENT' if entry['source']=='AUTOMATIC' else 'REPORTED_LOCAL_PAYMENT'
        yield result_row('BILL_PAYMENT','REVIEW',local_basis,source,impact=None,statement={
            'local_statement_total':decimal_text(bill.total) if bill else None,
            'local_payment':decimal_text(paid),'local_due':entry['due_date'],'local_paid_on':entry['paid_on'],
            'bank_evidence_scope':'STATEMENT' if evidence else 'UNOBSERVED',
            'statement_allocations':[{'link_id':link['link_id'],'amount':link['amount'],'currency':link['currency'],
                                      'reference':link['left']} for link in evidence],
            'local_payment_identity_proven':False,
        })


def transfer_scope(snapshot, scope, links):
    by_currency = defaultdict(lambda: {'incoming':ZERO,'outgoing':ZERO,'both_legs':0,'one_leg':0})
    for link in links:
        if link['kind']!='OWN_TRANSFER':
            continue
        left, right = (snapshot.sources.get(tuple(link[key])) for key in ('left','right'))
        if not left or not right:
            continue
        selected = [source for source in (left,right) if source.date<=snapshot.today and matches(scope, source)]
        if selected:
            bucket = by_currency[left.currency]
            bucket['both_legs' if len(selected)==2 else 'one_leg'] += 1
            for source in selected:
                bucket[source.direction] += Decimal(link['amount'])
    return {currency:{**bucket, 'incoming':decimal_text(bucket['incoming']),
                      'outgoing':decimal_text(bucket['outgoing']), 'difference':decimal_text(bucket['incoming']-bucket['outgoing'])}
            for currency,bucket in sorted(by_currency.items())}


def audit_snapshot(snapshot, scope, *, days, state=None, kind=None, origin=None, confidence=None, prepared=None, expected=None,
                   recurrence=None, brokers=(), settlements=(), statements=(), balances=()):
    token = snapshot_token(snapshot)
    signature = identifier(token, list((recurrence or {}).values()), brokers, settlements, statements, balances,
                           list(snapshot.instrument_associations.values()))
    if expected and expected != signature:
        invalid('PROJECTION_STALE',409)
    with localcontext() as context:
        context.prec = 96
        facts, issues, stale, _, _ = prepared if prepared is not None else build(snapshot)
        books, links, _ = accepted_links(snapshot)
        included = defaultdict(lambda: ZERO)
        buckets = defaultdict(lambda: [0,ZERO])
        fact_ids = set()
        duplicate_ids = 0
        for fact in facts:
            s = fact.source
            if s.date > snapshot.today:
                continue
            if fact.disposition == 'included':
                included[s.ref] += fact.amount
            if scope.matches(s,fact.group):
                key = (s.currency,s.direction,fact.group,fact.disposition)
                buckets[key][0] += 1
                buckets[key][1] += fact.amount
                identity = fact.public()['id']
                duplicate_ids += identity in fact_ids
                fact_ids.add(identity)
        spent = {ref for ref,value in books.used.items() if value>ZERO}
        records = []
        if kind in (None,'MANUAL_IMPORT'):
            records.extend(manual_matches(snapshot,scope,days,token,included,links,spent))
        if kind in (None,'IMPORTED_OVERLAP'):
            records.extend(imported_overlap(snapshot,scope,included,spent))
        if kind != 'MANUAL_IMPORT':
            records.extend(operational_matches(snapshot, scope, days, token, books, links, kind))
            recorded = {(tuple(row['source']['reference']), row['reason'], None) for row in records}
            for source, reason, evidence in issues:
                if not scope.matches(source,unknown=True) or (source.date and source.date>snapshot.today):
                    continue
                if reason=='BILL_PAYMENT_COVERAGE_GAP':
                    family = 'BILL_PAYMENT'
                elif source.nature == 'REVERSAL' or 'REVERSAL' in reason:
                    family = 'REVERSAL'
                elif source.nature in ('INVESTMENT_INCOME','APPLICATION','REDEMPTION','CAPITAL_RETURN','INVESTMENT_SETTLEMENT'):
                    family = 'INVESTMENT'
                elif source.nature == 'SALARY':
                    family = 'SALARY_PORTABILITY'
                elif 'TRANSFER' in reason or source.nature == 'OWN_TRANSFER':
                    family = 'OWN_TRANSFER'
                elif source.card or source.bill or source.nature=='CARD_PAYMENT':
                    family = 'BILL_PAYMENT'
                else:
                    family = 'SOURCE_QUALITY'
                gap = reason=='BILL_PAYMENT_COVERAGE_GAP'
                key = (source.ref,reason,evidence.get('link_id') if gap else None)
                if (not kind or kind == family) and key not in recorded:
                    recorded.add(key)
                    context = {'payment_coverage':evidence,'link_id':evidence['link_id']} if gap else {}
                    records.append(result_row(family,'REVIEW',reason,source,impact=None,**context))
            for link in links:
                family = link['kind']
                if family == 'CROSS_CURRENCY_TRANSFER':
                    family = 'INVESTMENT'
                elif family == 'EXTERNAL_BALANCE_TRANSFER':
                    family = 'OWN_TRANSFER'
                if family not in KINDS or family=='MANUAL_IMPORT' or kind and kind!=family:
                    continue
                left = snapshot.sources.get(tuple(link['left']))
                ref = tuple(link.get('right', ()))
                right = snapshot.sources.get(ref) or snapshot.broker_transfers.get(ref)
                if left and (matches(scope, left) or right and matches(scope, right)):
                    settlement = {key:link[key] for key in ('destination_amount','destination_currency',
                                                            'identified_fees','identified_taxes') if key in link}
                    boundary = transfer_boundary(snapshot,scope,link,left,right) if link['kind']=='OWN_TRANSFER' else None
                    if boundary:
                        settlement['scope_boundary'] = boundary
                    records.append(result_row(family,'LINKED','CONFIRMED_LINK',left,
                                              [describe(right)] if right else [],link_id=link['link_id'],impact=None,
                                              **({'settlement':settlement} if settlement else {})))
        if kind in (None, 'BILL_PAYMENT'):
            records.extend(local_settlement_evidence(snapshot,scope,settlements,links))
            records.extend(statement_cycles(snapshot,scope,statements))
        if kind in (None, 'RECURRENCE'):
            for source, flags, detail in recurrence_rows(recurrence or {}):
                snapshot.guard()
                if flags and (matches(scope, source) or scope.matches(source, _group(source), original=True)):
                    records.append(result_row('RECURRENCE', 'REVIEW', flags[0], source, impact=None,
                                              findings=flags, occurrence=detail))
        if kind in (None, 'SALARY_PORTABILITY'):
            records.extend(salary_triangles(snapshot,scope,days,links))
        if kind in (None, 'INVESTMENT'):
            records.extend(investment_matches(snapshot,scope,days,brokers,links,spent))
        records = [row for row in records if (not state or row['status']==state)
                   and (not confidence or row['confidence']==confidence)
                   and (not origin or row['source']['origin']==origin or any(o['origin']==origin for o in row['alternatives']))]
        records.sort(key=lambda row:(row['source']['date'] or '',row['id']),reverse=True)
        status_counts = Counter(row['status'] for row in records)
        events = event_inventory(records)
        by_currency = defaultdict(lambda: {'count':0, 'hypothetical_removal':ZERO, 'hypothetical_net':ZERO})
        for row in records:
            currency = row['source']['currency']
            if currency:
                by_currency[currency]['count'] += 1
                if row['impact'] is not None:
                    amount = Decimal(row['impact'])
                    by_currency[currency]['hypothetical_removal'] += amount
                    by_currency[currency]['hypothetical_net'] += amount if row['source']['direction']=='outgoing' else -amount
        origins = Counter('OFFICIAL' if source.ref[0] in OFFICIAL else source.ref[0]
                          for source in snapshot.sources.values() if scope.matches(source,unknown=True)
                          and (not source.date or source.date<=snapshot.today))
        start = (scope.page-1)*scope.page_size
        snapshot.guard()
        return {'contract':CONTRACT,'snapshot':signature,'projection_snapshot':token,'coverage':'PARTIAL_OR_UNPROVEN','window':days,
                'coverage_limits':{'provider_checkpoints':dict(Counter(row['state'] for row in snapshot.coverage)),
                                   'alternatives_per_source':MAX_ALTERNATIVES,'source_counts':dict(origins),
                                   'local_occurrences':len(recurrence or {}),'broker_activities':len(brokers)},
                'pagination':{'page':scope.page,'per_page':scope.page_size,'total':len(records),
                              'has_more':start+scope.page_size<len(records)},'counts':dict(status_counts),
                'by_kind':dict(Counter(row['kind'] for row in records)),
                'event_inventory':events,
                'patrimonial_scope':patrimonial_scope(snapshot,scope,links,brokers,balances),
                'confirmed_own_transfer_scope':transfer_scope(snapshot, scope, links),
                'by_currency':{c:{**v,'hypothetical_removal':decimal_text(v['hypothetical_removal']),
                                  'hypothetical_net':decimal_text(v['hypothetical_net'])} for c,v in sorted(by_currency.items())},
                'fact_integrity':{'count':len(fact_ids)+duplicate_ids,'duplicate_ids':duplicate_ids,'stale_links':len(stale),
                                  'totals':[{'currency':c,'direction':d,'group':g,'disposition':s,'count':n,
                                             'amount':decimal_text(a)} for (c,d,g,s),(n,a) in sorted(buckets.items())]},
                'items':records[start:start+scope.page_size]}


def query_audit(db, settings, query, today):
    if set(query) - (EXTRA | (PARAMS - {'view', 'diagnostics', 'disposition'})):
        invalid()
    extra = {key: value for key,value in query.items() if key in EXTRA}
    if any(len(value)!=1 for value in extra.values()):
        invalid()
    scope = Filters.from_query({key:value for key,value in query.items() if key not in EXTRA})
    opts = {key:value[0] for key,value in extra.items()}
    days = opts.get('window','3')
    if (days not in tuple(str(i) for i in range(8)) or opts.get('status') not in (*STATES,None)
            or opts.get('kind') not in (*KINDS,None) or opts.get('origin') not in (*ORIGINS,None)
            or opts.get('confidence') not in (*CONFIDENCE.values(),None)
            or opts.get('snapshot') is not None and (len(opts['snapshot']) != 64
            or any(c not in '0123456789abcdef' for c in opts['snapshot']))):
        invalid()
    with read_view(db,seconds=PROJECTION_SECONDS) as deadline:
        snapshot = load_snapshot(db,settings,today,deadline)
        occurrences = recurring(db,scope,snapshot.today)
        activities = brokerage(db,scope,snapshot.today)
        return audit_snapshot(snapshot,scope,days=int(days),state=opts.get('status'),kind=opts.get('kind'),
                              origin=opts.get('origin'),confidence=opts.get('confidence'),expected=opts.get('snapshot'),
                              recurrence=occurrences,brokers=activities,
                              settlements=local_statement_payments(db,scope,snapshot.today),
                              statements=local_statements(db,scope),
                              balances=brokerage_balances(db,scope,snapshot.today))
