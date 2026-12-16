"""Allowlisted commercial signals from a staged provider observation."""
from hashlib import sha256
import hmac
import re


def _label(value):
    if isinstance(value, str):
        text = ' '.join(value.split())
        if text and text.isprintable():
            return text[:160]
    return None


def _code(value, length):
    value = str(value) if type(value) is int else value
    return value if isinstance(value,str) and re.fullmatch(fr'[0-9]{{{length}}}',value) else None


def _valid_cnpj(digits):
    if len(digits)!=14 or len(set(digits))==1:
        return False
    for width in (12,13):
        weights = tuple(range(width-7,1,-1))+tuple(range(9,1,-1))
        remainder = sum(int(digit)*weight for digit,weight in zip(digits,weights))%11
        if int(digits[width])!=(0 if remainder<2 else 11-remainder):
            return False
    return True


def commercial_evidence(data, binding=None):
    merchant = data.get('merchant')
    merchant = merchant if isinstance(merchant,dict) else {}
    card = data.get('creditCardMetadata')
    card = card if isinstance(card,dict) else {}
    category = _label(data.get('category'))
    category_id = data.get('categoryId')
    if not isinstance(category_id,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}',category_id):
        category_id = None
    mccs = {path:code for path,value in (
        ('creditCardMetadata.payeeMCC',card.get('payeeMCC')),
        ('merchant.mcc',merchant.get('mcc')),('mcc',data.get('mcc')),
    ) if (code:=_code(value,4))}
    document = merchant.get('cnpj')
    identity = None
    if binding and isinstance(document,str) and re.fullmatch(r'[0-9./-]{14,18}',document):
        digits = re.sub(r'[^0-9]','',document)
        if _valid_cnpj(digits):
            identity = hmac.new(binding.encode(),('merchant.cnpj:'+digits).encode(),sha256).hexdigest()
    mcc = next(iter(mccs.values()),None) if len(set(mccs.values()))<=1 else None
    signals = {'provider_category':category,'provider_category_id':category_id,
               'merchant_category':_label(merchant.get('category')),
               'merchant_label':_label(merchant.get('name')),
               'merchant_cnae':_code(merchant.get('cnae'),7),
               'mcc':mcc,'mcc_observations':mccs,'merchant_fingerprint':identity}
    present = any(signals[key] is not None for key in
                  ('provider_category_id','provider_category','merchant_category','merchant_cnae','mcc','merchant_fingerprint'))
    reason = ('CONFLICTING_MCC_OBSERVATIONS' if mccs and mcc is None
              else 'COMMERCIAL_SIGNALS_OBSERVED' if present else 'NO_DISCRIMINATING_SIGNAL_IN_STAGING')
    return {**signals,'state':reason,'source':'PLUGGY_STAGED_TRANSACTION'}
