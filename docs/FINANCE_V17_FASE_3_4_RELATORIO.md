# Finance V17 · Relatório técnico da Fase 3.4

A fase reduz a revisão manual de pendências por meio de agrupamento, diagnóstico de cobertura e uma única confirmação transacional por lote multicategoria. A interface, a API e o MCP usam o mesmo plano de classificação e projeção. A fase também acrescenta revisão de pagamentos, transferências e estornos e a correção isolada do vencimento recorrente.

- [Diagnóstico inicial e plano](FINANCE_V17_FASE_3_4_DIAGNOSTICO.md)
- [Operação, atualização, rollback e homologação posterior](FINANCE_V17_FASE_3_4_OPERACAO.md)
- [Contrato MCP extraído do código](open-finance/fase-3-4/mcp-contract.json)

## Backlog

| Item | Estado inicial e causa | Solução e teste | Estado e limite |
| --- | --- | --- | --- |
| FIN-01 | O override de forma prevista não permitia data isolada de uma cobrança no cartão. | Prévia, correção e reversão auditáveis reutilizam a movimentação entre faturas. Ensaio de R$ 59,90 de 30/11 para 10/11 no mesmo cartão. | Entregue com fatura de destino existente, única e elegível. Pagamentos e conciliações ativos protegem a ocorrência. |
| FIN-02 | A projeção já excluía transferências confirmadas, mas faltava achar o par. | Busca por titularidade declarada, moeda, valor, datas invertidas, proteção de salário e unicidade mútua. Teste de ambiguidade, vínculo e exclusão ajustada. | Entregue com titularidade declarada e confirmação do vínculo. |
| FIN-03.1 | Padrões ancorados cobriam poucas variantes. | Testes de variantes Itaú, Santander, AMEX, Mastercard, The One e Azul. A migração 021 delimita as inferências novas. | Entregue com verificação de instituição e produto. |
| FIN-03.2 | A regra podia ter revisão confirmada mesmo quando a origem não estava verificada. | Revisão efetiva coerente com a evidência. Teste separa classificação, status bancário e elegibilidade. | Entregue. Evidência insuficiente segue em revisão. |
| FIN-03.3 | A correspondência entre extratos precisava de investigação manual. | Sugestões paginadas cruzam débito, crédito e fatura. A alocação, a apropriação e a reversão permanecem no motor canônico. | Entregue. Ambiguidade e faturas sem comprovação exigem revisão. |
| FIN-03.4 | O crédito PENDING ainda não estabelecia contrapartida. | Teste de observação de R$ 6.244,12 que passa a POSTED e habilita um vínculo. | Entregue. A consulta considera as observações após sincronização. |
| FIN-03.5 | Pagamento identificado podia coexistir com compras desconhecidas. | Teste de pagamento parcial com detalhe ausente confirma a preservação do valor. | Entregue. Supressão limitada à cobertura verificada. |
| FIN-04 | Frações e liquidações B3 de entrada tinham cobertura incompleta. | Padrões novos e ticker somente quando existe evidência textual. Testes incluem descrição sem ticker. | Entregue. Liquidações sem composição seguem sujeitas a revisão. |
| FIN-05 | Agrupamento externo após paginação individual. | Chaves conservadoras, descrição original no detalhe, justificativa, status e valor por moeda. Teste com 1.001 movimentos equivalentes. | Entregue com paginação e limite explícito de busca. |
| FIN-06 | A aplicação histórica era simulada regra a regra. | Diagnóstico por regra, status, valor, prioridade e sobreposição. Teste de conflitos e escolha explícita. | Entregue. Aplicação retroativa depende de prévia e confirmação. |
| FIN-07 | A compra de origem do estorno podia ficar desconhecida. | Padrões de estorno e devolução e candidatos por descrição, conta, data e valor. Teste de estorno parcial. | Entregue para revisão. A associação continua sugestiva. |
| FIN-08 | Histórico longo e escrita concorrente tinham limites no emulador. | Leitura por cursor, classificação em massa, prévia fora da fila de escrita e auditoria por lote. | Ver medições e limites de qualificação. |
| FIN-09.1 | O cliente buscava e avaliava registros individualmente. | Regras vigentes, histórico confirmado, padrões nativos e revisão de conciliação no mesmo painel. | Entregue. Descrições insuficientes ficam para decisão humana. |
| FIN-09.2 | Evidências e conflitos exigiam interpretação externa. | Confiança categórica e justificativas. Testes de prioridade, conflito e descrição genérica. | Entregue. A confiança orienta a revisão e a seleção. |
| FIN-09.3 | Uma decisão e até 100 movimentos por prévia. | Seleção de grupos e exclusões, múltiplas categorias e naturezas, impactos direto e ajustado. Teste inclui fatura com vencimento posterior à compra. | Entregue. Até 2.000 movimentos por lote. |
| FIN-09.4 | A confirmação vinculava uma única decisão. | Digests, transação atômica, identificação estável, auditoria e reversão. Testes de replay, escrita concorrente e falha no segundo registro. | Entregue. Evidência alterada exige nova prévia. |
| FIN-09.5 | A interface montava seleção para uma natureza e categoria. | Filtros, expansão paginada, edição, confirmação e reversão no navegador. | Entregue na Central de Classificação. |
| FIN-09.6 | O MCP tinha a operação anterior de 100 movimentos. | Oito ferramentas adicionais e reaproveitamento das ferramentas de reversão. Testes de escopo e confirmação vinculada ao cliente. | Entregue. 83 ferramentas com todos os escopos, compatibilidade legada e contrato FINANCE-MCP-MANAGEMENT/1. |

## Validação

Em um ensaio com volumes descartáveis e rede desativada, a migração 021 preservou as 79 tabelas existentes, configuração, chaveiro, credenciais sintéticas e concessões OAuth. A candidata reiniciou duas vezes com schema 21 e a restauração separada retornou ao schema 20. Um teste de erro de SQL verifica o rollback transacional da migração e a repetição idempotente.

A qualificação usa dados sintéticos. A atualização física do Raspberry Pi 4 e a homologação com dados reais pertencem à etapa posterior.

## Desempenho

Em um conjunto de 1.200 registros e três decisões, a referência precisou de 12 prévias financeiras e 12 confirmações. A candidata executou uma prévia e uma confirmação. Os números são tempos de parede, em segundos, com três repetições. Os percentis são descritivos.

| Ambiente e fluxo de 1.200 movimentos | 0.1.48 p50 / p95 | Candidata p50 / p95 | Concluídos |
| --- | --- | --- | --- |
| Windows AMD64, prévia e confirmação | 3,090 / 3,243 | 0,623 / 0,747 | 3/3 nas duas |
| Linux ARM64 emulado, prévia e confirmação | 51,420 / 55,561 | 8,143 / 8,457 | 3/3 nas duas |
| Linux ARM64 emulado, agrupamento | Operação indisponível | 1,529 / 1,814 | 3/3 |
| Linux ARM64 emulado, diagnóstico de cobertura | Operação indisponível | 1,568 / 1,625 | 3/3 |
| Linux ARM64 emulado, consulta de grupos por MCP | Operação indisponível | 1,711 / 2,108 | 3/3 |
| Linux ARM64 emulado, prévia e reversão de um único lote | Operação indisponível | 0,904 / 1,348 | 3/3 |

No benchmark ARM64 de lotes, o RSS de pico passou de 102,3 para 105,8 MiB. Uma execução ilustra 6.768 instruções SQLite no fluxo da referência, incluindo as escritas, e 1.281 na candidata. A medição de transporte MCP usa outra conexão. As instruções desse caminho seguem sem contagem. O pacote de evidências registra média, mediana, p95, máximo, amostras, RAM, instruções e resultados.

| Projeção com diagnóstico em ARM64 emulado | Recursos | 0.1.48 p50 / p95 | Candidata p50 / p95 |
| --- | ---:| --- | --- |
| Um mês | 102 | 0,175 / 0,217 | 0,164 / 0,203 |
| Doze meses | 1.224 | 1,457 / 1,509 | 1,491 / 1,502 |
| Par de consultas anuais | 1.224 | 3,526 / 3,545 | 3,499 / 3,561 |
| Trinta e seis meses | 3.672 | 4,823 / 4,942 | 4,878 / 5,012 |

As consultas isoladas completaram 3/3 por janela nas duas versões. Os pares anuais completaram 2/2. O maior RSS de projeção foi de 113,3 MiB na referência e 112,6 MiB na candidata. A prévia financeira de 36 meses teve p50 de 6,599 s na referência e 6,080 s na candidata. As leituras plurianuais densas e a disputa de escrita do teste legado podem atingir os limites existentes no ARM64 emulado. Os testes nativos do GitHub e as medições em emulação são evidências distintas.

## Publicação

Versão de referência 0.1.48-open-finance.1. Versão desta fase 0.1.49-open-finance.1, schema 21. Branch de distribuição master. O Supervisor acompanha o Dockerfile do canal regular. A imagem no GHCR é complementar ao canal baseado em fonte. [Pull request da fase](https://github.com/ildegardes/finance-v2-ha/pull/24)
