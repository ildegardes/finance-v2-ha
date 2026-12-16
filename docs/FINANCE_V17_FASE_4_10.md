# Finance V17 Fase 4.10

## Classificação por evidência comercial

Consulte finance_audit_commercial_classification ou GET /api/v2/open-finance/classification/commercial-audit. Envie início e fim da competência. Use filtros de conexão, conta, produto, status, texto do estabelecimento ou código original de categoria. homonyms_only seleciona grupos com o mesmo contexto e sinais diferenciados na fonte. O resultado distingue o rótulo original do provedor, a identidade comercial opaca, o CNAE, os MCCs observados e a decisão efetiva. Mantenha o snapshot devolvido com as páginas seguintes. Em PROJECTION_STALE, reinicie a consulta.

Um exemplo sintético é a mesma descrição “HOMONIMO PORTO” no mesmo cartão. Identidades de estabelecimento ou categorias de provedor distintas permitem uma regra prospectiva para varejo e outra para restaurante, mesmo com valores idênticos. O MCC complementa a evidência. MCCs em desacordo aparecem com as respectivas origens. Um CNPJ estruturado e válido pode gerar identificador opaco restrito à conexão. As regras por evidência têm precedência sobre regras genéricas, com prioridade explícita entre regras da mesma classe e revisão em empate incompatível. Quando só resta uma regra genérica dentro de um escopo que requer evidência comercial, a finalidade fica provisória no nível pai e a natureza financeira já estabelecida é preservada. A ausência de campo no staging mantém explícita a limitação da fonte. [Campos da transação Pluggy](https://docs.pluggy.ai/en/docs/products/transactions)

Use finance_preview_commercial_classification_rules e finance_confirm_commercial_classification_rules com a revisão atual da regra. As duas operações também estão disponíveis em POST /api/v2/open-finance/classification/bulk-rules/commercial-preview e commercial-confirm. A revisão de regra usa o marco do primeiro evento importado. Para históricos, use a correção exclusiva de categoria ou subcategoria no fluxo já auditado. A prévia financeira e os vínculos confirmados continuam protegidos pelo contrato existente.

## Operação assistida

1. Leia o contexto e o inventário de ferramentas com os escopos concedidos. Consulte os candidatos, fatos, associações e vínculos atuais no mesmo recorte antes de propor um lote.
2. Apresente a seleção, evidências, impacto por moeda e itens em revisão. Solicite a prévia oficial adequada e use o digest e o token emitidos para a seleção.
3. Após autorização específica do titular no ambiente aplicável, confirme o pedido original com o token válido, digest, digest financeiro quando exigido e chave idempotente. Reenvie a mesma chave somente com o pedido original. Uma mudança de escopo, snapshot, revisão ou seleção requer outra prévia.
4. Verifique de forma independente o recibo e os fatos. Se precisar desfazer, simule a reversão, confira dependências e use a confirmação específica do fluxo de reversão.
5. Diante de bloqueio externo, registre a origem e mantenha o lote pendente. A declaração de escopo é evidência de descoberta. Erro de transporte, 403 do backend, expiração, divergência de snapshot/digest e bloqueio da plataforma têm trilhas distintas. Em resultado incerto, consulte a chave idempotente no fluxo oficial.

| Fluxo | Interfaces MCP e controle |
| --- | --- |
| Consulta e auditoria | get_management_context, get_catalog, list_imported_movements, get_adjusted_projection, get_financial_sankey, audit_reconciliation, audit_commercial_classification e get_investment_portfolio. Leituras usam finance:read e, quando necessário, finance:openfinance:read. Páginas de 25, 50 ou 100 onde o contrato expõe esse limite. |
| Classificação individual e múltipla | preview_classification_batch e confirm_classification_batch. Escopo finance:classification:write, até 100 seleções e validação de evento, PENDING, POSTED e propósito. Consulta da decisão pela listagem importada. Reversão por prévia e confirmação da classificação em lote. |
| Grupos e finalidade histórica | get_bulk_classification_groups, get_bulk_classification_coverage e list_classification_purpose_review. Aplicação e reversão com lote auditado. O fluxo de categoria exclusiva usa preview_category_patch e confirm_category_patch, prévia ajustada e recibo da classificação. |
| Regras prospectivas | preview_bulk_classification_rules e confirm_bulk_classification_rules para contratos existentes. O par comercial exige pelo menos um sinal específico acompanhado de descrição e conexão. Consulta e reversão usam get_bulk_classification_rules_result e o fluxo de undo existente. |
| Taxonomia | list_finance_taxonomy, preview_finance_taxonomy_update e confirm_finance_taxonomy_update. preview_finance_taxonomy_batch, confirm_finance_taxonomy_batch e get_finance_taxonomy_batch operam em lote. Revisões, nomes e referências em uso são validados antes da mutação. |
| Associação | list_instrument_evidence, preview_instrument_evidence e confirm_instrument_evidence. Escopo finance:reconciliation:write, evidência vigente, rejeição de sobreposição, consulta do histórico e revogação com prévia própria. |
| Conciliação | get_bulk_reconciliation_groups consulta grupos e audit_reconciliation consulta o auditor histórico. preview_bulk_reconciliation e confirm_bulk_reconciliation usam até 2.000 propostas, seleção e digests vinculados ao snapshot. Evidência explícita de valor/conta divergente usa o fluxo evidence existente. |
| Recibos e reversão | get_bulk_reconciliation_result consulta ID ou chave, inclusive estados CONFIRMED, REVERSED ou NOT_RECORDED. preview_bulk_reconciliation_undo e confirm_bulk_reconciliation_undo mostram a repercussão e verificam a seleção. Use as operações equivalentes no domínio de regras, classificação ou taxonomia. |

Os nomes da tabela recebem o prefixo finance_. Use a descoberta oficial para o contrato exato, anotações e limites da credencial. A sessão HTTP de proprietário exige CSRF nas operações de escrita. O token de prévia expira em dez minutos. Respostas de falha incluem códigos como FORBIDDEN, CONFIRMATION_STALE, PROJECTION_STALE e IDEMPOTENCY_CONFLICT. [Procedimento e contratos anteriores](FINANCE_V17_FASE_4_9.md)

## Conciliação e cobertura

- **MANUAL_IMPORT** aparece como modalidade da auditoria histórica na central de conciliação. A busca preserva a seleção enquanto a revisão é válida. Comece em Consultar auditoria e use Consultar lote para verificar uma execução anterior. A saída pendente importada exige associação vigente e beneficiário, moeda, data e valor coincidentes com o lançamento manual. Em sandbox, a conciliação só suprimiu a duplicidade pendente e preservou o consumo canônico.
- **Remessa** exige fontes e valores na moeda original, vínculo com entrada de caixa e distinção da compra do ativo. A proporção implícita é exibida como razão entre pernas observadas. A prévia, confirmação e reversão usam o lote existente.
- **Cobertura de fatura** mostra o valor bruto, o valor alocado, o suprimido, o residual, a data e o total da fatura, as compras detalhadas, os encargos e créditos observados. A indicação de detalhe incompleto preserva a diferença entre cobertura comprovada e valor ausente. Uma recomposição exige base de fatura documentada e prévia coordenada. REVERSAL_REOPENS_BILL_PAYMENT continua protegendo a supressão existente.

## Homologação pós-atualização e rollback

1. No Supervisor, faça backup privado do add-on regular com dados e configuração. Guarde a chave de recuperação e anote versão e ID do backup. Em seguida, instale a atualização manualmente pelo repositório regular.
2. Confira versão, health e schema 23. No host HAOS com acesso ao Docker, execute sh tools/finance_v17_diagnostico_regular.sh addon_8327184f_finance_v17 20 de acordo com o guia anterior. O terminal do add-on Terminal & SSH pode operar sem acesso ao Docker. Colete somente resultados sanitizados de SQLite, incluindo integrity_check e foreign_key_check.
3. Use o auditor de projeção já existente com --sanitized e --reconciliation a partir de estação autorizada. Carregue as credenciais localmente. Confira unicidade global dos fatos, totais por moeda, paridade REST/MCP, estabilidade de snapshot, catálogo anterior, seis vistas e Visão Geral. Compare períodos de 1, 12 e 36 meses, memória e concorrência. Observe simultaneidade durante sincronização já autorizada.
4. Em regressão persistente, restaure no Supervisor o backup da versão anterior com seu armazenamento e sua configuração, e confira startup, schema 23, integridade e paridade no mesmo recorte. Preserve o backup para recriar a versão e as credenciais que foram guardadas.
5. Valide casos reais em leitura. A confirmação de remessas, conciliações, recomposições e correções históricas depende da evidência e autorização do titular. A integração externa permanece pendente de confirmação autorizada e registrada.

[Matriz FIN-04.01–39](FINANCE_V17_FASE_4_10_MATRIZ.md) · [Inventário dos contratos MCP](open-finance/fase-4-10-catalogo.json)
