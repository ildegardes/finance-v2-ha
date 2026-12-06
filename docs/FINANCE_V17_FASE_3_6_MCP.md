# Finance V17 · API, MCP e operação da Fase 3.6

O catálogo passa de 97 para 103 ferramentas. Permanecem os contratos `FINANCE-MCP-MANAGEMENT/1` e `FINANCE-ADJUSTED/1`. A comparação das imagens AMD64 confirmou seis adições, doze definições de entrada ampliadas e nenhuma remoção. Os retornos podem trazer campos aditivos. Clientes com decodificação estrita devem aceitar campos novos.

| Ferramenta nova | Operação REST em `/api/v2/open-finance/classification` |
| --- | --- |
| `finance_preview_finance_taxonomy_batch` | `POST /taxonomy/batch/preview` |
| `finance_confirm_finance_taxonomy_batch` | `POST /taxonomy/batch/confirm` |
| `finance_get_finance_taxonomy_batch` | `POST /taxonomy/batch/result` |
| `finance_preview_category_patch` | `POST /category-patch/preview` |
| `finance_confirm_category_patch` | `POST /category-patch/confirm` |
| `finance_list_classification_purpose_review` | `POST /bulk/purpose-review` |

| Ferramentas ampliadas | Entradas |
| --- | --- |
| `finance_preview_bulk_classification`, `finance_confirm_bulk_classification` | Materialidade opcional, decisões com indicação de finalidade. |
| `finance_preview_classification_batch`, `finance_confirm_classification_batch` | Indicação opcional de finalidade. |
| `finance_preview_bulk_classification_rules`, `finance_confirm_bulk_classification_rules`, `finance_save_classification_rule` | Aliases explícitos sob condições contextuais. |
| `finance_preview_bulk_reconciliation`, `finance_confirm_bulk_reconciliation` | Composição de pagamento de cartão externo e novas evidências. |
| `finance_get_bulk_reconciliation_groups` | Critérios opcionais de microcrédito, moeda e tolerância onde aplicável. |
| `finance_preview_occurrence_due_date`, `finance_confirm_occurrence_due_date` | `new_purchase_date` e `expected_amount_cents`; o fluxo anterior de vencimento continua disponível. |

## Aprovação e rastreabilidade

1. Obtenha a prévia autenticada, confirme que o escopo inclui os itens pretendidos e percorra as páginas. Para estornos, leia `financial_findings`, `adjusted_delta` e o estado de confirmação. Para classificação, confira impacto, exclusões e precedência manual.
2. Confirme a solicitação revisada com os valores devolvidos pela prévia, o consentimento exigido e a chave idempotente nas operações que a aceitam. O patch de categoria usa repetição do mesmo comprovante assinado. Use a revisão atual em operações por item. Após erro de transporte, consulte o resultado ou repita o mesmo pedido com a mesma chave. Faça nova prévia se os dados, o prazo ou o pedido mudarem.
3. Para uma correção posterior, obtenha prévia específica de reversão. Use a reversão de lote de classificação/conciliação conforme o evento original. O lote de taxonomia aceita `reverse_event` e arquiva novas entradas quando ainda estão sem referências. Entradas preexistentes reutilizadas permanecem intactas.
4. Para aprovar regras prospectivas de modo legítimo pelo Finance, use o fluxo autenticado da Central de Classificação, confira sobreposição, prioridade, simulação de registros e divergências de autorização. Um erro ou bloqueio de cliente exige verificar o resultado antes de repetir. As regras prospectivas preservam o histórico confirmado.

## Fluxos novos

- **Estorno e fatura.** Confira a lista de pagamentos afetados. Para validar uma composição conhecida, registre evidência e composição da fatura no fluxo próprio. Refaça a prévia do crédito depois que a cobertura estiver demonstrada. Um crédito em fatura posterior pode ter atribuição própria.
- **Cartão externo.** Em conciliação em lote, use `BILL_PAYMENT` com `external_card` (`label`, `due_date`) para uma perna de pagamento classificada e postada. Prefira a identidade `OF_BILL` conhecida quando o vínculo da conexão e o ciclo estão comprovados. Para um cartão sem identidade importada, use `EXTERNAL_STATEMENT` com identificador opaco e ciclo. A sua associação a uma futura conta importada exige revisar, reverter e refazer o vínculo. Se a identidade ou o vínculo da conexão mudarem, valide a correspondência antes de confirmar.
- **Ocorrência.** Informe a data da compra e o valor esperado em centavos na prévia. Confira data e fatura atuais, ciclo futuro e eventual criação de fatura. A alteração pertence apenas à ocorrência selecionada. Alterações de série e operação de exclusão usam seus fluxos próprios.
- **Taxonomia.** A Central de Classificação tem editor de lote para categorias e subcategorias. Use uma chave temporária por categoria nova e `parent_key` para subcategorias que dependem dela. Para pai existente, use `category_id`. Examine nomes equivalentes e arquivados antes de confirmar.
- **Patch histórico.** Escolha referências individuais com revisão e categorias válidas. O patch modifica categoria, subcategoria e seus identificadores. Consulte as páginas de auditoria para o antes/depois. Natureza, participação, origem e conciliações se preservam.
- **Finalidade e materialidade.** A fila de finalidade distingue `PROVISIONAL`, `PROBABLE` e `CONFIRMED`. Registros antigos genéricos podem aparecer como `LEGACY_GENERIC`. Para revisar despesas por materialidade, defina moeda única, direção de saída e limites por movimento, grupo e agregado. Revise explicitamente a atribuição provisória e as exclusões.
- **Aliases.** Limite de dez aliases explícitos por regra. Use alias conhecido com moeda, direção, produto e conta. Reconfirme a precedência quando houver sobreposição. O modo `prefix` usa fronteira de palavra, enquanto `literal_prefix` permite descrições concatenadas após o prefixo normalizado. Use prefixo específico para evitar correspondências com outros estabelecimentos.

## Endereços de operações existentes

A prévia e a confirmação para a ocorrência individual ficam em `POST /api/v2/recurring-occurrences/{id}/due-date-preview` e `POST /api/v2/recurring-occurrences/{id}/due-date-confirm`. Envie uma opção entre `new_due_date`, `new_purchase_date` ou `reverse_event`. Na correção de compra, inclua `expected_amount_cents` para proteger a conferência do valor. No REST, use o cabeçalho `Idempotency-Key` na confirmação.

A classificação histórica e a conciliação em lote mantêm os endpoints em `/api/v2/open-finance/classification/bulk/` e `/api/v2/open-finance/reconciliation/bulk/`. Para achados de estorno, use `next_detail_offset` até que retorne nulo. A lista de achados pode ocupar mais páginas do que as propostas. O digest da mesma prévia é constante ao mudar o offset.
