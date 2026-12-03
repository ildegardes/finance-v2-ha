# Finance V17 — Fase 3

## Decisão e escopo

**GO para revisão funcional no ambiente isolado. NO-GO para homologação operacional, publicação ou mudança da visão padrão.** A cobertura, a política de pagamentos, a interface e a conciliação passaram nas verificações sintéticas. As consultas longas e concorrentes atingiram o orçamento da API em ARM64 emulado. A latência em ARM64 nativo e no Raspberry Pi 4 físico permanece sem verificação.

A implementação está na branch local `codex/finance-v17-fase-3`, no worktree `G:/Codex/FinanceV17-Fase3`, sobre `674b2a8` e `d5fa1d3` da Fase 2. A leitura do relatório da Fase 2 e do plano original foi feita antes das alterações. O plano original incluía cards finais e adoção coordenada da projeção nos indicadores. A autorização desta fase delimitou cobertura, diagnóstico, alternância e desempenho em ambiente isolado. Por isso a visão inicial segue bancária e a entrada ajustada é explícita. Este trabalho usou bases descartáveis e coletas sintéticas. As migrations são as mesmas da Fase 2.

## Contrato e integração

- A consulta definitiva é `GET /api/v2/open-finance/adjusted`. O parâmetro opcional `diagnostics=1` acrescenta o contrato `FINANCE-ADJUSTED-DIAGNOSTICS/1`. Os totais, os fatos, o residual, a competência e os vínculos vêm do snapshot e da avaliação de fatos da Fase 2. As métricas de diagnóstico usam esse mesmo snapshot.
- Painel e Open Finance compartilham o componente ajustado. As visões mensal, anual e de período livre, os agrupamentos do gráfico e as páginas de detalhes vêm do backend. A interface formata os valores e dimensiona as barras. A navegação entre ajustada e diagnóstico compartilha filtros. O retorno à bancária usa o bruto no recorte equivalente e direciona filtros de conta ou cartão para Movimentações.
- A prévia de classificação usa `POST /api/v2/open-finance/classification/financial-preview`. Confirmações enviam o digest financeiro, que o backend revalida ao escrever. O efeito direto na classificação e o efeito financeiro aparecem explicitamente antes da confirmação.
- O detalhamento apresenta referência, identificação da origem, regra, tratamento, justificativa, data da origem, competência, vencimento, valor original e valor do fato. Vínculos, incertezas e resíduos são rastreáveis nos fatos e no diagnóstico. O paginador dos fatos usa os limites do backend. As listas de faturas e pagamentos no diagnóstico trazem até 100 linhas recentes, informam o total de linhas e mantêm as métricas sobre todo o recorte.
- As seis verificações MCP cobrem inicialização, SSE, contrato de ferramentas, chamadas sem token, restrição de acesso de proprietário ao MCP externo e método desconhecido. A exposição da projeção ajustada ao MCP ficou fora do escopo autorizado desta fase.

## Matriz de cobertura

| Dimensão | Chave e regra | Uso |
| --- | --- | --- |
| Instituição | Conexão e nome da instituição | Distingue conexões com o mesmo nome |
| Cartão | Conexão e identificador da conta de cartão | Segrega os consolidados e as compras de cada cartão |
| Conta | Conexão e conta de cartão da fatura. O filtro de conta bancária também encontra faturas com pagamento vinculado àquela conta | Separa origem da fatura e evidência de liquidação |
| Mês e ano | Vencimento conhecido da fatura | Permite ver a cobertura na competência de apropriação da fatura |
| Período selecionado | Recorte com filtros de moeda, instituição, conexão, conta e cartão | Mantém a comparação de cobertura independente de atalhos de categoria do detalhamento |

| Estado ou medida | Critério |
| --- | --- |
| Integral | Detalhes compatíveis fecham a base líquida atestada ou o total oficial, com membros quantificados e sem inconsistências impeditivas |
| Parcial | Há detalhe quantificável e base de comparação, com diferença positiva ou evidência incompleta |
| Sem detalhes | Nenhum registro de compra vinculado foi observado. O montante observado de detalhes é nulo |
| Divergente | Os detalhes excedem a base comparável. O residual calculável pode ser negativo e gerar alerta |
| Equilibrada sem ateste | Os detalhes coincidem com o total bruto do provedor, sujeito a saldo anterior, principal e créditos sem ateste |
| Indeterminada | Falta valor comparável ou evidência utilizável |
| Cobertura por registros | Detalhes quantificados sobre os observados, com contagem de faturas por estado e proporção de faturas integrais |
| Cobertura por valor | Soma dos detalhes mensurados sobre a base positiva comparável, por moeda e com contagem das faturas excluídas do denominador. Uma proporção acima de 100% sinaliza excesso |
| Lacunas | Conta faturas sem vínculo de pagamento, classificações indeterminadas e ocorrências de moeda e data incompatíveis. Exibe o estado das coletas de transações e faturas |

Ausência de denominador devolve `null` ou coleção vazia. Uma fatura sem compras observadas pode ter residual positivo conhecido se a base foi atestada. Seu valor detalhado continua ausente. A diferença observada entre o consolidado e as compras é reportada separadamente do residual apropriável. Pagamento inexistente no recorte e pagamento sem evidência de associação são situações distintas. O diagnóstico mostra cobertura **observada**. Uma coleta incompleta pode ocultar faturas, transações e pagamentos além do corpus disponível. A cobertura temporal só é afirmada quando há evidência explícita. Moedas são mantidas separadas, sem conversão implícita.

## Relatório de pagamentos sem vínculo e política de incertezas

| Política avaliada | Efeito sobre a parcela sem associação |
| --- | --- |
| Inclusão integral | Todo o valor observado aumenta as saídas. Pode duplicar compras ou residual já apropriado |
| Exclusão integral | A parcela incerta contribui zero para as saídas ajustadas. Pode esconder desembolso econômico com histórico incompleto |
| Valor indeterminado separado | A parcela incerta fica visível em diagnóstico, sem alterar os totais confirmados. O valor provisório já admitido pela Fase 2 continua sinalizado |
| Associação com evidência | Vínculo oficial ou alocação confirmada no diário. A supressão é limitada ao montante da fatura já representado. O excedente segue a política de incerteza |

A política adotada é evidência primeiro, com toda incerteza visível. Nenhum vínculo surge apenas por comparação de data ou valor. Um pagamento bancário elegível fica provisório quando a regra da Fase 2 admite fallback. Quando há risco de sobreposição com residual atestado e falta vínculo, a parcela é destacada fora do total ajustado. O diagnóstico mostra o valor original, a parte vinculada, a parte sem vínculo, as parcelas suprimidas, provisórias e excluídas, e a comparação das políticas por moeda. Pagamentos com data, classificação ou valor de qualidade insuficiente mantêm sinais de incerteza no contrato. A associação comprovada continua reversível pelo diário.

Na fixture, um pagamento de R$ 30 começou como provisório. Ao aparecer uma fatura com residual atestado sem vínculo, os R$ 30 passaram ao diagnóstico como valor fora do ajustado. Na confirmação parcial de R$ 15, o detalhamento registrou R$ 15 vinculados e R$ 15 ainda sem vínculo e provisórios. A cobertura de fatura, o valor liquidado e a supressão por dupla contagem medem grandezas distintas.

## Reconciliação e cenários

O diagnóstico calcula a ponte por moeda e direção, a partir da origem bancária e dos mesmos fatos usados no ajustado. A ponte lista exclusões, supressões, fatos apropriados ou locais, e diferenças de data, escopo ou qualidade associadas à origem. Um eventual delta sem explicação tem campo próprio e permanece visível. Em outubro do cenário A, as entradas caíram de R$ 111.000 para R$ 26.000 por R$ 85.000 de exclusões. As saídas passaram de R$ 107.000 para R$ 22.000 por R$ 85.000 de exclusões, R$ 6.000 de liquidação duplicada suprimida e R$ 6.000 de compras apropriadas pelo vencimento. O resíduo inexplicado da ponte foi R$ 0 em ambas as direções.

| Cenário | Resultado verificado nas fixtures |
| --- | --- |
| A — Mensal | R$ 26.000 de receita, R$ 14.000 de consumo, R$ 8.000 de aportes e **R$ 4.000** de resultado |
| B — Anual | R$ 240.000 de receitas, R$ 180.000 de consumo e **R$ 60.000** de resultado. Movimentos automáticos assimétricos excluídos no período correto |
| C — Fatura incompleta | **R$ 5.000** apropriados com resíduos sucessivos de R$ 5.000, R$ 1.500, R$ 500 e R$ 0. Inclui pagamentos fora da competência da fatura e residual negativo em teste adicional |
| D — Conciliação manual | R$ 4.000 antes, **R$ 2.000 conciliados uma vez** e R$ 4.000 após reversão. Confirmações concorrentes produzem um sucesso e um conflito |
| Cobertura e qualidade | Duas instituições, três cartões, dois meses, faturas sem detalhes, parciais e excedidas, inconsistências de moeda e data, classificação indeterminada e ausência de denominador |
| Reaproveitamento dos contratos | Pagamento parcial, excedente, estorno, parcela pelo vencimento, recortes de mês e ano, importação repetida, histórico incompleto, reabertura após reversão, snapshot estável e prévia obsoleta |

## Evidências de interface

Capturas da sessão local com Edge, banco sintético e Caso A. A navegação de teste percorreu o painel mensal, o Open Finance mensal e anual, o diagnóstico, a ocultação financeira e o retorno ao bruto. A prévia e a confirmação foram exercitadas no fluxo do proprietário.

- [Painel ajustado mensal](open-finance/fase-3-evidencias/painel-ajustado.png)
- [Open Finance ajustado anual](open-finance/fase-3-evidencias/open-finance-ajustado-anual.png)
- [Diagnóstico e cobertura](open-finance/fase-3-evidencias/diagnostico-e-cobertura.png)

## Desempenho

Linux ARM64 `aarch64` em contêiner Docker Desktop sobre Windows x64, com a imagem local ARM64 `finance-v17:0.1.43-open-finance.1-arm64`, rede desativada, código montado em modo leitura e banco descartável. O script `tests/benchmark_open_finance_stage3.py` mede o caminho da consulta do backend com `diagnostics=1` e orçamento da API, sem transporte HTTP. Conexão fria significa nova conexão SQLite. O cache de páginas do sistema operacional pode permanecer aquecido. Conexão quente reutiliza a conexão após uma consulta de aquecimento. Para cada volume, foram feitas quatro leituras frias e quatro quentes e um lote de duas concorrentes. p50/p95/p99 são percentis observados por posição, em segundos, calculados apenas para leituras concluídas. Dada a amostra pequena, p95 e p99 são descritivos. O CPU é tempo de processo, compartilhado entre threads nas medições concorrentes. RSS é o pico do processo no lote.

| Janela | Recursos / classificados | Fria p50/p95/p99 (s) | Quente p50/p95/p99 (s) | Concorrente p50/p95/p99 (s) | CPU p50 fria/quente (s) | RSS pico (MiB) |
| --- | ---: | --- | --- | --- | --- | ---: |
| 1 mês | 252 / 147 | 0,4414 / 0,4908 / 0,4908 | 0,4345 / 0,4436 / 0,4436 | 0,8675 / 0,9850 / 0,9850. 2/2 | 0,4815 / 0,4740 | 103,5 |
| 12 meses | 3.024 / 1.764 | 5,3133 / 5,3594 / 5,3594 | 5,3154 / 5,3334 / 5,3334 | 9,2200 / 9,2200 / 9,2200. 1/2 | 5,7962 / 5,7695 | 128,0 |
| 36 meses | 9.072 / 5.292 | Sem amostra. 0/4 | Sem amostra. 0/4 | Sem amostra. 0/2 | 13,1967 / 13,2380 | 153,1 |

A consulta anual isolada completou 8/8 vezes. No lote anual, uma chamada retornou `QUERY_BUDGET_EXCEEDED`, com 11,156 s no lote. Em 36 meses, todas atingiram o orçamento nominal de 10 s. O lote concorrente desse volume levou 16,269 s. O mecanismo de proteção verifica o orçamento em pontos do processamento, e o tempo do lote inclui a espera e a conclusão das duas tarefas. A execução normal gerou 19 instruções rastreadas pelo SQLite, incluindo controle transacional. Uma leitura longa interrompida em concorrência registrou 13. O modo quente teve efeito pequeno no volume mensal e sem ganho no p50 anual.

O plano da consulta isolada de recursos usou `of_resource_record_order` para buscar por recurso, conexão e conta. `NOT INDEXED` forçou varredura da tabela. Na janela de 36 meses, a busca medida teve p50 de 0,0776 s com índice e 0,0751 s com varredura. Essa microavaliação retornou 3.025 linhas e não mostrou ganho de latência sustentado para este volume. O plano dos vínculos começou com `SCAN e`, com buscas pelo índice composto de ID e revisão e uma subconsulta no índice de cobertura. As evidências são insuficientes para justificar migration ou alteração de índices.

Para medir a conclusão de 36 meses separadamente, um teste offline usou 45 s apenas para o script, com três amostras frias, três quentes e duas concorrentes. Todas completaram. Fria p50/p95/p99 de 16,7333 / 16,9047 / 16,9047 s, quente de 17,4661 / 17,5429 / 17,5429 s, concorrente de 30,7666 / 36,9513 / 36,9513 s. CPU p50 de 17,3107 s na fria, 17,8045 s na quente e 35,7291 s na concorrente. Pico de RSS de 185,5 MiB e 19 instruções SQLite por consulta. Esses números confirmam a pressão do histórico longo no ambiente emulado. O orçamento da API permaneceu em 10 s. [Dados brutos da execução offline](open-finance/fase-3-evidencias/arm64-historico-offline.jsonl).

Configuração do volume em ambas as execuções: `--per-month 250`, com dois consolidados sintéticos por mês. Para a primeira, `--months 1 12 36 --iterations 4`. Para a segunda, `--months 36 --iterations 3 --offline-budget 45`.

[Dados brutos com orçamento da API](open-finance/fase-3-evidencias/arm64-orcamento-api.jsonl).

| Ambiente | Homologação |
| --- | --- |
| ARM64 emulado | Funcional verificado. Desempenho parcial sob concorrência e histórico extenso |
| ARM64 nativo | NOT VERIFIED |
| Raspberry Pi 4 físico | NOT VERIFIED. Ambiente físico isolado indisponível nesta execução |

## Regressão

| Verificação | Resultado final |
| --- | --- |
| Python no Windows | 409 casos descobertos, 405 aprovados e 4 de keyring POSIX omitidos por plataforma |
| Linux ARM64 emulado | 38/38 aprovados, incluindo quatro de keyring e seis novos casos de diagnóstico |
| Navegador | 8/8 scripts existentes e caso novo de integração aprovados. O teste da prévia do proprietário também passou |
| MCP local | 6/6 aprovados |
| C6R | 100/100 iterações aprovadas |
| Financeiro e persistência | A–D aprovados. Schema efetivo 18, migração 17→18, backup, arbitragem de concorrência e reversão cobertos pela suíte. Diff de migrations vazio |

O teste de Instituições Financeiras inicialmente bloqueou o novo módulo em sua lista local de arquivos simulados. A lista passou a servir o módulo e a reexecução aprovou 10/10 casos. O cenário Playwright ajustado exercitou a página e os módulos reais servidos pelo WSGI.

## Estado final

```text
FASE_3_STATUS=PARTIAL
ADJUSTED_PROJECTION_STATUS=PASS
INVOICE_COVERAGE_STATUS=PASS
UNLINKED_PAYMENTS_POLICY_STATUS=PASS
UI_INTEGRATION_STATUS=PASS
FINANCIAL_RECONCILIATION_STATUS=PASS
ARM64_PERFORMANCE_STATUS=PARTIAL
RASPBERRY_PI_4_NATIVE_STATUS=NOT_VERIFIED
MCP_REGRESSION_STATUS=PASS
REGRESSION_TEST_STATUS=PASS
ORIGINAL_CHECKOUT_PRESERVED=True
PRODUCTION_MODIFIED=False
DEFAULT_VIEW_CHANGED_IN_PRODUCTION=False
PUSH_EXECUTED=False
DEPLOYMENT_EXECUTED=False
```
