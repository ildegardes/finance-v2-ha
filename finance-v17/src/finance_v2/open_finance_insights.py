"""Financial projections over classified, already-scoped Open Finance observations."""
from collections import Counter, defaultdict
from decimal import Decimal
import re

from .open_finance_classification import AUTOMATIC, normalize
from .open_finance_query import civil

INCOME = {'INCOME','SALARY','INVESTMENT_INCOME'}
EXPENSE = {'EXPENSE','CHARGE','TAX'}
INTERNAL = {'OWN_TRANSFER','INTERNAL'}
CAPITAL = {'APPLICATION','CAPITAL_RETURN','BORROWING','DEBT_PRINCIPAL'}
SETTLEMENT = {'CARD_PAYMENT','SETTLEMENT'}


PROVIDER_EXPENSES = frozenset({
    'educacao infantil', 'childcare', 'kindergarten', 'livrarias', 'bookstore', 'bookstores', 'energia eletrica', 'electricity',
    'servicos', 'services', 'supermercados', 'groceries', 'restaurantes', 'restaurants',
    'alimentacao', 'food', 'transportes', 'transporte publico', 'public transportation', 'farmacias',
    'pharmacies', 'internet', 'telefonia', 'agua e esgoto',
})
AMBIGUOUS_DEBIT = re.compile(
    r'\b(?:pix|ted|doc|transferencia|resgate|aplicacao|investimento|b3|fatura|estorno|amortizacao|emprestimo)\b'
)
PAYROLL = re.compile(r'(?:credito (?:de )?)?(?:salario|folha de pagamento)')

def economic_evidence(decision, facts, original, translated, status, amount):
    if status!='POSTED' or amount is None:
        return {'bucket':'pending','source':'UNESTABLISHED','nature':'UNKNOWN'}
    if decision['origin'] in ('MANUAL','CUSTOM','NATIVE') and decision['review']=='CONFIRMED':
        bucket = classified_bucket({'classification':decision,'direction':facts.direction})
        return {'bucket':bucket,'source':decision['origin'],'nature':decision['nature']}
    if decision['origin']=='PROVIDER' and decision['review']=='UNCLASSIFIED':
        category = next((normalize(label) for label in (original,translated)
                         if isinstance(label,str) and normalize(label) in PROVIDER_EXPENSES),None)
        if (facts.direction=='outgoing' and category and not AMBIGUOUS_DEBIT.search(facts.normalized)
                and str(facts.operation or '').upper() not in ('PIX','TED','DOC','TRANSFER','CREDIT_CARD_PAYMENT')):
            return {'bucket':'operating','source':'PROVIDER_CATEGORY','nature':'EXPENSE','evidence':category}
    if (decision['origin'] in ('PROVIDER','UNCLASSIFIED') and facts.product=='BANK'
            and facts.direction=='incoming' and PAYROLL.fullmatch(facts.normalized)):
        return {'bucket':'operating','source':'DETERMINISTIC_PAYROLL','nature':'SALARY'}
    return {'bucket':'pending','source':'UNESTABLISHED','nature':'UNKNOWN'}


def classified_bucket(item):
    decision = item['classification']
    nature, direction = decision['nature'], item['direction']
    if decision['review']!='CONFIRMED':
        return 'pending'
    if nature in INCOME and direction=='incoming' or nature in EXPENSE and direction=='outgoing':
        return 'operating'
    if nature in CAPITAL and (direction=='outgoing' if nature in ('APPLICATION','DEBT_PRINCIPAL') else direction=='incoming'):
        return 'capital'
    if nature=='REDEMPTION' and decision.get('principal_only') is True and direction=='incoming':
        return 'capital'
    if nature in INTERNAL and direction in ('incoming','outgoing'):
        return 'internal'
    if nature in SETTLEMENT and direction=='outgoing':
        return 'settlement'
    return 'pending'


def _amount_text(value):
    return format(value,'f') if value is not None else None


def _totals(values):
    return {key:_amount_text(value) for key,value in values.items()}


def _percent(used,limit):
    if used is not None and limit is not None and limit>0 and used>=0:
        return _amount_text((100*used/limit).quantize(Decimal('0.01')))
    return None


def classification_center(items, group_by='pattern', order='count'):
    groups = {}
    counters = Counter(total=len(items))
    for row in items:
        tx = row['classification']
        counters[tx['origin'].lower()]+=1
        counters[tx['review'].lower()]+=1
        contract = row.get('classification_contract')
        if contract:
            counters[contract['state'].lower()+'_contract']+=1
            if not contract['included']:
                counters['ignored']+=1
        if (contract and contract['state']=='CLASSIFIED' or not contract and tx['review']=='CONFIRMED' and tx['nature']!='UNKNOWN'):
            counters['classified']+=1
            continue
        description = row.get('description_original') or row['description']
        label = {'pattern':lambda:normalize(description),
                 'recurring':lambda:re.sub(r'\b[0-9]{4,}\b','…',normalize(description)), 'institution':lambda:row['institution'],
                 'account':lambda:row['account_name'], 'direction':lambda:row['direction'],
                 'category':lambda:row['effective_category'].get('name')}[group_by]() or 'Sem informação'
        key = (row['connection_id'],row['account_id'] if group_by in ('pattern','recurring','account') else None,row['direction'],label)
        group = groups.setdefault(key,{'label':label,'count':0,'start':row['date'],'end':row['date'],
                                       'institution':row['institution'],'direction':row['direction'],
                                       'suggestion':tx['category'],'review':tx['review'],'sample':row,'_magnitude':Decimal(0)})
        group['count']+=1
        if row['amount'] is not None:
            group['_magnitude']+=abs(Decimal(row['amount']))
        if row['date']:
            group['start']=min(group['start'] or row['date'],row['date'])
            group['end']=max(group['end'] or row['date'],row['date'])
    ranking = {'count':lambda row:-row['count'], 'date':lambda row:-int((row['end'] or '0').replace('-','')),
               'magnitude':lambda row:-row['_magnitude']}[order]
    ordered = sorted(groups.values(),key=lambda row:(ranking(row),row['label'],row['institution']))
    return {'counts':dict(counters),'groups':[{k:v for k,v in row.items() if k!='_magnitude'}
                                              for row in ordered[:50]],'group_count':len(groups)}


def banking_insights(items, bank):
    buckets = defaultdict(lambda: defaultdict(lambda: None))
    series = defaultdict(lambda: Decimal(0))
    automatic = defaultdict(dict)
    automatic_counts = Counter()
    income = defaultdict(lambda: Decimal(0))
    by_asset = {}
    income_rows = []
    pending = 0
    breakdown = defaultdict(lambda: {'value':None,'count':0})
    card_amounts = {'purchases':None,'credits':None,'unresolved':0,'installments':0}
    automatic_pending = defaultdict(lambda:None)
    for row in items:
        tag = row['classification']
        direction = row['direction']
        amount = abs(Decimal(row['amount'])) if row['amount'] is not None and direction!='unknown' else None
        bucket = row['classification_bucket']
        if row['product']=='CREDIT':
            kind = row.get('card_economic')
            if kind in ('purchase','installment') and amount is not None:
                card_amounts['purchases'] = (card_amounts['purchases'] or Decimal(0))+amount
                card_amounts['installments'] += kind=='installment'
            elif kind=='credit' and amount is not None:
                card_amounts['credits'] = (card_amounts['credits'] or Decimal(0))+amount
            elif kind!='settlement':
                card_amounts['unresolved']+=1
            continue
        component = row.get('flow_component') or bucket
        detail = breakdown[(component,direction)]
        detail['count']+=1
        if amount is not None:
            detail['value'] = (detail['value'] or Decimal(0))+amount
        if amount is None:
            pending+=1
            continue
        if bucket=='pending':
            pending+=1
        buckets[bucket][direction]=(buckets[bucket][direction] or Decimal(0))+amount
        series[(row['date'],bucket,direction)]+=amount
        if (tag.get('investment')==AUTOMATIC and tag['nature']=='REDEMPTION'
                and tag['review']=='CONFIRMED' and direction=='incoming' and bucket=='pending'):
            automatic_pending[direction]=(automatic_pending[direction] or Decimal(0))+amount
        if tag.get('investment')==AUTOMATIC and tag['review']=='CONFIRMED':
            key = {'APPLICATION':'applied','REDEMPTION':'redeemed','INVESTMENT_INCOME':'credited','TAX':'tax',
                   'CHARGE':'charge'}.get(tag['nature'])
            if key and (direction=='incoming')==(key in ('redeemed','credited')):
                period = row['date'][:7]
                automatic[period][key] = automatic[period].get(key,Decimal(0))+amount
                automatic_counts[key]+=1
        if bucket=='operating' and tag['nature']=='INVESTMENT_INCOME':
            kind = tag.get('provent','other')
            income[kind]+=amount
            code = tag.get('asset')
            resolution = 'USER_IDENTIFIED' if code and tag['origin']=='MANUAL' else 'SUGGESTED' if code else 'UNKNOWN'
            identity = (code,resolution,kind,row['connection_id'])
            group = by_asset.setdefault(identity,{'asset':code,'resolution':resolution,'provent':kind,'institution':row['institution'],
                                                 'count':0,'value':Decimal(0),'last_date':row['date']})
            group['count']+=1
            group['value']+=amount
            group['last_date']=max(group['last_date'],row['date'])
            income_rows.append({'asset':code,'resolution':resolution,'provent':kind,'date':row['date'],
                                'institution':row['institution'],'value':_amount_text(amount)})
    complete = bank['coverage_state']=='COMPLETE' and pending==0 and not (
        buckets['settlement']['incoming'] is not None or buckets['settlement']['outgoing'] is not None
    )
    known = buckets['operating']
    incoming = known['incoming'] if known['incoming'] is not None else Decimal(0) if complete else None
    outgoing = known['outgoing'] if known['outgoing'] is not None else Decimal(0) if complete else None
    result = incoming-outgoing if incoming is not None and outgoing is not None else None
    totals = {}
    for month in automatic.values():
        for key,value in month.items():
            totals[key]=totals.get(key,Decimal(0))+value
    volumes = totals.get('applied'),totals.get('redeemed')
    totals['capital_flow'] = volumes[1]-volumes[0] if all(value is not None for value in volumes) else None
    return {
        'coverage':'COMPLETE_BANK_SCOPE' if complete else 'PARTIAL',
        'pending':pending, 'unresolved_scope':bank.get('unresolved_scope',0), 'known':_totals({'incoming':incoming,'outgoing':outgoing,'net':result}),
        'breakdown':[{'component':component,'direction':direction,'value':_amount_text(group['value']),'count':group['count']}
                     for (component,direction),group in sorted(breakdown.items())],
        'card_activity':{**card_amounts, **_totals({key:card_amounts[key] for key in ('purchases','credits')})},
        'bridge':{name:_totals({direction:buckets[name][direction] for direction in ('incoming','outgoing')})
                  for name in ('operating','capital','internal','settlement','pending')},
        'series':[{'date':day,'bucket':bucket,'direction':direction,'value':_amount_text(value)}
                  for (day,bucket,direction),value in sorted(series.items())],
        'automatic':{'value':_totals(totals),'counts':dict(automatic_counts),
                     'months':[{'month':month,**_totals(values)} for month,values in sorted(automatic.items())],
                     'pending':_totals(automatic_pending),'position':None,'return_state':'NOT_ESTABLISHED'},
        'income':{'value':_amount_text(sum(income.values(),Decimal(0))) if income else None,'by_kind':_totals(income),
                  'assets':[{**group,'value':_amount_text(group['value'])} for group in by_asset.values()],
                  'events':income_rows[:300], 'event_count':len(income_rows),
                  'months':_income_months(income_rows), 'scope':'IDENTIFIED_BANK_CREDITS'},
    }


def _income_months(events):
    months = defaultdict(lambda: defaultdict(lambda: Decimal(0)))
    for event in events:
        months[event['date'][:7]][event['provent']]+=Decimal(event['value'])
    return [{'month':month,'by_kind':_totals(kinds),'value':_amount_text(sum(kinds.values(),Decimal(0)))}
            for month,kinds in sorted(months.items())]


def masked_card_text(value):
    # Stored names may incorporate an account/card identifier; present at most a last-four hint.
    return re.sub(r'(?<!\d)(?:\d[ .-]?){8,}\d(?!\d)',lambda found:'•••• '+re.sub(r'\D','',found[0])[-4:],value or '')


def card_insights(accounts,current,views,currency,parse_amount,today):
    cards = []
    evidence = []
    for (cid,external),row in accounts.items():
        data = row['data']
        card_currency=data.get('currencyCode')
        if cid not in current or data.get('type')!='CREDIT' or (currency is not None and card_currency!=currency):
            continue
        credit = data.get('creditData') or {}
        status = credit.get('status')
        if status in ('BLOCKED','CANCELLED') or data.get('status') in ('CLOSED','INACTIVE'):
            continue
        lines = credit.get('disaggregatedCreditLimits') or []
        total_lines = [line for line in lines if line.get('creditLineLimitType')=='LIMITE_CREDITO_TOTAL']
        individual = [line for line in total_lines if line.get('consolidationType')=='INDIVIDUAL'
                      and line.get('usedAmountCurrencyCode')==line.get('limitAmountCurrencyCode')==card_currency
                      and line.get('isLimitFlexible') is False]
        usable = individual[0] if len(individual)==1 and len(total_lines)==1 else {}
        used = parse_amount(usable.get('usedAmount'))
        limit = parse_amount(usable.get('limitAmount')) if usable else parse_amount(credit.get('creditLimit'))
        available = parse_amount(usable.get('availableAmount')) if usable and usable.get('availableAmountCurrencyCode')==card_currency else parse_amount(credit.get('availableCreditLimit'))
        due = civil(credit.get('balanceDueDate'))
        collection = row.get('last_run_id')
        identity = usable.get('identificationNumber')
        line_identity = identity.strip() if usable and isinstance(identity,str) and identity.strip() else None
        account_number = data.get('number')
        balance_identity = account_number.strip() if isinstance(account_number,str) and re.fullmatch(
            r'[a-zA-Z0-9][a-zA-Z0-9.-]{7,79}',account_number.strip()) else None
        observed = civil(row['observed_at'])
        reference = civil(data.get('date')) or civil(data.get('updatedAt')) or observed
        balance = parse_amount(data.get('balance'))
        basis = 'USED_AMOUNT' if used is not None else 'ACCOUNT_BALANCE'
        candidate = used if used is not None else balance
        obligation = ('line',line_identity) if used is not None and line_identity else (
            ('account',balance_identity) if used is None and balance_identity else ('line',line_identity) if line_identity else None)
        confidence = (credit.get('holderType')=='MAIN' and obligation and collection and reference
                      and observed and reference <= today)
        if candidate is not None and candidate<0:
            candidate=None
        # Identifiers are compared locally and never sent in the projection.
        evidence.append((normalize(views[cid].institution),cid,obligation,reference,basis,candidate) if confidence else None)
        cards.append({'connection_id':cid,'account_id':external,'institution':views[cid].institution,
                      'name':masked_card_text(data.get('marketingName') or data.get('name')) or 'Cartão sem nome',
                      'brand':masked_card_text(credit.get('brand')), 'currency':card_currency, 'status':status,'holder':credit.get('holderType'),
                      'balance':_amount_text(parse_amount(data.get('balance'))),'used':_amount_text(used),
                      'limit':_amount_text(limit),'available':_amount_text(available),'utilization':_percent(used,limit),
                      'shared_or_unknown':not bool(usable), 'due':due, 'observed_at':row['observed_at'], 'reference_date':reference})
    if currency is None:
        return {'items':cards,'active_count':sum(card['status']=='ACTIVE' for card in cards),'count':len(cards)}
    known = [(index,item) for index,item in enumerate(evidence) if item and item[5] is not None]
    basis = 'USED_AMOUNT' if any(item[4]=='USED_AMOUNT' for _,item in known) else 'ACCOUNT_BALANCE'
    comparable = [(index,item) for index,item in known if item[4]==basis]
    most_recent = max((item[3] for _,item in comparable),default=None)
    repeated = Counter((item[0],item[2]) for item in evidence if item)
    connections_by_bank = defaultdict(set)
    for _,item in comparable:
        connections_by_bank[item[0]].add(item[1])
    included = []
    for index,card in enumerate(cards):
        item = evidence[index]
        reason = None
        if not item:
            reason = 'OBLIGATION_UNVERIFIED'
        elif repeated[item[0],item[2]]>1 or len(connections_by_bank[item[0]])>1:
            reason = 'OBLIGATION_OVERLAP'
        elif item[5] is None:
            reason = 'AMOUNT_UNAVAILABLE'
        elif item[4]!=basis:
            reason = 'DIFFERENT_BASIS'
        elif item[3]!=most_recent:
            reason = 'REFERENCE_DATE_MISMATCH'
        if len(cards)==1 and card['used'] is not None and Decimal(card['used'])>=0:
            candidate = Decimal(card['used'])
            reason = None
        else:
            candidate = item[5] if item else None
        card['consolidation_reason'] = reason
        if not reason:
            included.append(candidate)
    consolidation = sum(included,Decimal(0)) if included else None
    used = _amount_text(consolidation) if basis=='USED_AMOUNT' or (len(cards)==1 and cards[0]['used'] is not None) else None
    next_due = min((card['due'] for card in cards if card['due'] and card['due']>=today),default=None)
    return {'items':cards,'active_count':sum(card['status']=='ACTIVE' for card in cards),
            'count':len(cards),'used':used,'consolidated':_amount_text(consolidation),'basis':basis if consolidation is not None else None,
            'included_count':len(included),'limit':None,'utilization':None,'next_reported_due':next_due,
            'limit_state':'NOT_ESTABLISHED','bills_state':'NOT_ESTABLISHED'}
