"""Deterministic local classification over imported transaction identities."""
from collections import defaultdict
from dataclasses import dataclass
from hashlib import sha256
from decimal import Decimal, InvalidOperation
from functools import lru_cache
import json
import re
import unicodedata

from .open_finance import SyncError
from .open_finance_query import civil

NATURES = {
    'INCOME': 'Receita pessoal ou operacional', 'EXPENSE': 'Despesa', 'SALARY': 'Salário',
    'INVESTMENT_INCOME': 'Receita de investimento', 'APPLICATION': 'Aplicação financeira',
    'REDEMPTION': 'Resgate financeiro', 'CAPITAL_RETURN': 'Restituição de capital',
    'INVESTMENT_SETTLEMENT': 'Liquidação de operação de investimento',
    'OWN_TRANSFER': 'Transferência entre contas próprias', 'SETTLEMENT': 'Liquidação de obrigação',
    'CARD_PAYMENT': 'Pagamento de fatura', 'BORROWING': 'Crédito recebido',
    'DEBT_PRINCIPAL': 'Amortização de dívida', 'CHARGE': 'Juros e encargos',
    'TAX': 'Tributo', 'REVERSAL': 'Estorno', 'INTERNAL': 'Movimentação interna',
    'AUTOMATIC_APPLICATION': 'Aplicação automática', 'AUTOMATIC_REDEMPTION': 'Resgate automático',
    'ADJUSTMENT': 'Ajuste financeiro',
    'UNKNOWN': 'Natureza não estabelecida',
}
REVIEW = {'CONFIRMED', 'SUGGESTED'}
ORIGINS = {'MANUAL', 'CUSTOM', 'NATIVE', 'PROVIDER', 'UNCLASSIFIED'}
PROVENTS = {'dividend':'Dividendos', 'interest_equity':'Juros sobre capital próprio',
            'distribution':'Rendimentos','fund_distribution':'Rendimentos de FIIs', 'fixed_income':'Rendimentos de renda fixa',
            'automatic':'Rendimentos de aplicação automática', 'other':'Outros proventos'}
AUTOMATIC = 'Aplic Aut Mais'
PURPOSE_RESOLUTIONS = ('PROVISIONAL','PROBABLE','CONFIRMED')
RESULT_FIELDS = {'category', 'nature', 'subcategory', 'investment', 'provent', 'asset', 'review', 'note', 'principal_only', 'participation', 'exclusion_reason', 'category_id', 'subcategory_id', 'extract_asset','purpose_resolution'}
CONDITION_FIELDS = {'connection_id', 'account_id', 'product', 'direction', 'category', 'operation', 'currency', 'match', 'description', 'connector_id', 'min_amount', 'max_amount', 'counterparty', 'optional_prefix','aliases'}
COMMERCIAL_CONDITIONS = {'provider_category_id':r'[A-Za-z0-9_-]{1,80}', 'merchant_fingerprint':r'[a-f0-9]{64}',
                         'merchant_cnae':r'[0-9]{7}', 'mcc':r'[0-9]{4}'}
CONDITION_FIELDS.update(COMMERCIAL_CONDITIONS)
MATCH_MODES = {'exact', 'original', 'contains', 'prefix', 'literal_prefix', 'terms', 'suffix'}


_CANONICAL_JSON = json.JSONEncoder(sort_keys=True, ensure_ascii=True, separators=(',',':'))


def encode(value):
    return _CANONICAL_JSON.encode(value)


def invalid(code='CLASSIFICATION_INVALID'):
    raise SyncError(code, 422)


def string(value, limit, *, optional=False):
    if not isinstance(value, str) or len(value) > limit or (not value.strip() and not optional) or (
        value and (not value.isprintable() or any('\ud800' <= char <= '\udfff' for char in value))
    ):
        invalid()
    return value


def normalize(value):
    decomposed = unicodedata.normalize('NFKD', value.casefold())
    plain = ''.join(char for char in decomposed if not unicodedata.combining(char))
    return ' '.join(re.findall(r'[^\W_]+', plain, re.UNICODE))


def money(value):
    try:
        if not isinstance(value, (str, int, Decimal)) or isinstance(value, bool) or len(str(value)) > 80:
            return None
        number = Decimal(value)
        if number.is_finite():
            parts = number.as_tuple()
            if len(parts.digits) <= 40 and abs(parts.exponent) <= 20:
                return number
    except (ValueError, InvalidOperation):
        pass
    return None


def object_field(value):
    return value if isinstance(value, dict) else {}


def connector_evidence(db, connection_ids):
    """Use unique scoped Item observations, never the owner's display label."""
    candidates = defaultdict(list)
    for row in db.execute("""SELECT r.connection_id,r.payload_json,r.external_id,c.binding_hash
        FROM of_resource_records r JOIN of_connections c ON c.id=r.connection_id
        WHERE r.resource='item' AND r.parent_id='' AND r.state='PRESENT'
          AND r.connection_id IN (SELECT value FROM json_each(?))""", (encode(sorted(connection_ids)),)):
        candidates[row['connection_id']].append(row)
    result = {}
    for cid, rows in candidates.items():
        if len(rows) != 1:
            continue
        row = rows[0]
        data = json.loads(row['payload_json'])
        connector = object_field(data.get('connector'))
        identifier, name = connector.get('id'), connector.get('name')
        if data.get('id') == row['external_id'] and type(identifier) is int and identifier > 0 and isinstance(name, str):
            result[cid] = (str(identifier), name, row['binding_hash'])
    return result


ITAU = re.compile(r'itau(?: (?:unibanco|itau|personnalite|banco itau|unibanco s a))?')
LEGACY_NATIVE_TICKER = r'[a-z]{4}[0-9]{1,2}'
LEGACY_TICKER = re.compile(r'(?<![A-Z0-9])[A-Z]{4}[0-9]{1,2}(?![A-Z0-9])')
TICKER_PATTERN = r'[A-Za-z][A-Za-z0-9]{3}[0-9]{1,2}'
TICKER_SCHEMA = {'type':'string','pattern':'^'+TICKER_PATTERN+'$'}
TICKER_TOKEN = re.compile(r'(?<!\w)'+TICKER_PATTERN+r'(?!\w)')
ITAU_BRANDS = re.compile(r'(?:banco )?itau(?: (?:unibanco(?: s a)?|itau|personnalite|banco itau|empresas|pf|pj|personal|business))?')
SANTANDER_BRANDS = re.compile(r'(?:banco )?santander(?: (?:brasil(?: s a)?|empresas|pf|pj|personal|business))?')


def bank_name(value):
    return _bank_name(value if isinstance(value,str) else '')


@lru_cache(maxsize=128)
def _bank_name(value):
    name = normalize(value)
    if ITAU_BRANDS.fullmatch(name):
        return 'Itaú'
    if SANTANDER_BRANDS.fullmatch(name):
        return 'Santander'
    return None


def imported_tickers(description):
    return {asset.upper() for asset in TICKER_TOKEN.findall(description)}



def participation(decision):
    mode = decision.get('participation', 'DEFAULT')
    native_auto = decision.get('investment') == AUTOMATIC and decision['nature'] in ('APPLICATION','REDEMPTION')
    default_excluded = native_auto or decision['nature'] in ('OWN_TRANSFER','AUTOMATIC_APPLICATION','AUTOMATIC_REDEMPTION')
    return mode, mode == 'EXCLUDE' or mode == 'DEFAULT' and default_excluded


def classification_contract(decision, facts):
    nature = decision['nature']
    if decision.get('investment') == AUTOMATIC:
        nature = {'APPLICATION':'AUTOMATIC_APPLICATION','REDEMPTION':'AUTOMATIC_REDEMPTION'}.get(nature,nature)
    mode, excluded = participation(decision)
    quality = facts.direction == 'unknown' or facts.amount is None or not isinstance(facts.currency,str) or not re.fullmatch(r'[A-Z]{3}',facts.currency) or not facts.date or facts.status not in ('POSTED','PENDING')
    pending = decision['review'] != 'CONFIRMED' or nature == 'UNKNOWN'
    review = decision['review']
    if decision['origin'] == 'NATIVE' and not (
        facts.connector_id and (
            bank_name(facts.connector_name) if decision.get('rule_revision',1) >= 2
            else ITAU.fullmatch(normalize(facts.connector_name or ''))
        )
    ):
        pending = True
        if nature=='CARD_PAYMENT':
            review = 'SUGGESTED'
        if mode == 'DEFAULT':
            excluded = False
    reason = decision.get('exclusion_reason') or ('Política padrão da natureza financeira' if excluded else None)
    cid, account, transaction = facts.key
    purpose = decision.get('purpose_resolution')
    if purpose is None:
        label = decision.get('category') or ''
        purpose = ('LEGACY_GENERIC' if 'identificadas' in label.casefold()
                   and normalize(label)=='despesas diversas nao identificadas' else 'UNSPECIFIED')
    return {**decision, 'version':2, 'nature':nature, 'legacy_nature':decision['nature'], 'review':review,
            'identity':{'connection_id':cid,'account_id':account,'transaction_id':transaction,'resource':'transactions'},
            'institution':facts.institution,'connector_id':facts.connector_id,'product':facts.product,
            'source':{'provider':'PLUGGY','observation_run':facts.observation,'category_key':facts.category},
            'direction':facts.direction,'date':facts.date,'status':facts.status,'currency':facts.currency,
            'amount':format(facts.amount,'f') if facts.amount is not None else None,
            'participation':mode,'included':not excluded,'exclusion_reason':reason,
            'purpose_resolution':purpose,
            'state':'QUALITY' if quality else 'PENDING' if pending else 'CLASSIFIED',
            'evidence':decision.get('condition') or decision['origin'],
            'eligible_event':not quality and facts.status == 'POSTED'}


def result_definition(raw):
    if not isinstance(raw, dict) or 'nature' not in raw or not raw.keys() & {'category','category_id'} or raw.keys() - RESULT_FIELDS:
        invalid()
    result = {'category': string(raw.get('category','Sem categoria'), 120).strip(), 'nature': string(raw['nature'], 48),
              'review': string(raw.get('review','CONFIRMED'), 24)}
    if result['nature'] not in NATURES or result['review'] not in REVIEW:
        invalid()
    if 'purpose_resolution' in raw:
        if raw['purpose_resolution'] not in PURPOSE_RESOLUTIONS:
            invalid()
        result['purpose_resolution'] = raw['purpose_resolution']
    for field in ('subcategory','investment','note','provent','asset'):
        if field in raw:
            value = string(raw[field], 256 if field=='note' else 80, optional=True).strip()
            if value:
                result[field] = value
    if result.get('provent') and (result['nature'] != 'INVESTMENT_INCOME' or result['provent'] not in PROVENTS):
        invalid()
    if 'asset' in result:
        if not re.fullmatch(TICKER_PATTERN, result['asset']):
            invalid()
        result['asset'] = result['asset'].upper()
    if 'participation' in raw:
        if raw['participation'] not in ('DEFAULT','INCLUDE','EXCLUDE'):
            invalid()
        result['participation'] = raw['participation']
    if 'exclusion_reason' in raw:
        if result.get('participation') != 'EXCLUDE':
            invalid()
        result['exclusion_reason'] = string(raw['exclusion_reason'],256).strip()
    if result.get('participation') == 'EXCLUDE' and 'exclusion_reason' not in result:
        invalid()
    for field in ('category_id','subcategory_id'):
        if field in raw:
            if type(raw[field]) is not int or not 0 < raw[field] < 2**63:
                invalid()
            result[field] = raw[field]
    if 'subcategory_id' in result and 'category_id' not in result:
        invalid()
    if 'extract_asset' in raw:
        if raw['extract_asset'] is not True or 'asset' in result:
            invalid()
        result['extract_asset'] = True
    if 'principal_only' in raw:
        if type(raw['principal_only']) is not bool or result['nature'] != 'REDEMPTION':
            invalid()
        result['principal_only'] = raw['principal_only']
    return result


def rule_definition(raw):
    if not isinstance(raw, dict) or not {'name','description','priority','enabled','conditions','result'} <= raw.keys() or raw.keys()-{'name','description','priority','enabled','conditions','result','prospective'}:
        invalid()
    priority, enabled, conditions = raw['priority'], raw['enabled'], raw['conditions']
    if type(raw.get('prospective',True)) is not bool or type(priority) is not int or not 0 <= priority <= 999 or type(enabled) is not bool:
        invalid()
    if not isinstance(conditions, dict) or not {'connection_id','match','description'} <= conditions.keys() or conditions.keys()-CONDITION_FIELDS:
        invalid('CLASSIFICATION_SCOPE_REQUIRED')
    aliases = conditions.get('aliases')
    if 'aliases' in conditions:
        if conditions['match']!='exact':
            invalid('CLASSIFICATION_ALIAS_EXACT_REQUIRED')
        if not all(isinstance(conditions.get(field),str) and conditions[field].strip()
                   for field in ('account_id','direction','product','currency')) or conditions['direction']=='unknown':
            invalid('CLASSIFICATION_ALIAS_CONTEXT_REQUIRED')
        if not isinstance(aliases,list) or not 1<=len(aliases)<=10:
            invalid('CLASSIFICATION_ALIAS_LIMIT')
    conditions = {key:string(value, 600 if key=='description' else 256)
                  for key,value in conditions.items() if key!='aliases'}
    if any(conditions[key] not in ('entrada','saida','aplicacao','resgate') for key in conditions.keys() & {'optional_prefix'}):
        invalid()
    commercial_keys = conditions.keys() & COMMERCIAL_CONDITIONS.keys()
    if commercial_keys and (not commercial_keys-{'mcc'} or raw.get('prospective',True) is not True
        or conditions.keys() & {'min_amount','max_amount'}
        or any(not re.fullmatch(COMMERCIAL_CONDITIONS[key],conditions[key]) for key in commercial_keys)):
        invalid('COMMERCIAL_EVIDENCE_CONDITION_INVALID')
    if 'connector_id' in conditions and not re.fullmatch(r'[1-9][0-9]{0,9}', conditions['connector_id']):
        invalid()
    minimum, maximum = (money(conditions[key]) if key in conditions else None for key in ('min_amount','max_amount'))
    if ('min_amount' in conditions and (minimum is None or minimum < 0)
        or 'max_amount' in conditions and (maximum is None or maximum < 0)
        or minimum is not None and maximum is not None and minimum > maximum
        or (minimum is not None or maximum is not None) and 'currency' not in conditions):
        invalid()
    conditions = {key:value if key=='description' and conditions['match']=='original' else value.strip()
                  for key,value in conditions.items()}
    if (conditions['match'] not in MATCH_MODES or not normalize(conditions['description'])
        or 'counterparty' in conditions and not normalize(conditions['counterparty'])):
        invalid()
    if conditions.get('direction','incoming') not in ('incoming','outgoing','unknown'):
        invalid()
    if conditions.get('product','BANK') not in ('BANK','CREDIT'):
        invalid()
    if not re.fullmatch(r'[A-Z]{3}', conditions.get('currency','BRL')):
        invalid()
    if aliases:
        labels = [string(value,120).strip() for value in aliases]
        texts = {normalize(value) for value in labels}
        if '' in texts:
            invalid('CLASSIFICATION_ALIAS_DESCRIPTION_REQUIRED')
        if len(texts)!=len(labels) or normalize(conditions['description']) in texts:
            invalid('CLASSIFICATION_ALIAS_DUPLICATE')
        conditions['aliases'] = labels
    return {'name':string(raw['name'],120).strip(), 'description':string(raw['description'],400,optional=True),
            'priority':priority,'enabled':enabled,'prospective':raw.get('prospective',True),'conditions':conditions,'result':result_definition(raw['result'])}


@dataclass(frozen=True, slots=True)
class Facts:
    key: tuple
    institution: str
    product: str
    direction: str
    description: str
    normalized: str
    category: str
    operation: str
    currency: str
    sequence: int
    amount: Decimal | None = None
    counterparty: str | None = None
    date: str | None = None
    status: str | None = None
    connector_id: str | None = None
    connector_name: str | None = None
    binding: str | None = None
    observation: str | None = None
    commercial: dict | None = None

    @classmethod
    def from_row(cls, row, institution, product, category, connector=None):
        return cls.from_observation(
            (row['connection_id'],row['parent_id'],row['external_id']), row['data'],
            institution, product, category, connector, row.get('first_sequence',0), row.get('last_run_id'),
        )

    @classmethod
    def from_observation(cls, key, data, institution, product, category, connector, sequence, observation,
                         *, normalize_text=normalize):
        description = data.get('descriptionRaw') or data.get('description') or ''
        direction = {'CREDIT':'incoming','DEBIT':'outgoing'}.get(data.get('type'),'unknown')
        payment = object_field(data.get('paymentData'))
        party = object_field(payment.get('payer' if direction=='incoming' else 'receiver'))
        party_name = party.get('name')
        counterparty = (normalize_text(party_name)
                        if isinstance(party_name,str) and party_name.strip() and direction!='unknown' else None)
        from .open_finance_commercial_evidence import commercial_evidence
        signals = commercial_evidence(data, connector[2] if connector else None)
        return cls(key, institution, product, direction, description, normalize_text(description), category,
                   data.get('operationType'), data.get('currencyCode'), sequence, money(data.get('amount')),
                   counterparty, civil(data.get('date')), data.get('status'), *(connector or (None,None,None)), observation, signals)


def rule_precedence(rule):
    return bool(rule['conditions'].keys() & COMMERCIAL_CONDITIONS.keys()),rule['priority']


def matches(conditions, facts, normalized=None, *, ignore_commercial=False):
    context = dict(connection_id=facts.key[0], account_id=facts.key[1], product=facts.product,
                   direction=facts.direction, category=facts.category, operation=facts.operation,currency=facts.currency, connector_id=facts.connector_id)
    if any(context[key] != value for key,value in conditions.items() if key in context):
        return False
    commercial = facts.commercial or {}
    if not ignore_commercial and any(commercial.get(key)!=conditions[key] for key in conditions.keys() & COMMERCIAL_CONDITIONS.keys()):
        return False
    if conditions.get('counterparty') and normalize(conditions['counterparty']) != facts.counterparty:
        return False
    if 'min_amount' in conditions and (facts.amount is None or abs(facts.amount) < Decimal(conditions['min_amount'])):
        return False
    if 'max_amount' in conditions and (facts.amount is None or abs(facts.amount) > Decimal(conditions['max_amount'])):
        return False
    source, mode = conditions['description'], conditions['match']
    text = facts.normalized
    prefix = conditions.get('optional_prefix','') + ' '
    if conditions.get('optional_prefix') and text.startswith(prefix):
        text = text[len(prefix):]
    if mode == 'original':
        return facts.description == source
    expected = normalized if normalized is not None else normalize(source)
    if mode == 'exact':
        return text == expected or any(text==normalize(alias) for alias in conditions.get('aliases',()))
    if mode == 'prefix':
        return text == expected or text.startswith(expected+' ')
    if mode == 'literal_prefix':
        return text.startswith(expected)
    if mode == 'suffix':
        return text == expected or text.endswith(' '+expected)
    if mode == 'contains':
        return ' '+expected+' ' in ' '+text+' '
    return mode == 'terms' and set(expected.split()) <= set(text.split())


def _native(id, name, nature, direction, pattern, *, review='CONFIRMED', **extra):
    return (id, direction, re.compile(pattern), {'category':name,'nature':nature,'review':review,**extra})


NATIVE_RULES = (
    _native('itau-card','Pagamento de fatura','CARD_PAYMENT','outgoing',
            r'debito automatico (?:cartao itau the one|itau visa(?: [0-9]{4} [0-9]{4})?)'),
    _native('itau-automatic-apply','Aplicação automática','APPLICATION','outgoing',
            r'(?:aplicacao )?apl aplic aut mais',investment=AUTOMATIC),
    _native('itau-automatic-redeem','Resgate automático','REDEMPTION','incoming',
            r'(?:resgate )?res aplic aut mais',investment=AUTOMATIC,
            note='A composição entre principal e rendimento não foi informada.'),
    _native('itau-automatic-income','Rendimentos de aplicação automática','INVESTMENT_INCOME','incoming',
            r'(?:rendimentos? )?rend pago aplic aut mais',investment=AUTOMATIC,provent='automatic'),
    _native('itau-automatic-tax','Tributos sobre aplicações','TAX','outgoing',
            r'(?:ir|irrf|iof) (?:sobre )?aplic aut mais',investment=AUTOMATIC),
    _native('itau-automatic-charge','Encargos de aplicação automática','CHARGE','outgoing',
            r'(?:tarifa|encargo) aplic aut mais',investment=AUTOMATIC),
    _native('itau-treasury-buy','Aplicação em Tesouro Direto','APPLICATION','outgoing',
            r'(?:saida )?cor (?:itaucor )?compra td',investment='Tesouro Direto'),
    _native('itau-treasury-redeem','Resgate de Tesouro Direto','REDEMPTION','incoming',
            r'(?:entrada )?cor (?:itaucor )?(?:venda|resgate) td',investment='Tesouro Direto'),
    _native('itau-b3','Operações de investimento','INVESTMENT_SETTLEMENT','outgoing',
            r'(?:saida )?cor operacoes b3',review='SUGGESTED',note='A descrição não discrimina os componentes da liquidação.'),
    _native('itau-distribution','Rendimentos de investimentos','INVESTMENT_INCOME','incoming',
            rf'(?:entrada )?cor rendimentos?(?: (?P<asset>{LEGACY_NATIVE_TICKER}))?',provent='distribution'),
    _native('itau-dividend','Dividendos','INVESTMENT_INCOME','incoming',
            rf'(?:entrada )?cor dividendos?(?: (?P<asset>{LEGACY_NATIVE_TICKER}))?',provent='dividend'),
    _native('itau-jscp','Juros sobre capital próprio','INVESTMENT_INCOME','incoming',
            rf'(?:entrada )?cor (?:jscp|jcp|juros sobre capital proprio)(?: (?P<asset>{LEGACY_NATIVE_TICKER}))?',
            provent='interest_equity'),
    _native('itau-fixed-income','Rendimentos de renda fixa','INVESTMENT_INCOME','incoming',
            r'(?:entrada )?cor (?:juros|cupom|rendimentos?) (?:renda fixa|tesouro direto)',provent='fixed_income'),
    _native('itau-capital-return','Restituição de capital','CAPITAL_RETURN','incoming',
            rf'(?:entrada )?cor (?:amortizacao|restituicao de capital)(?: (?P<asset>{LEGACY_NATIVE_TICKER}))?'),
)
NATIVE_VERSION = 2
REVISED_NATIVE_RULES = tuple(
    (id,direction,re.compile(pattern.pattern.replace(LEGACY_NATIVE_TICKER,TICKER_PATTERN)),result)
    for id,direction,pattern,result in NATIVE_RULES
)
SANTANDER_RULE = _native('santander-automatic-income','Rendimentos de aplicação automática',
                        'INVESTMENT_INCOME','incoming',r'remuneracao aplicacao automatica',
                        provent='automatic',investment=AUTOMATIC)
OPERATIONAL_RULES = (
    ('Itaú','BANK',_native('itau-card-variants','Pagamento de fatura','CARD_PAYMENT','outgoing',
        r'(?:debito (?:automatico|aut) (?:fatura |fat )?(?:cartao )?'
        r'(?:personnalite the one|azul infinite|master card|amex)'
        r'|pagamento de fatura fatura paga azul itau in(?:finite)?)')),
    ('Santander','BANK',_native('santander-card-variants','Pagamento de fatura','CARD_PAYMENT','outgoing',
        r'debito (?:automatico|aut) (?:fatura |fat )?cartao (?:master card|mastercard|amex)')),
    ('Itaú','BANK',_native('itau-b3-entry','Operações de investimento','INVESTMENT_SETTLEMENT','incoming',
        rf'(?:entrada )?cor (?:operacoes b3|fracao acoes)(?: (?P<asset>{TICKER_PATTERN}))?',
        review='SUGGESTED',note='A descrição não discrimina os componentes da liquidação.')),
    ('Itaú','BANK',_native('itau-b3-exit','Operações de investimento','INVESTMENT_SETTLEMENT','outgoing',
        rf'(?:saida )?cor operacoes b3 (?P<asset>{TICKER_PATTERN})',
        review='SUGGESTED',note='A descrição não discrimina os componentes da liquidação.')),
    *((bank,'CREDIT',_native(f'{code}-card-credit','Pagamento de fatura','CARD_PAYMENT','incoming',
        r'(?:pagamento recebido|pagamento debito automatico|pagamento (?:de )?fatura)'))
      for bank,code in (('Itaú','itau'),('Santander','santander'))),
    *((bank,product,_native(f'{code}-{product.lower()}-reversal','Estorno','REVERSAL','incoming',
        r'(?:estorno (?:de )?(?:pix|compra|anuidade)|devolucao (?:de )?pix|cancelamento de compra)(?: .+)?'))
      for bank,code in (('Itaú','itau'),('Santander','santander')) for product in ('BANK','CREDIT')),
)
OPERATIONAL_BY_CONTEXT = defaultdict(list)
for _institution,_product,_rule in OPERATIONAL_RULES:
    OPERATIONAL_BY_CONTEXT[_institution,_product,_rule[1]].append(_rule)


def native_catalog():
    return [{'id':id,'direction':direction,'bank':'Santander' if id==SANTANDER_RULE[0] else 'Itaú',
             'pattern':pattern.pattern,'revision':NATIVE_VERSION,'result':result}
            for id,direction,pattern,result in (*REVISED_NATIVE_RULES,SANTANDER_RULE)]+[
            {'id':id,'direction':direction,'bank':bank,'product':product,
             'pattern':pattern.pattern,'revision':3,'result':result}
            for bank,product,(id,direction,pattern,result) in OPERATIONAL_RULES]


def native(facts, normalize_text=normalize, *, revised=True, operational=False):
    if operational and facts.currency=='BRL' and facts.connector_id:
        institution = bank_name(facts.connector_name)
        for id,_,pattern,result in OPERATIONAL_BY_CONTEXT.get((institution,facts.product,facts.direction),()):
            match = pattern.fullmatch(facts.normalized)
            if match:
                asset = match.groupdict().get('asset')
                assets = imported_tickers(facts.description) if asset else set()
                return {**result,'origin':'NATIVE','rule_id':id,'rule_revision':3,'condition':facts.normalized,
                        **({'asset':asset.upper()} if asset and assets=={asset.upper()} else {})}
    if facts.product != 'BANK' or facts.currency != 'BRL':
        return None
    provider_name = normalize_text(facts.connector_name or '')
    if revised and bank_name(provider_name)=='Santander':
        rules = (SANTANDER_RULE,)
    elif (bank_name(provider_name)=='Itaú' if revised else ITAU.fullmatch(provider_name)) or (
            bank_name(facts.institution)=='Itaú' if revised else ITAU.fullmatch(normalize_text(facts.institution))):
        rules = REVISED_NATIVE_RULES if revised else NATIVE_RULES
    else:
        return None
    for id,direction,pattern,result in rules:
        match = pattern.fullmatch(facts.normalized) if direction == facts.direction else None
        if match:
            asset = match.groupdict().get('asset')
            if revised and asset and asset.upper() not in imported_tickers(facts.description):
                return None
            return {**result, 'origin':'NATIVE','rule_id':id,'rule_revision':NATIVE_VERSION if revised else 1,
                    'condition':facts.normalized, **({'asset':asset.upper()} if asset else {})}


def _policy_cutoffs(db):
    schema = db.execute('PRAGMA user_version').fetchone()[0]
    if schema>=21:
        return tuple(db.execute("""SELECT base.after_run,operational.after_run
            FROM of_classification_policy_cutoff base JOIN of_classification_operational_cutoff operational
            USING(singleton) WHERE base.singleton=1""").fetchone())
    if schema==20:
        return db.execute('SELECT after_run FROM of_classification_policy_cutoff WHERE singleton=1').fetchone()[0],None
    return None,None


def policy_cutoff(db):
    return _policy_cutoffs(db)[0]


def preserves_fixed_income(rule, native_decision):
    return bool(native_decision and native_decision.get('rule_id') == 'itau-fixed-income'
                and rule['conditions']['match'] in {'prefix','literal_prefix','contains','terms','suffix'}
                and rule['result']['nature'] == 'INVESTMENT_INCOME'
                and rule['result'].get('provent') != 'fixed_income')


class Classifier:
    def __init__(self, db, connection_ids, *, normalize_text=normalize, decode_decision=json.loads):
        self.normalize_text = normalize_text
        self.cutoff,self.operational_cutoff = _policy_cutoffs(db)
        scope = encode(list(connection_ids))
        self.overrides = {tuple(row[k] for k in ('connection_id','account_id','transaction_id')):
                          (row['id'], decode_decision(row['decision_json']) if row['decision_json'] else None)
                          for row in db.execute("""SELECT connection_id,account_id,transaction_id,id,decision_json
                            FROM of_classification_current WHERE connection_id IN (SELECT value FROM json_each(?))""",(scope,))}
        self.connectors = connector_evidence(db, connection_ids)
        self.bindings = dict(db.execute("SELECT id,binding_hash FROM of_connections WHERE id IN (SELECT value FROM json_each(?))",(scope,)))
        self.rules = defaultdict(lambda: defaultdict(list))
        self.disabled_natives = set()
        for row in db.execute("""SELECT rule_id,revision,after_run,definition_json FROM of_classification_rule_revisions
                                 ORDER BY rule_id,revision DESC"""):
            rule = json.loads(row['definition_json'])
            if 'native_id' in rule:
                continue
            cond = rule['conditions']
            if cond['connection_id'] in connection_ids:
                self.rules[cond['connection_id']][row['rule_id']].append(
                    (row['after_run'],row['revision'],rule,normalize(cond['description'])))
        for (definition,) in db.execute("""SELECT v.definition_json FROM of_classification_rules r
                JOIN of_classification_rule_revisions v ON v.rule_id=r.id AND v.revision=r.revision
                WHERE r.id LIKE 'native:%'"""):
            switch = json.loads(definition)
            if not switch['enabled']:
                self.disabled_natives.add(switch['native_id'])

    def scope(self, connection_id):
        return self.connectors.get(connection_id,(None,None,self.bindings.get(connection_id)))

    def history_candidates(self, facts):
        """Evaluate current rules explicitly for a historical simulation."""
        candidates = []
        protected = native(facts,self.normalize_text)
        if protected and protected['rule_id'] in self.disabled_natives:
            protected = None
        for rule_id, revisions in self.rules.get(facts.key[0],{}).items():
            _, revision, rule, term = revisions[0]
            if (rule['enabled'] and not rule.get('archived')
                and (not rule.get('binding') or rule['binding']==facts.binding)
                and matches(rule['conditions'],facts,term)
                and not preserves_fixed_income(rule,protected)):
                candidates.append((rule['priority'],rule_id,revision,rule))
        return sorted(candidates,key=lambda candidate:(not rule_precedence(candidate[3])[0],-candidate[0],candidate[1]))

    def classify(self, facts, provider_category):
        event, override = self.overrides.get(facts.key,(None,None))
        if override is not None:
            return {**override,'event':event}
        revised = self.cutoff is not None and facts.sequence > self.cutoff
        candidates = []
        commercial_scope = False
        for id, history in self.rules.get(facts.key[0],{}).items():
            version = next((v for v in history if facts.sequence > v[0]),None)
            if version:
                _, revision, rule, normalized = version
                if (rule['enabled'] and rule.get('prospective',True) and
                    (not rule.get('binding') or rule['binding']==facts.binding)):
                    conditions = rule['conditions']
                    if matches(conditions,facts,normalized):
                        candidates.append((rule['priority'],id,revision,rule))
                    elif rule_precedence(rule)[0] and matches(conditions,facts,normalized,ignore_commercial=True):
                        commercial_scope = True
        inferred = None
        if candidates and revised and facts.connector_id and bank_name(facts.connector_name)=='Itaú':
            income = native(facts,self.normalize_text)
            if income and income['rule_id'] not in self.disabled_natives:
                candidates = [row for row in candidates if not preserves_fixed_income(row[3],income)]
        if candidates:
            ranked = sorted(candidates,key=lambda candidate:(not rule_precedence(candidate[3])[0],-candidate[0],candidate[1]))
            _,id,revision,winner = ranked[0]
            tied = [candidate for candidate in ranked if rule_precedence(candidate[3])==rule_precedence(winner)]
            if len({encode(candidate[3]['result']) for candidate in tied}) > 1:
                inferred = {'category':None,'nature':'UNKNOWN','origin':'CUSTOM','review':'CONFLICT',
                            'conflicts':[candidate[1] for candidate in tied]}
                if rule_precedence(winner)[0]:
                    parents = {(candidate[3]['result'].get('category'),candidate[3]['result'].get('category_id'))
                               for candidate in tied}
                    if len(parents)==1:
                        inferred['category'], inferred['category_id'] = next(iter(parents))
                    inferred.update(purpose_resolution='PROVISIONAL', commercial_review='COMMERCIAL_RULE_CONFLICT')
            else:
                inferred = custom_decision(id,revision,winner,facts,revised=revised)
                if commercial_scope and not rule_precedence(winner)[0]:
                    inferred.pop('subcategory',None)
                    inferred.pop('subcategory_id',None)
                    inferred.update(purpose_resolution='PROVISIONAL', commercial_review='NO_MATCHING_COMMERCIAL_RULE')
        else:
            operational = self.operational_cutoff is not None and facts.sequence>self.operational_cutoff
            item = native(facts,self.normalize_text,revised=revised,operational=operational)
            if item and item['rule_id'] not in self.disabled_natives:
                inferred = item
        decision = inferred or {'category':None,'nature':'UNKNOWN',
                                'origin':'PROVIDER' if provider_category!='missing' else 'UNCLASSIFIED',
                                'review':'UNCLASSIFIED'}
        if commercial_scope and not inferred:
            decision.update(purpose_resolution='PROVISIONAL', commercial_review='NO_MATCHING_COMMERCIAL_RULE')
        return {**decision,'event':event}


def custom_decision(id, revision, rule, facts=None, *, revised=True):
    result = dict(rule['result'])
    if result.get('extract_asset') and facts:
        assets = imported_tickers(facts.description) if revised else set(LEGACY_TICKER.findall(facts.description.upper()))
        if len(assets)==1:
            result['asset'] = assets.pop()
        elif revised:
            result = {'category':None,'nature':'UNKNOWN','review':'UNCLASSIFIED',
                      'asset_review':'ASSET_AMBIGUOUS' if assets else 'ASSET_NOT_IDENTIFIED'}
    return {**result,'origin':'CUSTOM','rule_id':id,'rule_revision':revision,
            'condition':rule['conditions']['description'],
            'priority':rule['priority']}
