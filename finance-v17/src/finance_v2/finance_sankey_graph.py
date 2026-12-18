"""Conserved graph and signed balances for FINANCE-SANKEY/1."""
from collections import defaultdict
from decimal import Decimal, localcontext

from .open_finance_adjusted import EFFECTIVE
from .open_finance_adjusted_sources import ZERO, decimal_text

CONTRACT = 'FINANCE-SANKEY/1'
INCOMING = (*EFFECTIVE, 'withdrawals', 'capital_returns', 'adjustment_incoming', 'pending_incoming')
OUTGOING = ('consumption', 'contributions', 'adjustment_outgoing', 'pending_outgoing')
LABELS = {
    'salary': 'Salários', 'family_contribution': 'Contribuição familiar', 'other_income': 'Outras receitas', 'proceeds': 'Proventos',
    'withdrawals': 'Resgates', 'capital_returns': 'Restituições de capital',
    'adjustment_incoming': 'Ajustes de entrada', 'pending_incoming': 'Entradas pendentes',
    'consumption': 'Consumo líquido', 'contributions': 'Aportes brutos',
    'adjustment_outgoing': 'Ajustes de saída', 'pending_outgoing': 'Saídas pendentes',
    'effective_income': 'Receitas efetivas', 'adjusted_incoming': 'Entradas ajustadas',
    'adjusted_outgoing': 'Saídas ajustadas', 'saving_capacity': 'Capacidade de poupança',
    'available_result': 'Variação líquida de caixa', 'funding': 'Déficit econômico',
    'consumption_credit': 'Crédito líquido de consumo',
}


def ratio(value, base):
    with localcontext() as context:
        context.prec = 96
        return decimal_text(value / base) if base > ZERO else None


def node(key, amount, currency, kind, column, *, label=None, denominator=None, base=None,
         count=None, selection=None, tone=None, category_id=None, subcategory_id=None):
    return {
        'id': key, 'label': label or LABELS[key], 'amount': decimal_text(amount),
        'currency': currency, 'kind': kind, 'column': column, 'tone': tone or 'income',
        'denominator': denominator, 'denominator_amount': decimal_text(base),
        'ratio': ratio(amount, base) if base is not None else None,
        'count': count, 'selection': selection, 'group': selection.get('group') if selection else None,
        'category_id': category_id, 'subcategory_id': subcategory_id,
    }


def edge(source, target, amount, semantics, signed=None):
    return {'source': source, 'target': target, 'amount': decimal_text(amount),
            'signed_amount': decimal_text(amount if signed is None else signed), 'semantics': semantics}


def conserved(nodes, edges):
    balances = defaultdict(Decimal)
    for link in edges:
        amount = Decimal(link['amount'])
        if amount < ZERO:
            return False
        balances[link['source']] -= amount
        balances[link['target']] += amount
    return all(balances[item['id']] == ZERO for item in nodes if item['kind'] == 'junction')


def financial_graph(currency, totals, counts, view):
    with localcontext() as context:
        context.prec = 96
        return _financial_graph(currency, totals, counts, view)


def _financial_graph(currency, totals, counts, view):
    economic = view == 'economic'
    income_key, result_key = ('effective_income', 'saving_capacity') if economic else (
        'adjusted_incoming', 'available_result')
    income = Decimal(totals[income_key])
    result = Decimal(totals[result_key])
    groups = {key: Decimal(value) for key, value in totals['by_group'].items()}
    input_groups = EFFECTIVE if economic else INCOMING
    output_groups = ('consumption',) if economic else OUTGOING
    outgoing = sum((groups[group] for group in output_groups), ZERO)
    nodes, edges = [], []

    def add(key, value, kind, column, tone='income', denominator=None, base=None, group=None):
        nodes.append(node(key, value, currency, kind, column, tone=tone, denominator=denominator, base=base,
                          count=counts.get(group, 0) if group else None,
                          selection={'group': group} if group else None))

    def connect(source, target, amount, meaning, signed=None):
        if amount:
            edges.append(edge(source, target, amount, meaning, signed))

    for group in input_groups:
        tone = 'pending' if group.startswith('pending') else 'adjustment' if group.startswith('adjustment') else 'income'
        denominator = 'effective_income' if group in EFFECTIVE else income_key
        add(group, groups[group], 'source', 0, tone, denominator, Decimal(totals[denominator]), group)
        connect(group, income_key, groups[group], group)
    add(income_key, income, 'junction', 1, denominator=income_key, base=income)
    if economic:
        nodes[-1]['calculation'] = 'effective_income'
    else:
        nodes[-1]['selection'] = {'direction': 'incoming'}
        add('adjusted_outgoing', Decimal(totals['adjusted_outgoing']), 'junction', 2, 'consumption',
            income_key, income)
        nodes[-1]['selection'] = {'direction': 'outgoing'}
    for group in output_groups:
        tone = ('pending' if group.startswith('pending') else 'adjustment' if group.startswith('adjustment')
                else 'saving' if group == 'contributions' else 'consumption')
        add(group, groups[group], 'sink', 2 if economic else 3, tone,
            income_key if economic else 'adjusted_outgoing', income if economic else outgoing, group)
    add(result_key, result, 'sink', 2, 'saving' if result >= ZERO else 'alert', income_key, income)
    nodes[-1]['calculation'] = result_key
    gap = max(ZERO, -result)
    if gap:
        add('funding', gap, 'source', 0, 'alert')
        nodes[-1]['label'] = 'Déficit econômico' if economic else 'Insuficiência líquida de caixa'
        nodes[-1]['calculation'] = result_key
        connect('funding', 'consumption' if economic else 'adjusted_outgoing', gap, 'funding_required', result)
    if groups['consumption'] < ZERO and income >= ZERO:
        add('consumption_credit', -groups['consumption'], 'source', 0, 'consumption')
        connect('consumption_credit', income_key, -groups['consumption'], 'consumption_credit', groups['consumption'])
    if economic:
        connect(income_key, 'consumption', max(ZERO, outgoing-gap), 'consumption')
    else:
        geometry_outgoing = sum((max(ZERO, groups[group]) for group in output_groups), ZERO)
        connect(income_key, 'adjusted_outgoing', max(ZERO, geometry_outgoing-gap), 'adjusted_outgoing', outgoing-gap)
        for group in output_groups:
            connect('adjusted_outgoing', group, max(ZERO, groups[group]), group)
    connect(income_key, result_key, max(ZERO, result), result_key)

    reason = None
    if (any(groups[g] < ZERO for g in input_groups) or
        any(groups[g] < ZERO for g in output_groups if g != 'consumption') or
        (not economic and outgoing != Decimal(totals['adjusted_outgoing']))):
        reason = 'SIGNED_COMPONENTS_REQUIRE_TABLE'
    elif not conserved(nodes, edges):
        reason = 'CANONICAL_TOTALS_DO_NOT_CONSERVE'
    return {'nodes': nodes, 'edges': [] if reason else edges, 'fallback_reason': reason}
