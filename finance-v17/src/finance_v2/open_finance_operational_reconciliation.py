"""Conservative reconciliation suggestions over the current projection snapshot."""
from collections import Counter, defaultdict
from datetime import date, timedelta
from decimal import Decimal
import re

from .open_finance_adjusted_sources import currency_code, decimal_text
from .open_finance_classification import money, normalize
from .open_finance_query import civil
from .open_finance_reconciliation import accepted_links, fields, invalid, snapshot_token

OWN_HINT = re.compile(r'^(?:pix |ted |doc )?transferencia (?:entre contas (?:proprias|mesma titularidade)|mesma titularidade)(?: |$)')
PAYROLL = re.compile(r'\b(?:salario|salarial|folha|portabilidade|pro labore|beneficio inss)\b')
REVERSAL = re.compile(r'^(?:estorno (?:parcial )?(?:de )?(?:pix|compra|anuidade)|devolucao (?:de )?pix|cancelamento de compra)(?: |$)')
REVERSAL_INSTALLMENT = re.compile(r' (?:parcela|parc) [0-9]{1,2} [0-9]{1,2}$')
CARD_ANNUITY = re.compile(r'^(?:(?:tarifa|parcela) (?:de )?)?anuidade(?: (?:cartao|diferenciada|titular))?(?: [0-9]{1,2} [0-9]{1,2})?$')
MAX_TOLERANCE = 7


def _request(body, *, enhanced=False):
    optional = ('start','end','own_accounts','tolerance_days','offset','limit','kind')
    fields(body,(),(*optional,'own_cards','order','small_credit') if enhanced else optional)
    start,end = body.get('start','0001-01-01'),body.get('end','9999-12-31')
    if not all(isinstance(day,str) and len(day)==10 and civil(day)==day for day in (start,end)) or start>end:
        invalid('INVALID_PERIOD')
    days,offset,limit = body.get('tolerance_days',2),body.get('offset',0),body.get('limit',25)
    if (type(days) is not int or not 0<=days<=MAX_TOLERANCE or type(offset) is not int or not 0<=offset<=60000
        or type(limit) is not int or not 1<=limit<=50):
        invalid()
    kind = body.get('kind')
    if kind not in (None,'OWN_TRANSFER','BILL_PAYMENT','REVERSAL') and not (enhanced and kind=='SALARY_PORTABILITY'):
        invalid()
    return start,end,days,offset,limit,kind,_owned(body.get('own_accounts',[])),_owned(body.get('own_cards',[]))


def _owned(accounts):
    if not isinstance(accounts,list) or len(accounts)>100:
        invalid()
    keys = set()
    for account in accounts:
        fields(account,('connection_id','account_id'))
        key = (account['connection_id'],account['account_id'])
        if (not all(isinstance(x,str) and 0<len(x)<=200 for x in key) or key in keys):
            invalid()
        keys.add(key)
    return keys


def _days(day, distance):
    center = date.fromisoformat(day).toordinal()
    return (date.fromordinal(value).isoformat() for value in
            range(max(1,center-distance),min(date.max.toordinal(),center+distance)+1))


def _item(kind,status,reason,source,others=(),proposal=None):
    return {'kind':kind,'status':status,'reason':reason,'date':source.date,'amount':decimal_text(source.amount),
            'currency':source.currency,'description':source.description,'source':list(source.ref),
            'candidate_count':len(others),'candidates':[list(other.ref) for other in others[:5]],
            **({'proposal':proposal} if proposal else {})}


def _proposal(kind,left,right,reason):
    return {'kind':kind,'left':list(left.ref),'right':list(right.ref),'amount':decimal_text(left.amount),
            'currency':left.currency,'evidence':reason}


def _transfer_suggestions(sources, labels, accounts, allocated, days, enhanced, guard):
    index,applications,movements = defaultdict(list),defaultdict(list),[]
    for source in sources:
        owner_declared = source.ref[1:3] in accounts
        if not source.is_bank or (not enhanced and not owner_declared) or source.ref in allocated or not source.valid:
            continue
        desc = labels[source.ref]
        if (enhanced and owner_declared and source.direction=='outgoing'
            and source.nature=='AUTOMATIC_APPLICATION'):
            applications[source.ref[1:3],source.currency,source.amount,source.date].append(source)
        if (source.nature not in ('OWN_TRANSFER','UNKNOWN','INTERNAL') or not source.amount
            or PAYROLL.search(desc)):
            continue
        movements.append(source)
        index[source.direction,source.currency,source.amount,source.date].append(source)

    def candidates(source):
        direction = 'incoming' if source.direction=='outgoing' else 'outgoing'
        return [other for day in _days(source.date,days) for other in index[direction,source.currency,source.amount,day]
                if other.ref[1:3]!=source.ref[1:3]
                and (source.nature=='OWN_TRANSFER' or other.nature=='OWN_TRANSFER'
                     or (OWN_HINT.search(labels[source.ref]) and OWN_HINT.search(labels[other.ref])))]

    emitted = set()
    for source in movements:
        guard()
        if source.nature!='OWN_TRANSFER' and not OWN_HINT.search(labels[source.ref]):
            continue
        pairs = candidates(source)
        status,reason,proposal = 'REVIEW','OWN_TRANSFER_COUNTERPART_UNOBSERVED',None
        declared = source.ref[1:3] in accounts
        if enhanced and (not declared or any(pair.ref[1:3] not in accounts for pair in pairs)):
            reason = 'OWN_TRANSFER_OWNER_UNCONFIRMED'
        elif len(pairs)==1:
            other = pairs[0]
            reciprocal = candidates(other)
            if len(reciprocal)==1 and reciprocal[0].ref==source.ref:
                key = tuple(sorted((source.ref,other.ref)))
                if key in emitted:
                    continue
                emitted.add(key)
                status,reason = 'ELIGIBLE','OWNER_DECLARED_ACCOUNTS_UNIQUE_COUNTERPART'
                proposal = _proposal('OWN_TRANSFER',source,other,reason)
                if enhanced:
                    proposal['owner_attested'] = True
            else:
                reason = 'OWN_TRANSFER_AMBIGUOUS'
        elif pairs:
            reason = 'OWN_TRANSFER_AMBIGUOUS'
        entry = _item('OWN_TRANSFER',status,reason,source,pairs,proposal)
        if enhanced:
            entry.update(counterpart_coverage='OBSERVED_CANDIDATES' if pairs else 'NOT_OBSERVED_IN_CONNECTED_ACCOUNTS',
                         ownership='DECLARED' if declared and all(pair.ref[1:3] in accounts for pair in pairs) else 'UNCONFIRMED',
                         tolerance_days=days)
        if enhanced and not pairs and source.direction=='incoming':
            followups = [application for day in _days(source.date,days) if day>source.date
                         for application in applications[source.ref[1:3],source.currency,source.amount,day]]
            if len(followups)==1:
                entry['context_evidence'] = {'type':'SUBSEQUENT_AUTOMATIC_APPLICATION',
                                             'source':list(followups[0].ref),'date':followups[0].date}
        yield entry


def _bill_suggestions(snapshot, sources, allocated, books, links, days, accounts, cards, enhanced):
    credits,bills,detail = defaultdict(list),defaultdict(list),Counter()
    bank = []
    for bill in snapshot.bills.values():
        if not bill.historical and bill.date and bill.currency and bill.total is not None:
            bills[bill.connection,bill.card,bill.currency].append(bill)
    for source in sources:
        if source.card and source.bill and source.valid and source.direction=='outgoing' and source.nature!='CARD_PAYMENT':
            detail[source.bill]+=1
        if (source.nature!='CARD_PAYMENT' or source.classification.get('state')!='CLASSIFIED'
            or not source.amount or source.ref in allocated):
            continue
        if source.is_bank and source.direction=='outgoing' and source.valid:
            bank.append(source)
        if source.card and source.direction=='incoming' and source.status in ('POSTED','PENDING'):
            dates = {source.date}
            if enhanced:
                dates.update(day for day in (source.provider_transaction_date,source.provider_bill_post_date) if day)
            for day in sorted(dates):
                credits[source.currency,source.amount,day].append(source)
    reserved = set()
    for link in links:
        if link['kind']!='BILL_PAYMENT':
            continue
        payment = snapshot.sources.get(tuple(link['left']))
        bill = snapshot.bills.get(tuple(link['right']))
        if payment and bill and bill.connection and payment.date and payment.amount is not None:
            reserved.update(other.ref for day in _days(payment.date,days)
                            for other in credits[payment.currency,payment.amount,day]
                            if other.connection==bill.connection and other.card==bill.card and other.bill in (None,bill.ref))
    matches = {}
    for source in bank:
        snapshot.guard()
        matches[source.ref] = list({other.ref:other for day in _days(source.date,days)
                                    for other in credits[source.currency,source.amount,day] if other.ref not in reserved
                                    and (other.connection==source.connection or source.ref[1:3] in accounts
                                         and other.ref[1:3] in cards)}.values())
    use = Counter(other.ref for candidates in matches.values() for other in candidates)
    planned_totals = defaultdict(Decimal)
    for source in sorted(bank,key=lambda x:(x.date,x.ref)):
        pairs = matches[source.ref]
        reason,status,proposal = 'PAYMENT_FALLBACK_UNPROVEN','REVIEW',None
        unapplied = None
        if len(pairs)>1 or len(pairs)==1 and use[pairs[0].ref]>1:
            reason = 'PAYMENT_COUNTERPART_AMBIGUOUS'
        elif pairs:
            card = pairs[0]
            if not card.valid:
                reason = 'PAYMENT_COUNTERPART_PENDING'
            else:
                effective_days = set(_days(card.date,days))
                cross = card.connection!=source.connection
                candidates = [b for b in bills[card.connection,card.card,card.currency]
                              if b.ref==card.bill or not cross and not card.bill and b.total==card.amount
                              and b.date in effective_days]
                if len(candidates)==1:
                    bill = candidates[0]
                    available = bill.total-books.used[bill.ref]-planned_totals[bill.ref]
                    if source.amount<=available:
                        planned_totals[bill.ref]+=source.amount
                        reason = 'CARD_LEDGER_AND_BILL_CONFIRMED' if detail[bill.ref] else 'CARD_LEDGER_CONFIRMED_DETAIL_ABSENT'
                        status,proposal = 'ELIGIBLE',_proposal('BILL_PAYMENT',source,bill,reason)
                    elif enhanced and available>0 and card.bill==bill.ref:
                        planned_totals[bill.ref]+=available
                        unapplied = decimal_text(source.amount-available)
                        reason,status = 'PAYMENT_EXCESS_UNALLOCATED','ELIGIBLE'
                        proposal = {**_proposal('BILL_PAYMENT',source,bill,reason),'amount':decimal_text(available)}
                    else:
                        reason = 'PAYMENT_EXCEEDS_BILL'
                elif candidates:
                    reason = 'PAYMENT_BILL_AMBIGUOUS'
                else:
                    reason = 'PAYMENT_BILL_UNPROVEN'
        if proposal and pairs[0].connection!=source.connection:
            proposal.update(owner_attested=True,card_credit=list(pairs[0].ref))
        dates = ({'provider_dates':{'bank_posted':source.date,'card_posted':pairs[0].date,
                                     'card_transaction':pairs[0].provider_transaction_date,
                                     'card_bill_posted':pairs[0].provider_bill_post_date}}
                 if enhanced and len(pairs)==1 else {})
        yield {**_item('BILL_PAYMENT',status,reason,source,pairs,proposal),**dates,
               **({'unallocated_amount':unapplied} if unapplied is not None else {})}


def _reversal_suggestions(sources, labels, books, enhanced, guard):
    def merchant(label, prefix=None):
        if not enhanced:
            return label[prefix.end():].strip() if prefix else label
        value = REVERSAL_INSTALLMENT.sub('',label)
        if prefix and 'anuidade' in prefix[0] or CARD_ANNUITY.fullmatch(value):
            return 'anuidade'
        return value[prefix.end():].strip() if prefix else value

    purchases = defaultdict(list)
    for source in sources:
        if source.valid and source.direction=='outgoing' and source.nature in ('EXPENSE','CHARGE','UNKNOWN','TAX'):
            purchases[source.ref[1:3],source.currency,merchant(labels[source.ref])].append(source)
    for source in sources:
        guard()
        if not source.valid or source.direction!='incoming' or source.nature not in ('REVERSAL','UNKNOWN'):
            continue
        label = labels[source.ref]
        match = REVERSAL.match(label)
        same_day_card_evidence = bool(enhanced and source.card and source.bill and not match and source.nature=='UNKNOWN')
        if not source.amount or not match and (not enhanced or source.nature!='REVERSAL') and not same_day_card_evidence:
            continue
        entity = merchant(label,match)
        partial = bool(match and ' parcial ' in match[0])
        before = date.fromisoformat(source.date).toordinal()
        candidates = [other for other in purchases[source.ref[1:3],source.currency,entity]
                      if 0<=before-date.fromisoformat(other.date).toordinal()<=(365 if enhanced else 120)
                      and (other.amount==source.amount or (partial or enhanced) and other.amount>source.amount)
                      and (not same_day_card_evidence or other.date==source.date and other.bill==source.bill)
                      and (not enhanced or books.used[other.ref]<other.amount)]
        reason = ('REVERSAL_COUNTERPART_UNPROVEN' if not candidates else 'REVERSAL_COUNTERPART_AMBIGUOUS'
                  if len(candidates)>1 else 'REVERSAL_PARTIAL_MATCH' if partial else 'REVERSAL_EXACT_MATCH')
        if enhanced and len(candidates)==1:
            original = candidates[0]
            if original.classification.get('state')!='CLASSIFIED':
                yield _item('REVERSAL','REVIEW','ORIGINAL_CLASSIFICATION_REQUIRED',source,candidates)
                continue
            if original.classification.get('included') is False:
                yield _item('REVERSAL','REVIEW','REVERSAL_COUNTERPART_UNPROVEN',source,candidates)
                continue
            amount = min(source.amount-books.used[source.ref],original.amount-books.used[original.ref])
            if amount>0:
                reason = 'REVERSAL_EXACT_MATCH' if amount==original.amount else 'REVERSAL_PARTIAL_MATCH'
                yield _item('REVERSAL','ELIGIBLE',reason,source,candidates,
                            {**_proposal('REVERSAL',source,original,reason),'amount':decimal_text(amount)})
                continue
        yield _item('REVERSAL','REVIEW',reason,source,candidates)


def _salary_suggestions(sources, labels, accounts, allocated, days):
    originals, received = defaultdict(list),[]
    for s in sources:
        if (not s.is_bank or not s.valid or s.nature!='SALARY' or s.direction!='incoming'
            or s.ref in allocated or s.ref[1:3] not in accounts):
            continue
        if 'portabilidade' in labels[s.ref].split():
            received.append(s)
        else:
            originals[s.currency,s.amount,s.date].append(s)
    matches = {s.ref:[other for day in _days(s.date,days) if day<=s.date
                      for other in originals[s.currency,s.amount,day] if other.ref[1:3]!=s.ref[1:3]]
               for s in received}
    use = Counter(other.ref for items in matches.values() for other in items)
    for s in received:
        candidates = matches[s.ref]
        if len(candidates)==1 and use[candidates[0].ref]==1:
            reason = 'SALARY_PORTABILITY_VERIFIED'
            yield _item('SALARY_PORTABILITY','ELIGIBLE',reason,s,candidates,
                        {**_proposal('SALARY_PORTABILITY',candidates[0],s,reason),'owner_attested':True})
        else:
            reason = 'SALARY_PORTABILITY_AMBIGUOUS' if candidates else 'SALARY_ORIGIN_NOT_OBSERVED'
            yield _item('SALARY_PORTABILITY','REVIEW',reason,s,candidates)


def _small_credit_groups(sources,labels,books,specification,start,end):
    fields(specification,('currency','maximum'))
    currency,maximum = specification['currency'],money(specification['maximum'])
    if not currency_code(currency) or maximum is None or maximum<=0:
        invalid()
    groups = {}
    for source in sources:
        if (not source.card or not source.valid or source.direction!='incoming' or source.currency!=currency
            or source.nature not in ('UNKNOWN','REVERSAL','ADJUSTMENT') or not start<=source.date<=end
            or not 0<source.amount<=maximum):
            continue
        remaining = source.amount-books.used[source.ref]
        if remaining<=0:
            continue
        label = labels[source.ref]
        reason = 'EXPLICIT_ROUNDING_LABEL' if 'arredondamento' in label.split() else 'SMALL_CREDIT_UNASSIGNED'
        key = (source.ref[1:3],source.bill or (),label,reason)
        item = groups.setdefault(key,{'description':source.description,'bill':list(source.bill) if source.bill else None,
                                      'currency':currency,'amount':Decimal(0),'count':0,'reason':reason})
        item['amount']+=remaining
        item['count']+=1
    rows = sorted(groups.values(),key=lambda row:(-row['amount'],row['description'] or ''))
    return {'total':len(rows),'items':[{**row,'amount':decimal_text(row['amount'])} for row in rows[:50]]}


def operational_entries(snapshot, books, links, sources, days, kind, accounts, cards, *, enhanced):
    allocated = {tuple(link[side]) for link in links for side in ('left','right')
                 if side in link and link[side][0]=='OF_TRANSACTION'}
    labels = {source.ref:normalize(source.description or '') for source in sources}
    available_accounts = {source.ref[1:3] for source in sources if source.is_bank}
    available_cards = {source.ref[1:3] for source in sources if source.card}
    if enhanced:
        for ref,product in snapshot.account_products.items():
            connection = snapshot.connections[ref[0]]
            if connection.enabled and not connection.historical:
                if product=='BANK':
                    available_accounts.add(ref)
                if product=='CREDIT':
                    available_cards.add(ref)
    if accounts-available_accounts or cards-available_cards:
        invalid('RECONCILIATION_OWN_ACCOUNT_UNAVAILABLE',404)
    entries = []
    if kind in (None,'OWN_TRANSFER'):
        entries.extend(_transfer_suggestions(sources,labels,accounts,allocated,days,enhanced,snapshot.guard))
    if kind in (None,'BILL_PAYMENT'):
        entries.extend(_bill_suggestions(snapshot,sources,allocated,books,links,days,accounts,cards,enhanced))
    if kind in (None,'REVERSAL'):
        entries.extend(_reversal_suggestions(sources,labels,books,enhanced,snapshot.guard))
    if enhanced and kind in (None,'SALARY_PORTABILITY'):
        entries.extend(_salary_suggestions(sources,labels,accounts,allocated,days))
    return entries, labels


def suggestions(snapshot,body,*,enhanced=False):
    start,end,days,offset,limit,kind,accounts,cards = _request(body,enhanced=enhanced)
    books,links,_ = accepted_links(snapshot)
    sources = [source for source in snapshot.sources.values() if source.ref[0]=='OF_TRANSACTION'
               and not source.historical and source.date and source.currency and source.amount is not None]
    entries, labels = operational_entries(snapshot,books,links,sources,days,kind,accounts,cards,enhanced=enhanced)
    order = body.get('order','date')
    if not isinstance(order,str) or order not in ('amount','status','date'):
        invalid()
    ordered = sorted((entry for entry in entries if start<=entry['date']<=end),
                     key={'date':lambda entry:(entry['date'],entry['kind'],entry['source']),
                          'amount':lambda entry:(entry['currency'],-Decimal(entry['amount']),entry['source']),
                          'status':lambda entry:(entry['status'],entry['date'],entry['source'])}[order])
    items = ordered[offset:offset+limit]
    eligible = [entry for entry in items if 'proposal' in entry]
    if eligible:
        token = snapshot_token(snapshot)
        for entry in eligible:
            entry['proposal']['evidence'] = f"OPERATIONAL:{entry['reason']}:{token}"
    snapshot.guard()
    result = {'contract':'FINANCE-RECONCILIATION-SUGGESTIONS/1','total':len(ordered),'offset':offset,
              'counts':dict(Counter(entry['reason'] for entry in ordered)),'items':items}
    if enhanced and 'small_credit' in body:
        result['small_credit_groups'] = _small_credit_groups(sources,labels,books,body['small_credit'],start,end)
    return result
