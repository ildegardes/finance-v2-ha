# Finance V17 0.1.52 · Correções residuais da Fase 3.6

Base operacional `v0.1.51-open-finance.1` em `9e78b6a4ec8352630fb5ecbf2f9612a133710d7a`. A versão mantém schema 22, o mesmo slug e diretórios e 103 ferramentas MCP. A atualização continua manual pelo canal regular do Supervisor. Os nomes e montantes dos exemplos abaixo pertencem às fixtures sintéticas.

## Cartão externo · FIN-03.10.1

O motor de `0.1.51` já conseguia apropriar o pagamento integral como consumo estimado. A proposta reproduzida falhava na validação, antes desse cálculo. Faltavam `owner_attested: true` e a referência `right`. A tentativa isolada com titularidade e sem `right` confirmou a segunda exigência. O estado `POSTED`, a natureza `CARD_PAYMENT` e `participation: INCLUDE` nunca substituem esses comprovantes.

Passe a proposta no array `proposals` para `finance_preview_bulk_reconciliation` ou `POST /api/v2/open-finance/reconciliation/bulk/preview`. Exemplo completo para extrato externo sem detalhes importados.

```json
{
  "proposals": [{
    "kind": "BILL_PAYMENT",
    "left": ["OF_TRANSACTION", "bank-test", "account-BANK", "pagamento-sintetico"],
    "right": ["EXTERNAL_STATEMENT", "cartao-sintetico-01", "cycle-2026-05-25"],
    "amount": "914.37",
    "currency": "BRL",
    "owner_attested": true,
    "external_card": {"label": "Cartão sintético", "due_date": "2026-05-25", "date_basis": "STATEMENT"},
    "evidence": "Extrato sintético identifica o cartão e o vencimento de 25/05."
  }]
}
```

Use um identificador opaco estável para o cartão na segunda posição de `EXTERNAL_STATEMENT`. A última posição é `cycle-` seguida do vencimento comprovado. Quando a fatura importada tiver identidade comprovada, use sua referência `OF_BILL`. Somente detalhes vinculados a essa referência substituem progressivamente a estimativa. Um `EXTERNAL_STATEMENT` sem vínculo comprovado exige revisão antes de associá-lo a um `OF_BILL`.

| Retorno da prévia | Como interpretar |
| --- | --- |
| `EXTERNAL_CARD_OWNER_ATTESTATION_REQUIRED` | Falta `owner_attested: true`. |
| `EXTERNAL_CARD_STATEMENT_REFERENCE_REQUIRED` | Indique a identidade da fatura em `right`. |
| `EXTERNAL_CARD_STATEMENT_REFERENCE_INVALID` ou `EXTERNAL_CARD_STATEMENT_CYCLE_MISMATCH` | Confira o tipo, as chaves da referência e a data do ciclo. |
| `EXTERNAL_CARD_DUE_DATE_REQUIRED` ou `EXTERNAL_CARD_DUE_DATE_UNVERIFIED` | Forneça a data civil do vencimento conforme o extrato. Com `date_basis: ESTIMATED`, a linha fica rejeitada e a confirmação é bloqueada. |
| `EXTERNAL_CARD_LABEL_REQUIRED`, `EXTERNAL_CARD_PAYMENT_AMOUNT_REQUIRED` ou `EXTERNAL_CARD_PAYMENT_AMOUNT_INVALID` ou `EXTERNAL_CARD_PARAMETERS_INVALID` | Confira a identificação do cartão, o montante e a forma da proposta. |
| `EXTERNAL_CARD_PAYMENT_UNPROVEN`, `EXTERNAL_STATEMENT_CONFLICT` ou `ALLOCATION_EXCEEDS_SOURCE` | Verifique a classificação e moeda da perna bancária, a cobertura da fatura e o saldo alocável. |

Clientes antigos podem omitir `date_basis` em propostas com vencimento comprovado. Se só houver a data de pagamento, declare `ESTIMATED` e preserve o movimento em revisão; a data de pagamento não comprova o vencimento. A prévia rejeita as posições com dados insuficientes. Uma seleção mista só poderá ser confirmada quando todas as posições selecionadas forem elegíveis e a proteção financeira permitir. No cenário sintético de duas parcelas, R$ 914,37 e R$ 395,00, o consumo líquido sobe pela estimativa, sem duplicar as saídas ajustadas nem alterar o resultado disponível. O cenário de R$ 1.000 conserva o total quando chegam os R$ 600 iniciais, deixando R$ 400 estimados, e zera o residual com cobertura completa.

## Aliases · FIN-06.3

As regras ordinárias aceitam os modos documentados sem alias. Alias é uma descrição exata adicional. `account_id`, produto, direção e moeda restringem o alcance. No exemplo reproduzido, `account_id` faltava; trocar apenas o modo para `exact` não satisfazia esse pré-requisito. A regra abaixo tem contexto completo. Use em `finance_preview_bulk_classification_rules`, com o objeto abaixo dentro de `rules`. O REST equivalente é `POST /api/v2/open-finance/classification/bulk-rules/preview`. Para salvar uma regra individual, preserve o fluxo de autorização, a revisão e a chave idempotente do método correspondente.

```json
{
  "revision": 0,
  "rule": {
    "name": "Clínica sintética",
    "description": "Correspondências exatas com contexto comprovado",
    "priority": 100,
    "enabled": true,
    "prospective": true,
    "conditions": {
      "connection_id": "bank-test",
      "account_id": "account-CREDIT",
      "product": "CREDIT",
      "match": "exact",
      "description": "CLINICA TESTE",
      "aliases": ["P1CLINICATESTE", "P2CLINICATESTE Niterói BR"],
      "currency": "BRL",
      "direction": "outgoing"
    },
    "result": {"nature": "EXPENSE", "category": "Serviços", "participation": "DEFAULT"}
  }
}
```

`CLASSIFICATION_ALIAS_CONTEXT_REQUIRED` indica ausência de contexto. `CLASSIFICATION_ALIAS_EXACT_REQUIRED` orienta a trocar o modo ou retirar os aliases, inclusive para `prefix` e `literal_prefix`. Cada alias tem até 120 caracteres, com até dez por regra. Duplicatas normalizadas retornam `CLASSIFICATION_ALIAS_DUPLICATE`. O motor continua verificando conflitos e respeitando classificações anteriores. A prévia não autoriza a confirmação.

## Paridade canônica · FIN-14.1

Execute `tools/finance_v17_projection_audit.py` em uma estação autorizada. Configure localmente `FINANCE_AUDIT_REST_TOKEN` com uma credencial autorizada para o GET da projeção e `FINANCE_AUDIT_MCP_TOKEN` com o grant MCP de leitura de Open Finance. O script usa somente HTTPS ou HTTP loopback. Os tokens entram pelo ambiente, ficam fora do arquivo, do relatório e da linha de comando. Se as duas interfaces tiverem endereços diferentes, informe `--mcp-base`.

```sh
python tools/finance_v17_projection_audit.py --rest-base "$FINANCE_URL" --mcp-base "$MCP_URL" \
  --start 2025-10-15 --end 2026-11-30 --page-size 50
```

O script obtém `cards` por REST e MCP. Usa o snapshot idêntico na paginação do recurso `facts`, verifica todos os IDs e a competência e compara os fatos canônicos campo a campo nos dois transportes. Recalcula por moeda, direção, grupo, disposição e competência mensal. Confere os saldos publicados, os totais de cada disposição e as quantidades. Reporta desvios, estado de cobertura, vínculos obsoletos e invariantes. Preserva montantes com sinal, estimativas, ajustes e créditos. Um erro HTTP 409 invalida a coleta e exige repetir o recorte inteiro. `PARTIAL_OR_UNPROVEN` deve permanecer visível mesmo quando os invariantes fecham. Use a saída somente em armazenamento privado. A leitura exaustiva do recorte físico permanece uma etapa do titular na janela operacional.

## Diagnóstico físico · FIN-11.1

No console autorizado do host HAOS, identifique o contêiner regular do slug `finance_v17` e execute o script do kit em leitura. Nenhum caminho deste procedimento instala um add-on auxiliar nem exige um registro local. O script pode ser enviado por stdin em uma sessão administrativa autorizada, sem incorporar os resultados ou credenciais no repositório.

```sh
docker ps --format '{{.Names}} {{.Image}}' | grep '_finance_v17 '
sh tools/finance_v17_diagnostico_regular.sh addon_ID_REAL_finance_v17 20
```

O diagnóstico verifica imagem, versão do módulo, schema via health, SQLite em `mode=ro` com `query_only`, integridade, FKs, RAM, CPU, processos `serve` e `scheduler`, contagens de preservação e estados de coleta. Mede health e leitura de cards em 30, 365 e 1.095 dias, em loopback, com amostras, p50, p95, máximo e erros. Os códigos de contenção e os resumos do scheduler são obtidos dos logs locais. Para ver concorrência durante a sincronização, o titular pode repetir as leituras se já houver coleta autorizada em curso e comparar leases, erros e latência. O script não dispara coleta, confirmação ou reversão. As medições MCP de ponta a ponta relatadas pelo titular têm três amostras por janela e constituem evidência distinta.

## Gates, riscos e rollback

- **Gate 5** depende de verificar a versão instalada, integridade e memória físicas, ausência de contenção relevante, proteção de classificações e conciliações, auditoria completa REST/MCP e testes autorizados de cartão externo, aliases, estornos, recorrência, SnapTrade e patch de categoria. O bloqueio de Flora Energia é uma salvaguarda. A conclusão daquela conciliação exige evidência financeira e aprovação operacional próprias.
- **Gate 6** depende de Gate 5 concluído, compatibilidade e invariantes confirmados para os recortes que alimentarão a futura visualização e decisão explícita do titular. A projeção canônica é `FINANCE-ADJUSTED/1`. A fase Sankey permanece em NO-GO.
- Faça backup consistente do app regular antes da instalação via Supervisor, incluindo SQLite, opções, registro e keyring. Se houver falha, preserve em privado o estado posterior e restaure a imagem da release `v0.1.51-open-finance.1` com o backup correspondente. Ambos usam schema 22. Reavalie operações feitas após o ponto de restauração antes de reaplicá-las. [Rollback e publicação anterior](https://github.com/ildegardes/finance-v2-ha/releases/tag/v0.1.51-open-finance.1)
