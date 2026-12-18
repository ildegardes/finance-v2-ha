"""Canonical money allocation. Build whole facts before applying analytical filters."""
from collections import defaultdict
from dataclasses import dataclass, replace
from decimal import Decimal
from hashlib import sha256

from .open_finance_adjusted_sources import Source, ZERO, decimal_text
from .open_finance_classification import encode, money, normalize
from .open_finance_reconciliation import accepted_links

EFFECTIVE = ('salary','family_contribution','other_income','proceeds')
IN_GROUPS = {'SALARY':'salary','INCOME':'other_income','INVESTMENT_INCOME':'proceeds',
             'REDEMPTION':'withdrawals','CAPITAL_RETURN':'capital_returns'}
OUT_GROUPS = {'EXPENSE':'consumption','CHARGE':'consumption','TAX':'consumption','APPLICATION':'contributions'}
ADJUSTMENTS = {'ADJUSTMENT','REVERSAL','INVESTMENT_SETTLEMENT','AUTOMATIC_APPLICATION','AUTOMATIC_REDEMPTION',
               'SETTLEMENT','BORROWING','DEBT_PRINCIPAL','INTERNAL'}


@dataclass(frozen=True, slots=True)
class Fact:
    source: Source
    amount: Decimal
    group: str
    rule: str
    disposition: str = 'included'
    reason: str | None = None
    related: tuple = ()
    link: str | None = None

    def public(self):
        s = self.source
        ref = [list(ref) for ref in (s.ref,*self.related)]
        return {'id':sha256(encode([ref,self.rule,self.disposition,self.link]).encode()).hexdigest(),
                'sources':ref,'source_date':s.original_date,'appropriation_date':s.date,'direction':s.direction,
                'amount':decimal_text(self.amount),'currency':s.currency,'group':self.group,'nature':s.nature,
                'category':s.category,'category_id':s.category_id,'subcategory':s.subcategory,
                'subcategory_id':s.subcategory_id,'ticker':s.ticker,'connection_id':s.connection,
                'institution':s.institution,'institution_id':s.connector,'account_id':s.account,'card_id':s.card,
                'bill':list(s.bill) if s.bill else None,'installment':list(s.installment) if s.installment else None,
                'classification':s.classification,
                'reconciliation':'CONFIRMED' if self.link else 'UNLINKED','link_id':self.link,
                'rule':self.rule,'disposition':self.disposition,'reason':self.reason}


def _group(source):
    if source.classification.get('state')!='CLASSIFIED':
        return 'pending_'+source.direction
    if source.nature in ADJUSTMENTS:
        return 'adjustment_'+source.direction
    if source.nature=='CARD_PAYMENT':
        return 'pending_outgoing'
    # The optional suffix identifies the household member, never the matching key.
    if source.direction == 'incoming' and source.nature == 'INCOME':
        category = (source.category or '').replace('—', '-').replace('–', '-')
        if normalize(category.partition('-')[0]) == 'contribuicao familiar':
            return 'family_contribution'
    return (IN_GROUPS if source.direction=='incoming' else OUT_GROUPS).get(source.nature,'pending_'+source.direction)


def _classification_reason(source):
    if source.nature=='OWN_TRANSFER' and source.classification.get('state')=='CLASSIFIED':
        return 'PROVEN_OWN_TRANSFER'
    if source.classification.get('included') is False:
        return source.classification.get('exclusion_reason') or 'CLASSIFICATION_EXCLUDED'
    return None


def _quality(source):
    if source.amount is None:
        return 'AMOUNT_UNKNOWN'
    if source.currency is None:
        return 'CURRENCY_UNKNOWN'
    if source.original_date is None or source.date is None:
        return 'DATE_UNKNOWN'
    if source.direction not in ('incoming','outgoing'):
        return 'DIRECTION_UNKNOWN'
    if source.status!='POSTED':
        return 'NOT_POSTED' if source.status=='PENDING' else 'STATE_UNKNOWN'
    if source.ref[0]=='OF_TRANSACTION' and source.classification.get('product') not in ('BANK','CREDIT'):
        return 'ACCOUNT_PRODUCT_UNKNOWN'
    if not source.valid:
        return 'CLASSIFICATION_INELIGIBLE'
    return None


def _synthetic(bill, reason, category):
    return Source((*bill.ref,reason),None,bill.currency,'outgoing',None,bill.date,'POSTED','EXPENSE',category,
                  connection=bill.connection,institution=bill.institution,connector=bill.connector,
                  card=bill.card,bill=bill.ref,historical=bill.historical,
                  classification={'origin':'RECONCILIATION','state':'CLASSIFIED','participation':'DEFAULT','included':True})


def _append_disposition(out,source,amount,rule,reason=None,related=(),link=None,group=None):
    excluded = reason or _classification_reason(source)
    out.append(Fact(source,amount,group or _group(source),rule,'excluded' if excluded else 'included',excluded,related,link))


def _issue(issues, source, reason, **extra):
    issues.append((source,reason,extra))


def _card_date(source,snapshot,issues):
    if not source.card or source.ref[0]!='OF_TRANSACTION':
        return source
    if source.nature=='CARD_PAYMENT':
        # A movement on the card's own ledger is a payment observation, not a new purchase.
        return source
    bill = snapshot.bills.get(source.bill)
    if bill is None:
        _issue(issues,source,'CARD_BILL_UNPROVEN')
        return None
    if bill.date is None or bill.currency!=source.currency:
        _issue(issues,source,'CARD_BILL_DATE_OR_CURRENCY_UNPROVEN')
        return None
    return replace(source,date=bill.date)


def _card_value(source):
    if source.direction=='outgoing':
        return ZERO if _card_principal(source) else source.amount
    if source.nature=='REVERSAL' and source.classification.get('state')=='CLASSIFIED':
        return -source.amount
    return None


def _card_principal(source):
    return source.nature=='DEBT_PRINCIPAL' and source.classification.get('state')=='CLASSIFIED'


def _report_budget(snapshot, bill_totals, books, items, issues, diagnostics):
    """Derive each bill's represented principal from existing components and explicit evidence."""
    covered = {}
    for ref,bill in snapshot.bills.items():
        source = _synthetic(bill,'UNITEMIZED','Detalhes da fatura não importados')
        totals = bill_totals.get(ref)
        if totals is None:
            detail, charges, credits, unclear = ZERO,ZERO,ZERO,False
        else:
            detail, charges, credits, unclear = totals
        evidence = books.basis.get(ref)
        represented = detail
        basis = None
        residual_value = None
        if bill.date is None or bill.currency is None:
            _issue(issues,source,'BILL_DATE_OR_CURRENCY_UNPROVEN')
        elif ref[0]=='OF_BILL' and evidence:
            c = {key:money(value) for key,value in evidence['components'].items()}
            eligible = bill.total-c['previous_balance']-c['refinanced_principal']
            basis = eligible
            if unclear or charges>c['new_charges'] or credits>c['credits']:
                _issue(issues,source,'BILL_COMPONENTS_NEED_REVIEW')
            else:
                extra_charges = c['new_charges']-charges
                extra_credits = c['credits']-credits
                proposed = detail+extra_charges-extra_credits
                residual = eligible-proposed
                residual_value = residual
                if residual<0:
                    _issue(issues,source,'BILL_NEGATIVE_RESIDUAL',difference=decimal_text(residual))
                else:
                    link = evidence['link_id']
                    if extra_charges:
                        charge = _synthetic(bill,'CHARGES','Encargos novos de fatura')
                        _append_disposition(items,charge,extra_charges,'BILL_ATTESTED_CHARGES',related=(ref,),link=link)
                    if extra_credits:
                        credit = _synthetic(bill,'CREDITS','Créditos confirmados de fatura')
                        _append_disposition(items,credit,-extra_credits,'BILL_ATTESTED_CREDITS',related=(ref,),link=link)
                    if residual:
                        _append_disposition(items,source,residual,'BILL_RESIDUAL',related=(ref,),link=link)
                    represented = eligible
        elif ref[0]=='OF_BILL' and (bill.total is None or bill.total!=detail or unclear):
            _issue(issues,source,'BILL_RESIDUAL_UNPROVEN',detailed=decimal_text(detail),bill_total=decimal_text(bill.total))
        elif ref[0]=='LOCAL_INVOICE' and bill.total is not None and bill.total!=detail:
            _issue(issues,source,'LOCAL_BILL_TOTAL_DIFFERS',detailed=decimal_text(detail),bill_total=decimal_text(bill.total))
        covered[ref] = max(ZERO,represented)
        if diagnostics is not None:
            diagnostics[ref] = {'net_observed':detail,'observed_charges':charges,'observed_credits':credits,
                                'ambiguous':unclear,'eligible_basis':basis,'residual':residual_value,
                                'represented':covered[ref]}
    return covered


def build(snapshot,overrides=None,*,diagnose=False):
    if overrides:
        updated = dict(snapshot.sources)
        for key,value in overrides.items():
            ref = ('OF_TRANSACTION',*key)
            if ref in updated:
                updated[ref] = updated[ref].decision(value,snapshot.facts[ref])
        snapshot = replace(snapshot,sources=updated)
    books, links, stale = accepted_links(snapshot)
    items, issues = [],[]
    diagnostics = {} if diagnose else None
    prepared = {}
    bill_totals = defaultdict(lambda:[ZERO,ZERO,ZERO,False])
    transfers = {}
    payments = defaultdict(list)
    reversal_links = defaultdict(list)
    portability = {}
    remittances = {}
    external_balances = {}
    manual = []
    for link in links:
        kind = link['kind']
        if kind=='BILL_BASIS':
            continue
        left,right = tuple(link['left']),tuple(link.get('right',()))
        if kind=='OWN_TRANSFER':
            transfers[left],transfers[right] = (right,link['link_id']),(left,link['link_id'])
        elif kind=='MANUAL_IMPORT':
            manual.append((left,right,link))
        elif kind=='REVERSAL':
            reversal_links[left].append((right,link))
        elif kind=='SALARY_PORTABILITY':
            portability[right] = (left,link['link_id'])
        elif kind=='CROSS_CURRENCY_TRANSFER':
            remittances[left] = (right,link['link_id'])
        elif kind=='EXTERNAL_BALANCE_TRANSFER':
            external_balances[left] = link['link_id']
        else:
            payments[left].append((right,link))
    for s in snapshot.sources.values():
        reason = _quality(s)
        if reason:
            _issue(issues,s,reason)
            if s.bill in snapshot.bills:
                bill_totals[s.bill][3] = True
            continue
        dated = _card_date(s,snapshot,issues)
        if dated is None:
            if s.ref not in reversal_links:
                continue
            dated = s
        prepared[s.ref] = dated
        if dated.bill not in snapshot.bills or dated.nature=='CARD_PAYMENT':
            continue
        value = _card_value(dated)
        if value is None and dated.ref in reversal_links:
            value = -sum((money(link['amount']) for _,link in reversal_links[dated.ref]),ZERO)
        totals = bill_totals[dated.bill]
        if value is None:
            totals[3] = True
        else:
            # Verified exclusions still cover the itemization of a bill.
            totals[0] += value
            if value<0:
                totals[2] -= value
            elif dated.nature in ('CHARGE','TAX'):
                totals[1] += value
    used = defaultdict(lambda:ZERO)
    for left,right,link in manual:
        if left not in prepared or right not in prepared:
            continue
        imported, official = prepared[left],prepared[right]
        amount = money(link['amount'])
        recorded = money(link['manual_evidence']['recorded_amount']) if 'manual_evidence' in link else amount
        used[left] += amount
        used[right] += recorded
        authoritative = (imported if 'manual_evidence' in link and official.nature=='INCOME'
                         and imported.nature in ('SALARY','INVESTMENT_INCOME') else official)
        matched = replace(imported,nature=authoritative.nature,category=authoritative.category,
                          category_id=authoritative.category_id,subcategory=authoritative.subcategory,
                          subcategory_id=authoritative.subcategory_id,classification={**imported.classification,
                          'effective_origin':'OFFICIAL','state':'CLASSIFIED'})
        _append_disposition(items,matched,amount,'MANUAL_CONCILIATION',related=(right,),link=link['link_id'])
        items.append(Fact(official,recorded,_group(official),'MANUAL_DUPLICATE','suppressed',
                          'CONFIRMED_MANUAL_IMPORT',related=(left,),link=link['link_id']))
    # Payment capacity is determined before filters and independently of payment dates.
    budgets = _report_budget(snapshot,bill_totals,books,items,issues,diagnostics)
    open_attested_currencies = {snapshot.bills[ref].currency for ref in books.basis
                               if budgets.get(ref,ZERO)>books.used.get(ref,ZERO)}
    local_payment_budget = dict(budgets)
    for s in sorted(prepared.values(),key=lambda s:(s.date,s.ref)):
        if s.ref in transfers:
            target,link_id = transfers[s.ref]
            _append_disposition(items,s,s.amount,'OWN_TRANSFER','CONFIRMED_OWN_TRANSFER',(target,),link_id)
            continue
        if s.ref in portability:
            target,link_id = portability[s.ref]
            items.append(Fact(s,s.amount,'salary','SALARY_PORTABILITY_DUPLICATE','suppressed',
                              'SALARY_RECORDED_AT_ORIGIN',(target,),link_id))
            continue
        if s.ref in remittances:
            target,link_id = remittances[s.ref]
            items.append(Fact(s,s.amount,'contributions','CONFIRMED_EXTERNAL_CONTRIBUTION','included',
                              'BROKER_CASH_TRANSFER_VERIFIED',(target,),link_id))
            continue
        if s.ref in external_balances:
            excluded = _classification_reason(s)
            items.append(Fact(s,s.amount,'adjustment_'+s.direction,'EXTERNAL_BALANCE_TRANSFER',
                              'excluded' if excluded else 'included','EXTERNAL_STATEMENT_NOT_OBSERVED',
                              link=external_balances[s.ref]))
            _issue(issues,s,'EXTERNAL_BALANCE_PARTIAL_COVERAGE')
            continue
        if s.nature=='OWN_TRANSFER' and s.classification.get('state')=='CLASSIFIED':
            _issue(issues,s,'OWN_TRANSFER_COUNTERPART_UNOBSERVED')
        amount = s.amount-used[s.ref]
        if not amount:
            continue
        if _classification_reason(s):
            _append_disposition(items,s,amount,'CLASSIFICATION')
            continue
        for original,link in reversal_links.get(s.ref,()):
            target = prepared.get(original)
            if not target:
                continue
            allocated = money(link['amount'])
            amount -= allocated
            corrected = replace(s,direction='outgoing',nature='REVERSAL',category=target.category,
                                category_id=target.category_id,subcategory=target.subcategory,
                                subcategory_id=target.subcategory_id)
            group = 'consumption' if target.nature in ('EXPENSE','CHARGE','TAX') else _group(target)
            _append_disposition(items,corrected,-allocated,'CONFIRMED_REVERSAL',related=(original,),
                                link=link['link_id'],group=group)
        if not amount:
            continue
        if s.nature=='REVERSAL':
            _issue(issues,s,'REVERSAL_COUNTERPART_UNPROVEN',amount=decimal_text(amount))
        for bill,link in payments.get(s.ref,()):
            capacity = budgets.get(bill,ZERO)
            allocation = money(link['amount'])
            covered = min(allocation,capacity,amount)
            if covered:
                budgets[bill] -= covered
                amount -= covered
                items.append(Fact(s,covered,'pending_outgoing','BILL_PAYMENT_DUPLICATE','suppressed',
                                  'BILL_AMOUNT_REPRESENTED',related=(bill,),link=link['link_id']))
            if external:=link.get('external_card'):
                if amount:
                    estimate = replace(s,date=external['due_date'],nature='EXPENSE',category='Cartão externo estimado',
                                       category_id=None,subcategory=None,subcategory_id=None)
                    _append_disposition(items,estimate,amount,'EXTERNAL_CARD_ESTIMATED_CONSUMPTION',
                                        related=(bill,),link=link['link_id'],group='consumption')
                    _issue(issues,estimate,'EXTERNAL_CARD_PARTIAL_COVERAGE',amount=decimal_text(amount))
                    amount = ZERO
            elif covered < allocation:
                statement = snapshot.bills.get(bill)
                detail,charges,credits,unclear = bill_totals[bill]
                _issue(issues,s,'BILL_PAYMENT_COVERAGE_GAP',link_id=link['link_id'],bill=list(bill),
                       allocated=decimal_text(allocation),suppressed=decimal_text(covered),
                       amount=decimal_text(allocation-covered),payment_gross=decimal_text(s.amount),
                       statement_due=statement.date if statement else None,
                       statement_total=decimal_text(statement.total) if statement else None,
                       observed_net=decimal_text(detail),observed_purchases=decimal_text(detail+credits-charges),
                       observed_charges=decimal_text(charges),
                       observed_credits=decimal_text(credits),available_coverage=decimal_text(capacity),
                       financial_coverage='PARTIAL_OR_UNPROVEN',unresolved_detail=unclear)
        if s.ref[0]=='LOCAL_INVOICE_PAYMENT':
            covered = min(amount,local_payment_budget.get(s.bill,ZERO))
            if covered:
                amount -= covered
                local_payment_budget[s.bill] -= covered
                items.append(Fact(s,covered,'pending_outgoing','OFFICIAL_BILL_PAYMENT_DUPLICATE','suppressed',
                                  'OFFICIAL_BILL_AMOUNT_REPRESENTED',related=(s.bill,)))
        if not amount:
            continue
        if s.ref[0]=='OF_TRANSACTION' and s.card and s.nature=='CARD_PAYMENT' and s.classification.get('state')=='CLASSIFIED':
            items.append(Fact(s,amount,'adjustment_outgoing','CARD_LEDGER_SETTLEMENT','suppressed',
                              'PROVEN_CARD_SIDE_OBSERVATION',related=(s.bill,) if s.bill else ()))
            continue
        if s.card and _card_principal(s):
            items.append(Fact(s,amount,'adjustment_outgoing','CARD_PRINCIPAL_OBSERVATION','suppressed',
                              'FINANCED_PRINCIPAL_ALREADY_APPROPRIATED',related=(s.bill,) if s.bill else ()))
            continue
        if s.nature=='CARD_PAYMENT' or s.ref in payments:
            if s.is_bank and s.ref not in payments and s.currency in open_attested_currencies:
                _issue(issues,s,'PAYMENT_RESIDUAL_LINK_UNPROVEN',amount=decimal_text(amount))
                continue
            _append_disposition(items,s,amount,'PAYMENT_FALLBACK',group='pending_outgoing')
            _issue(issues,s,'PAYMENT_FALLBACK_UNPROVEN',amount=decimal_text(amount))
            if s.reversed_on:
                reversal = replace(s,ref=(*s.ref,'REVERSAL'),date=s.reversed_on,nature='REVERSAL')
                _append_disposition(items,reversal,-amount,'OFFICIAL_PAYMENT_REVERSAL',related=(s.ref,),group='pending_outgoing')
            continue
        if s.card and s.direction=='incoming':
            if _card_value(s) is None:
                _append_disposition(items,s,amount,'CARD_CREDIT_PENDING',group='pending_incoming')
                _issue(issues,s,'CARD_CREDIT_KIND_UNPROVEN')
                continue
            credit = replace(s,direction='outgoing')
            _append_disposition(items,credit,-amount,'CARD_REVERSAL_AT_DUE',group='consumption',related=(s.bill,))
            continue
        rule = 'CARD_BILL_DUE' if s.bill else 'BANK_POSTED' if s.is_bank else 'OFFICIAL_EVENT'
        if s.nature=='INVESTMENT_SETTLEMENT' and s.classification.get('state')=='CLASSIFIED':
            rule = 'INVESTMENT_SETTLEMENT_COMPONENTS_UNPROVEN'
        _append_disposition(items,s,amount,rule,related=(s.bill,) if s.bill else ())
        if s.reversed_on:
            reversal = replace(s,ref=(*s.ref,'REVERSAL'),date=s.reversed_on,nature='REVERSAL')
            _append_disposition(items,reversal,-amount,'OFFICIAL_REVERSAL',related=(s.ref,),group=_group(s))
    snapshot.guard()
    return items,issues,stale,diagnostics,links
