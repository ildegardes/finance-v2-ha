# Finance V17 Fase 4.9

## Operação e contratos

A migração 23 cria um histórico de evidências de instrumentos separado dos fatos monetários. A migração 22 e os vínculos financeiros permanecem na trilha original. O aplicativo continua usando o add-on regular e exige confirmação manual para instalar a versão candidata.

### Associação de instrumentos

Na central de conciliação, abra **Associar instrumentos**. Confira titularidade, instrumento e datas no comprovante. Escolha a conta bancária ou o cartão local e o instrumento importado da conexão. Use referência opaca para o comprovante. A prévia identifica tipo, conexão, vigência e registro a confirmar. Confirme somente com a autorização independente do titular. A revogação exige prévia própria, motivo e confirmação. A identidade utiliza a conexão e o identificador do provedor sob o vínculo observado. Uma troca de instrumento ou reconexão pode exigir nova evidência. A conta pagadora do cartão continua sendo um instrumento distinto.

O contrato `FINANCE-INSTRUMENT-EVIDENCE/1` usa `GET /api/v2/open-finance/reconciliation/instruments` e `POST /api/v2/open-finance/reconciliation/instruments/preview` ou `confirm`. O MCP oferece `finance_list_instrument_evidence`, `finance_preview_instrument_evidence` e `finance_confirm_instrument_evidence`. Leia com `finance:read` e `finance:openfinance:read`. Prévia e confirmação também exigem `finance:reconciliation:write`. A confirmação vincula ator, pedido original, digest, token temporário e chave idempotente. A API HTTP usa sessão do titular e CSRF para gravar. A associação não realiza uma conciliação financeira.

### Evidência financeira

O auditor mantém os diagnósticos paginados. `event_inventory` distingue eventos identificados, diagnósticos e respectivos motivos. Os identificadores de provedor são usados como evidência privada para reimportações, com conferência de moeda, direção, valor, fatura e parcela. Alternativas sem prova continuam sem impacto financeiro estimado. [Identidade de transações Pluggy](https://docs.pluggy.ai/en/docs/products/transactions)

Em cartões, compare fechamento e vencimento locais com o vencimento observado no provedor. Os totais local, oficial e itemizado têm escopos próprios. Uma baixa local, inclusive agendada, mantém a sua origem. O débito bancário exige outra fonte de evidência. No lote de pagamentos, `payment_capacity` mostra valor observado, deduções já alocadas, alocação proposta e residual por data e moeda.

Use a operação de prévia apropriada e confira os detalhes antes da confirmação. O fluxo de confirmação de conciliação por evidências conserva escopos, registro, autorização, digest financeiro, expiração, idempotência e trilha de eventos. Se uma integração não anunciar a ferramenta ou rejeitar a ação por política externa, registre a indisponibilidade e mantenha o lote pendente. Uma consulta ao resultado pela chave idempotente verifica se existe registro da operação. A descoberta da ferramenta e dos escopos prova o registro atual, enquanto uma decisão de política só pode ser verificada no fluxo autorizado.

Uma remessa entre moedas pode ser inspecionada individualmente no REST de prévia. A confirmação segue pelo lote autenticado. Informe os montantes e moedas originais, titularidade, intermediário e evidência das duas pernas. A divisão dos valores produz uma relação implícita, com custos discriminados quando comprovados. A projeção ajustada com `diagnostics` e o auditor expõem `patrimonial_scope` em moeda original, com posição de corretora apenas quando reportada e revisão própria da evidência. As posições não entram nos indicadores anteriores de receita e consumo em BRL.

Se a prévia mostrar `REVERSAL_REOPENS_BILL_PAYMENT`, o lote permanece bloqueado. A recomposição exige componentes comprovados da fatura e prévia conjunta. A reversão de uma composição mantém os mesmos controles e deve incluir os vínculos dependentes quando houver impacto. A alocação anterior protegida continua visível no relatório financeiro.

### Validação e rollback

1. Faça backup privado do add-on regular, incluindo dados, configuração e chave de recuperação, e anote a versão e o identificador. Use o Supervisor para confirmar a versão candidata antes da atualização manual.
2. Após atualizar, confira a imagem ARM64, versão, health, schema 23, `integrity_check`, `quick_check`, `foreign_key_check`, contagem de vínculos e migrações concluídas. No host HAOS com Docker execute `sh tools/finance_v17_diagnostico_regular.sh addon_8327184f_finance_v17 20`. O terminal do add-on SSH pode não ter acesso ao Docker.
3. Execute `tools/finance_v17_projection_audit.py` em uma estação autorizada, primeiro com `--sanitized` e depois com `--reconciliation`. Use o mesmo período, filtros e snapshot nas duas APIs. Carregue as credenciais já autorizadas no ambiente local sem as imprimir. Guarde somente resultados sanitizados.
4. Compare seis vistas e Visão Geral, os períodos de 1, 12 e 36 meses, consistência por moeda, memória, latência em paralelo e estabilidade durante uma sincronização já autorizada. Valide os casos reais em leitura e solicite autorização própria para qualquer nova gravação.
5. Se houver regressão persistente, restaure no Supervisor o backup anterior com a versão, os dados e a configuração. Confira schema 22, startup, integridade, configurações e projeções. A restauração do backup é o caminho de rollback da migração 23.

[Guia de diagnóstico e auditoria da base](FINANCE_V17_FASE_4_8_CONCILIACAO.md)
