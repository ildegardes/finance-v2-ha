"""Public, versioned adjusted projection. HTTP is separate from the legacy analytics."""
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext
from heapq import nlargest
import json
import re

from .open_finance_adjusted_facts import _group, _synthetic, build
from .open_finance_adjusted_sources import PROJECTION_SECONDS, ZERO, currency_code, decimal_text, load_snapshot
from .open_finance_classification import NATURES
from .open_finance_query import read_view
from .open_finance_reconciliation import accepted_links, invalid, snapshot_token

EFFECTIVE = ('salary','other_income','proceeds')
GROUPS = (*EFFECTIVE,'withdrawals','capital_returns','consumption','contributions','adjustment_incoming',
          'adjustment_outgoing','pending_incoming','pending_outgoing')
PARAMS = {'start','end','currency','connection_id','institution','account_id','card_id','category_id','category',
          'subcategory_id','subcategory','nature','ticker','group','history','page','page_size','disposition','diagnostics','view','snapshot','direction'}


@dataclass(frozen=True)
class Filters:
    start: str
    end: str
    conditions: dict
    history: bool
    page: int
    page_size: int
    disposition: str
    diagnostics: bool
    view: str = "full"
    expected_snapshot: str | None = None

    @classmethod
    def from_query(cls,query):
        if set(query)-PARAMS or any(not isinstance(values,list) or len(values)!=1 or not isinstance(values[0],str)
                                   or not values[0] or len(values[0])>200 or not values[0].isprintable()
                                   for values in query.values()):
            invalid()
        filters = {key:values[0] for key,values in query.items()}
        start,end = (filters.pop(key,'') for key in ('start','end'))
        try:
            if not all(len(day)==10 and date.fromisoformat(day).isoformat()==day for day in (start,end)) or start>end:
                invalid('INVALID_PERIOD')
        except ValueError:
            invalid('INVALID_PERIOD')
        history = filters.pop('history','0')
        disposition = filters.pop('disposition','all')
        diagnostics = filters.pop('diagnostics','0')
        view = filters.pop('view','full')
        expected = filters.pop('snapshot',None)
        if (view not in ('full','cards','facts') or diagnostics=='1' and view=='facts'
            or expected is not None and (view!='facts' or not re.fullmatch(r'[0-9a-f]{64}',expected))
            or 'direction' in filters and filters['direction'] not in ('incoming','outgoing')):
            invalid()
        if diagnostics not in ('0','1'):
            invalid()
        if history not in ('0','1') or disposition not in ('all','included','excluded','suppressed'):
            invalid()
        page,size = (filters.pop(key,default) for key,default in (('page','1'),('page_size','50')))
        if not all(re.fullmatch(r'[1-9][0-9]{0,7}',value) for value in (page,size)) or int(size)>200:
            invalid('INVALID_PAGINATION')
        filters['currency'] = filters.get('currency','all')
        if filters['currency']!='all' and not currency_code(filters['currency']):
            invalid()
        for key in ('account_id','card_id'):
            if key in filters and not re.fullmatch(r'local:[1-9][0-9]{0,18}',filters[key]) and 'connection_id' not in filters:
                invalid('INVALID_FILTER_COMBINATION')
        if 'nature' in filters and filters['nature'] not in NATURES or 'group' in filters and filters['group'] not in GROUPS:
            invalid()
        return cls(start,end,filters,history=='1',int(page),int(size),disposition,diagnostics=='1',view,expected)

    def matches(self,s,group=None,*,original=False,unknown=False):
        if s.historical and not self.history:
            return False
        day = s.original_date if original else s.date
        if day is None and not unknown or day is not None and not self.start<=day<=self.end:
            return False
        for key,value in self.conditions.items():
            if key=='currency':
                if value!='all' and s.currency!=value and (s.currency is not None or not unknown):
                    return False
            elif key=='institution':
                if value not in (s.institution,s.connector):
                    return False
            elif key=='group':
                if group!=value and not unknown:
                    return False
            elif key in ('category','subcategory'):
                if (getattr(s,key) or '__missing__')!=value:
                    return False
            elif key in ('category_id','subcategory_id'):
                if str(getattr(s,key) or '')!=value:
                    return False
            elif getattr(s,'connection' if key=='connection_id' else 'account' if key=='account_id'
                         else 'card' if key=='card_id' else key)!=value:
                return False
        return True


class Totals:
    def __init__(self):
        self.groups = defaultdict(lambda:ZERO)
        self.breakdown = defaultdict(lambda:ZERO)
        self.by_disposition = defaultdict(lambda:ZERO)
        self.counts = Counter()

    def add(self,fact):
        self.counts[fact.disposition] += 1
        self.by_disposition[(fact.disposition,fact.source.direction)] += fact.amount
        if fact.rule=='EXTERNAL_BALANCE_TRANSFER':
            self.breakdown['external_balance_'+fact.source.direction] += fact.amount
        if fact.disposition=='included':
            self.groups[fact.group] += fact.amount
            if fact.group=='consumption':
                self.breakdown['gross_consumption' if fact.amount>=ZERO else 'consumption_credits'] += abs(fact.amount)
            if fact.source.nature=='TAX':
                self.breakdown['taxes'] += fact.amount
            if fact.source.nature=='INVESTMENT_SETTLEMENT':
                self.breakdown['investment_settlements_'+fact.source.direction] += fact.amount
            if fact.rule=='CONFIRMED_EXTERNAL_CONTRIBUTION':
                self.breakdown['external_contributions'] += fact.amount
            if fact.rule=='EXTERNAL_CARD_ESTIMATED_CONSUMPTION':
                self.breakdown['estimated_external_card_consumption'] += fact.amount
            if fact.source.nature=='REVERSAL' and fact.group!='consumption':
                self.breakdown['reversals_outside_consumption'] += fact.amount
        elif fact.rule=='OWN_TRANSFER':
            self.breakdown['reconciled_transfers_'+fact.source.direction] += fact.amount
        elif fact.rule=='BILL_PAYMENT_DUPLICATE':
            self.breakdown['reconciled_bill_payments'] += fact.amount

    def public(self):
        receipts = sum((self.groups[name] for name in EFFECTIVE),ZERO)
        consumption = self.groups['consumption']
        savings = receipts-consumption
        contributions = self.groups['contributions']
        incoming,outgoing = (self.by_disposition[('included',direction)] for direction in ('incoming','outgoing'))
        def ratio(amount):
            return {'state':'AVAILABLE','value':decimal_text(amount/receipts)} if receipts>0 else {'state':'NOT_APPLICABLE','value':None}
        return {'adjusted_incoming':decimal_text(incoming),'adjusted_outgoing':decimal_text(outgoing),
                'effective_income':decimal_text(receipts),'net_consumption':decimal_text(consumption),
                'gross_contributions':decimal_text(contributions),
                'withdrawals':decimal_text(self.groups['withdrawals']),
                'capital_returns':decimal_text(self.groups['capital_returns']),
                'pending_incoming':decimal_text(self.groups['pending_incoming']),
                'pending_outgoing':decimal_text(self.groups['pending_outgoing']),
                'adjustment_incoming':decimal_text(self.groups['adjustment_incoming']),
                'adjustment_outgoing':decimal_text(self.groups['adjustment_outgoing']),
                'available_result':decimal_text(incoming-outgoing),'saving_capacity':decimal_text(savings),
                'net_contributions':decimal_text(contributions-self.groups['withdrawals']-self.groups['capital_returns']),
                'investment_rate':ratio(contributions),'consumption_rate':ratio(consumption),'saving_rate':ratio(savings),
                'rates_denominator':'effective_income','counts':dict(self.counts),
                'breakdown':{key:decimal_text(value) for key,value in self.breakdown.items()},
                'totals_by_disposition':{status:{direction:decimal_text(self.by_disposition[(status,direction)])
                                               for direction in ('incoming','outgoing')}
                                         for status in ('included','excluded','suppressed')},
                'by_group':{key:decimal_text(self.groups[key]) for key in GROUPS}}


def _hierarchy(facts):
    values = defaultdict(lambda:ZERO)
    counts = Counter()
    for fact in facts:
        if fact.disposition!='included':
            continue
        s = fact.source
        key = (s.currency,s.direction,fact.group,s.category_id,s.category,s.subcategory_id,s.subcategory)
        values[key] += fact.amount
        counts[key] += 1
    ordered = sorted(values,key=lambda key:(key[0],key[1],key[2],-abs(values[key]),str(key[3:])))
    groups = []
    for key in ordered[:2000]:
        currency,direction,group,category_id,category,subcategory_id,subcategory = key
        if group in EFFECTIVE:
            denominator = 'effective_income'
        elif group=='consumption':
            denominator = 'net_consumption'
        else:
            denominator = 'adjusted_'+direction
        children = {'currency':currency,'group':group}
        if category_id:
            children['category_id'] = str(category_id)
        else:
            children['category'] = category or '__missing__'
        if subcategory_id:
            children['subcategory_id'] = str(subcategory_id)
        else:
            children['subcategory'] = subcategory or '__missing__'
        groups.append({'currency':currency,'direction':direction,'group':group,'category_id':category_id,
                       'category':category,'subcategory_id':subcategory_id,'subcategory':subcategory,
                       'amount':decimal_text(values[key]),'count':counts[key],'denominator':denominator,
                       'drilldown':children})
    parents = defaultdict(lambda:[ZERO,0])
    for key,value in values.items():
        parents[key[:5]][0] += value
        parents[key[:5]][1] += counts[key]
    categories = []
    for key in sorted(parents,key=lambda key:(key[0],key[1],key[2],-abs(parents[key][0]),str(key[3:])))[:2000]:
        currency,direction,group,category_id,category = key
        value,count = parents[key]
        filter_key = 'category_id' if category_id else 'category'
        categories.append({'currency':currency,'direction':direction,'group':group,'category_id':category_id,
                           'category':category,'amount':decimal_text(value),'count':count,
                           'drilldown':{'currency':currency,'group':group,filter_key:str(category_id or category or '__missing__')}})
    return {'items':groups,'total':len(ordered),'truncated':len(ordered)>len(groups),
            'categories':categories,'category_total':len(parents),'categories_truncated':len(parents)>len(categories)}


def _coverage(snapshot,filters):
    # Collection status alone cannot demonstrate complete observed history for a date range.
    scope = filters.conditions
    rows = [row for row in snapshot.coverage
            if (not scope.get('connection_id') or row['connection_id']==scope['connection_id'])
            and (filters.history or snapshot.connections[row['connection_id']].enabled
                 and not snapshot.connections[row['connection_id']].historical)
            and (not scope.get('account_id') or row['account_id']==scope['account_id'])
            and (not scope.get('card_id') or row['account_id']==scope['card_id'])]
    return {'state':'PARTIAL_OR_UNPROVEN' if rows else 'UNPROVEN',
            'collection_counts':dict(Counter(row['state'] for row in rows)),'collection':rows[:500],
            'collection_total':len(rows),'period_completeness_established':False}


def report(snapshot,filters,overrides=None,*,include_detail=True,prepared=None):
    with localcontext() as context:
        context.prec = 96
        return _report(snapshot,filters,overrides,include_detail=include_detail,prepared=prepared)


def _report(snapshot,filters,overrides,*,include_detail,prepared=None):
    if include_detail and filters.view=='facts':
        return _facts_view(snapshot,filters)
    detail = include_detail and filters.diagnostics
    facts,issues,stale,clinic,links = prepared if prepared is not None else build(snapshot,overrides,diagnose=detail)
    visible = [fact for fact in facts if fact.source.date<=snapshot.today and filters.matches(fact.source,fact.group)]
    selected_issues = [(s,reason,extra) for s,reason,extra in issues if filters.matches(s,unknown=True)
                       and (s.date is None or s.date<=snapshot.today)]
    def visible_reference(ref):
        key = tuple(ref)
        source = snapshot.sources.get(key)
        if source is None and key in snapshot.bills:
            source = _synthetic(snapshot.bills[key],'BASIS','Composição da fatura')
        return source is not None and filters.matches(source,unknown=True)
    selected_stale = [entry for entry in stale if any(visible_reference(ref) for ref in entry['sources'])]
    totals = defaultdict(Totals)
    gross = defaultdict(lambda:ZERO)
    bank_ignored = defaultdict(lambda:ZERO)
    bank_suppressed = defaultdict(lambda:ZERO)
    monthly = defaultdict(Totals)
    for fact in visible:
        s = fact.source
        totals[s.currency].add(fact)
        if include_detail:
            monthly[(s.currency,s.date[:7])].add(fact)
        if s.is_bank and fact.disposition=='excluded':
            bank_ignored[(s.currency,s.direction)] += fact.amount
        if s.is_bank and fact.disposition=='suppressed':
            bank_suppressed[(s.currency,s.direction)] += fact.amount
    gross_sources = []
    for s in snapshot.sources.values():
        if (s.is_bank and s.status=='POSTED' and s.currency and s.amount is not None and s.original_date
            and s.original_date<=snapshot.today and s.direction in ('incoming','outgoing')
            and filters.matches(s,_group(s),original=True)):
            gross[(s.currency,s.direction)] += s.amount
            if detail:
                gross_sources.append(s)
            totals[s.currency]
    result = {}
    for currency,data in sorted(totals.items()):
        result[currency] = data.public()
        for name,book in (('bank_gross',gross),('bank_ignored',bank_ignored),('bank_suppressed',bank_suppressed)):
            result[currency][name] = {direction:decimal_text(book[(currency,direction)]) for direction in ('incoming','outgoing')}
    coverage = _coverage(snapshot,filters)
    out = {'contract':'FINANCE-ADJUSTED/1','basis':'APPROPRIATION','as_of':snapshot.today,
           'filters':{'start':filters.start,'end':filters.end,**filters.conditions,'history':filters.history},
           'currencies':result,'coverage':coverage,
           'quality':{'count':len(selected_issues),'by_reason':dict(Counter(reason for _,reason,_ in selected_issues)),
                      'stale_link_count':len(selected_stale)}}
    if include_detail:
        matching = visible if filters.disposition=='all' else [f for f in visible if f.disposition==filters.disposition]
        start = (filters.page-1)*filters.page_size
        stop = start+filters.page_size
        out.update(snapshot=snapshot_token(snapshot),hierarchy=_hierarchy(visible),
                   months=[{'currency':currency,'month':month,'totals':data.public()}
                           for (currency,month),data in sorted(monthly.items())],
                   total=len(matching),page=filters.page,page_size=filters.page_size,
                   has_more=stop<len(matching),
                   items=[] if filters.view=='cards' else [_traced(fact,snapshot) for fact in _page_facts(matching,start,stop)])
        if filters.view=='cards':
            out['cards'] = _cards(result,out['hierarchy'],visible)
        out['quality'].update(items=[{'sources':[list(s.ref)],'source_date':s.original_date,'date':s.date,
                                    'amount':decimal_text(s.amount),'currency':s.currency,'reason':reason,**extra}
                                   for s,reason,extra in selected_issues[:100]],
                              stale_links=selected_stale[:100],sample_limit=100)
    if detail:
        from .open_finance_adjusted_diagnostics import diagnose
        out['diagnostics'] = diagnose(snapshot,filters,clinic,links,visible,facts,issues,gross_sources,result)
    snapshot.guard()
    return out


def _cards(currencies,hierarchy,facts):
    by_group = Counter()
    excluded = defaultdict(lambda:[ZERO,0])
    for fact in facts:
        source = fact.source
        if fact.disposition=='included':
            by_group[(source.currency,source.direction,fact.group)] += 1
        elif fact.disposition=='excluded':
            bucket = excluded[(source.currency,source.direction)]
            bucket[0] += fact.amount
            bucket[1] += 1
    def rate(amount,denominator,totals):
        base = Decimal(totals[denominator])
        return decimal_text(Decimal(amount)/base) if base>ZERO else None
    for collection in ('categories','items'):
        for node in hierarchy[collection]:
            group,direction = node['group'],node['direction']
            denominator = ('effective_income' if group in EFFECTIVE else
                           'net_consumption' if group=='consumption' else 'adjusted_'+direction)
            node['denominator'] = denominator
            node['ratio'] = rate(node['amount'],denominator,currencies[node['currency']])
            node['drilldown']['direction'] = node['direction']
    incoming = (*EFFECTIVE,'withdrawals','capital_returns','adjustment_incoming','pending_incoming')
    outgoing = ('consumption','contributions','adjustment_outgoing','pending_outgoing')
    cards = []
    for currency,totals in currencies.items():
        for direction,groups in (('incoming',incoming),('outgoing',outgoing)):
            total_key = 'adjusted_'+direction
            ignored,ignored_count = excluded[(currency,direction)]
            rows = []
            for group in groups:
                denominator = 'effective_income' if group in EFFECTIVE else total_key
                amount = totals['by_group'][group]
                rows.append({'group':group,'amount':amount,'count':by_group[(currency,direction,group)],
                             'denominator':denominator,'ratio':rate(amount,denominator,totals)})
            cards.append({'currency':currency,'direction':direction,'total':totals[total_key],
                          'effective_income':totals['effective_income'] if direction=='incoming' else None,
                          'groups':rows,'excluded_amount':decimal_text(ignored),'excluded_count':ignored_count})
    return cards


def _facts_view(snapshot,filters):
    token = snapshot_token(snapshot)
    if filters.expected_snapshot is not None and token!=filters.expected_snapshot:
        invalid('PROJECTION_STALE',409)
    facts,*_ = build(snapshot)
    matching = [fact for fact in facts if fact.source.date<=snapshot.today
                and (filters.disposition=='all' or fact.disposition==filters.disposition)
                and filters.matches(fact.source,fact.group)]
    amounts = defaultdict(lambda:ZERO)
    for item in matching:
        amounts[item.source.currency] += item.amount
    start = (filters.page-1)*filters.page_size
    stop = start+filters.page_size
    output = {'contract':'FINANCE-ADJUSTED/1','basis':'APPROPRIATION','snapshot':token,
              'totals':{currency:decimal_text(amount) for currency,amount in sorted(amounts.items())},
              'total':len(matching),'page':filters.page,'page_size':filters.page_size,
              'has_more':stop<len(matching),'items':[]}
    for fact in _page_facts(matching,start,stop):
        item = _traced(fact,snapshot)
        source = snapshot.sources.get(fact.source.ref)
        if source is not None and source.ref[0]=='OF_TRANSACTION' and not source.historical:
            item['movement'] = {'connection_id':source.connection,'account_id':source.account,
                                'external_id':source.ref[3],'institution':source.institution,
                                'product':source.classification['product'],'direction':source.direction,
                                'description':source.description,'date':source.original_date,
                                'amount':decimal_text(source.amount),'currency':source.currency,
                                'classification':source.classification,
                                'classification_contract':source.classification}
        output['items'].append(item)
    snapshot.guard()
    return output


def _page_facts(facts,start,stop):
    if start>=len(facts):
        return []
    def order(fact):
        return fact.source.date,fact.source.ref,fact.rule,fact.link or ''
    if stop*8<len(facts):
        return nlargest(stop,facts,key=order)[start:]
    return sorted(facts,key=order,reverse=True)[start:stop]


def _traced(fact,snapshot):
    source=fact.source
    bill=snapshot.bills.get(source.bill)
    if bill is None:
        bill=next((snapshot.bills[ref] for ref in fact.related if ref in snapshot.bills),None)
    original=snapshot.sources.get(source.ref,source).amount
    if original is None and bill is not None and source.ref[:len(bill.ref)]==bill.ref:
        original=bill.total
    return {**fact.public(),'original_amount':decimal_text(original),'invoice_due_date':bill.date if bill else None}


def overview(db,settings,query,today):
    """Build the two periods from one set of adjusted facts."""
    from dataclasses import replace
    if set(query)!={'start','end','currency'}:
        invalid()
    filters = Filters.from_query({**query,'view':['cards']})
    start = date.fromisoformat(filters.start)
    if start.day!=1 or filters.start[:7]!=filters.end[:7] or filters.end>str(today):
        invalid('INVALID_PERIOD')
    year,index = divmod(start.year*12+start.month-6,12)
    if year<1:
        invalid('INVALID_PERIOD')
    with read_view(db,seconds=PROJECTION_SECONDS) as deadline, localcontext() as ctx:
        ctx.prec = 96
        snapshot = load_snapshot(db,settings,today,deadline)
        facts = build(snapshot)
        current = report(snapshot,filters,prepared=facts)
        history = report(snapshot,replace(filters,start=date(year,index+1,1).isoformat()),prepared=facts)
        return {**{k:current[k] for k in ('snapshot','currencies','filters','coverage','hierarchy','as_of')},
                'contract':'FINANCE-ADJUSTED-OVERVIEW/1','months':history['months']}


def query_report(db,settings,query,today):
    filters = Filters.from_query(query)
    with read_view(db,seconds=PROJECTION_SECONDS) as deadline:
        snapshot = load_snapshot(db,settings,today,deadline)
        output = report(snapshot,filters)
        if filters.diagnostics:
            from .open_finance_audit_evidence import brokerage, brokerage_balances, patrimonial_scope
            _,links,_ = accepted_links(snapshot)
            output['patrimonial_scope'] = patrimonial_scope(snapshot,filters,links,
                brokerage(db,filters,snapshot.today),brokerage_balances(db,filters,snapshot.today))
        return output


def _affected_dates(snapshot, plan):
    selected = {('OF_TRANSACTION',*entry[0]) for entry in plan}
    related = set(selected)
    related.update(snapshot.sources[ref].bill for ref in selected if ref in snapshot.sources and snapshot.sources[ref].bill)
    for row in snapshot.links:
        link = row['definition']
        refs = {tuple(link[side]) for side in ('left','right') if side in link}
        if selected & refs:
            related.update(refs)
    bills = related & snapshot.bills.keys()
    for row in snapshot.links:
        link = row['definition']
        if link['kind']=='BILL_PAYMENT' and tuple(link['right']) in bills:
            related.add(tuple(link['left']))
    dates = set()
    for ref in related:
        source = snapshot.sources.get(ref) or snapshot.bills.get(ref)
        if source and source.date:
            dates.add(source.date)
    # Represented bill principal can affect bank payments whose fallback is
    # pending allocation in that currency, including payments on another day.
    bill_currencies = {snapshot.bills[ref].currency for ref in bills}
    dates.update(source.date for source in snapshot.sources.values() if source.date and source.is_bank
                 and source.nature=='CARD_PAYMENT' and source.currency in bill_currencies)
    return dates


def financial_preview(db, settings, today, scope, plan, filters=None, deadline=None, *, token_only=False,
                      include_affected_dates=False):
    """Two evaluations over the very same observations and allocation history."""
    values = {'start':scope['start'],'end':scope['end'],'currency':'all' if scope['currency']=='ALL' else scope['currency'],
              'history':'1' if scope['history'] else '0'}
    if filters is not None:
        if not isinstance(filters,dict):
            invalid()
        if filters.keys() & {'view','snapshot'}:
            invalid()
        values.update(filters)
    filters = Filters.from_query({key:[value] for key,value in values.items()})
    overrides = {} if token_only else {entry[0]:json.loads(entry[-1]) for entry in plan}
    snapshot = load_snapshot(db,settings,today,deadline,retain_facts=overrides)
    if include_affected_dates:
        days = _affected_dates(snapshot,plan) | {filters.start,filters.end}
        values.update(start=min(days),end=max(days))
        filters = Filters.from_query({key:[value] for key,value in values.items()})
    result = {'basis':'ADJUSTED_PROJECTION','snapshot':snapshot_token(snapshot),'filters':values}
    if not token_only:
        result.update(before=report(snapshot,filters,include_detail=False),
                      after=report(snapshot,filters,overrides,include_detail=False))
    snapshot.guard()
    return result
