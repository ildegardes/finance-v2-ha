# Finance V17 · Contratos MCP da Fase 3.5

O contrato de gestão conserva `FINANCE-MCP-MANAGEMENT/1`. `finance_get_management_context` informa versão, escopos, limites e ferramentas de confirmação. Descubra schemas e escopos com `tools/list`. Use `structuredContent` no JSON-RPC.

| Fluxo | Leitura / prévia | Confirmação |
|---|---|---|
| Conciliação | `finance_get_bulk_reconciliation_groups`, `finance_preview_bulk_reconciliation`, `finance_get_bulk_reconciliation_result` | `finance_confirm_bulk_reconciliation` |
| Reversão de conciliação | `finance_preview_bulk_reconciliation_undo` | `finance_confirm_bulk_reconciliation_undo` |
| Regras prospectivas | `finance_preview_bulk_classification_rules`, `finance_get_bulk_classification_rules_result` | `finance_confirm_bulk_classification_rules` |
| Reversão de regras | `finance_preview_bulk_classification_rules_undo` | `finance_confirm_bulk_classification_rules_undo` |
| Taxonomia | `finance_list_finance_taxonomy`, `finance_preview_finance_taxonomy_update` | `finance_confirm_finance_taxonomy_update` |

As leituras financeiras exigem `finance:openfinance:read` e o catálogo exige `finance:management:read`. A prévia e a confirmação exigem o respectivo escopo de conciliação, classificação ou catálogo. A leitura de auditoria de lote por chave é vinculada ao cliente que iniciou a operação. A reversão de um lote de regras usa o cliente autor. REST usa a sessão do proprietário e CSRF, com as mesmas funções de domínio.

## Aprovação e retomada

Passe a proposta para a ferramenta de prévia. Revise `confirmable`, as contagens e o impacto. Na confirmação, envie o corpo original em `request`, `digest`, `confirmation_token`, `confirmed: true` e uma `idempotency_key` exclusiva. Conciliações exigem também `financial_digest`. Uma prévia usa o snapshot, o cliente e a expiração assinados pelo servidor. Se o estado mudou, refaça a prévia. Para retomar uma chamada interrompida, consulte o resultado pela chave antes de reenviar. Uma resposta `NOT_RECORDED` indica ausência de registro para aquela chave no momento da consulta. Uma escrita rejeitada é revertida por inteiro.

## Exemplo de prévia de remessa

```json
{
  "proposals": [
    {
      "kind": "CROSS_CURRENCY_TRANSFER",
      "left": ["OF_TRANSACTION", "banco-teste", "conta-teste", "movimento-teste"],
      "right": ["ST_ACTIVITY", "conta-corretora-teste", "deposito-teste"],
      "currency": "BRL",
      "amount": "5300.00",
      "destination_currency": "USD",
      "destination_amount": "1000.00",
      "owner_attested": true,
      "intermediary": "Instituição sintética",
      "evidence": "Comprovantes sintéticos da saída e do crédito"
    }
  ]
}
```

As modalidades incluem `OWN_TRANSFER`, `BILL_PAYMENT`, `BILL_BASIS`, `MANUAL_IMPORT`, `SALARY_PORTABILITY`, `REVERSAL`, `CROSS_CURRENCY_TRANSFER` e `EXTERNAL_BALANCE_TRANSFER`. Uma remessa pode incluir `identified_fees` e `identified_taxes`, cada qual com `amount` e `currency` observados. Os componentes informativos permanecem na evidência da remessa. Uma transferência de saldo externo exige apenas a observação bancária em `left`, o valor, o intermediário, a declaração de titularidade e a evidência. A prévia informa `PARTIAL_BANK_SIDE_ONLY`.

Os lotes de vínculos e suas reversões aceitam até 2.000 itens dentro do limite HTTP de 1 MB. Use `selection` com índices quando houver exclusões explícitas. Use `detail_offset` para paginar as evidências da prévia e `offset` e `limit` para paginar a auditoria. Cadastro prospectivo aceita até 50 regras, com `revision: 0` para criação e ID mais revisão atual para alteração. As definições e opções de classificação existentes continuam registradas no catálogo.
