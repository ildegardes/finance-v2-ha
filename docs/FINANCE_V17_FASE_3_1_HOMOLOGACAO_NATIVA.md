# Homologação nativa do Finance V17 0.1.44-open-finance.1

O proprietário executou o benchmark sintético isolado no Raspberry Pi 4 com Home Assistant OS e forneceu estes resultados para a Fase 3.2. A execução registrou `FINANCE_V17_BENCHMARK_DONE`, arquitetura aarch64 nativa, schema 18 e Python 3.12.7 nos ensaios adicionais. Os 30 testes funcionais passaram em 52,619 s. Das 240 consultas, 214 concluíram e 26 retornaram `QUERY_BUDGET_EXCEEDED`. O pico de RSS foi 283,4 MiB.

| Registros por mês | Meses | Registros | Fria p50 | Fria p95 | Quente p50 | Concorrente p50 | Concorrente p95 | Sucesso |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 250 | 1 | 252 | 0,1116 | 0,1215 | 0,0943 | 0,1925 | 0,2344 | 26/26 |
| 250 | 3 | 756 | 0,2740 | 0,3099 | 0,2711 | 0,3220 | 0,5831 | 26/26 |
| 250 | 12 | 3.024 | 1,0887 | 1,1810 | 1,0754 | 2,1632 | 2,6254 | 26/26 |
| 250 | 36 | 9.072 | 3,3370 | 3,5293 | 3,2995 | 8,0701 | 8,4309 | 26/26 |
| 1.000 | 1 | 1.002 | 0,3563 | 0,3840 | 0,3522 | 0,6694 | 0,8197 | 26/26 |
| 1.000 | 3 | 3.006 | 1,0630 | 1,1725 | 1,0679 | 1,3301 | 2,3267 | 26/26 |
| 1.000 | 12 | 12.024 | 4,3828 | 4,4670 | 4,3776 | 5,4140 | 9,7009 | 26/26 |
| 1.000 | 36 | 36.072 | Timeout | Timeout | Timeout | Timeout | Timeout | 0/26 |

As latências estão em segundos. Os ensaios adicionais usaram 3.024 registros e quatro pares por cenário.

| Cenário | Sucesso | Lote p50 (s) | Lote p95 (s) |
| --- | ---: | ---: | ---: |
| annual_identical | 8/8 | 2,5841 | 2,7937 |
| annual_distinct | 8/8 | 2,5540 | 2,7363 |
| annual_month | 8/8 | 2,5023 | 2,7202 |
| annual_preview | 8/8 | 2,5144 | 2,5628 |

Nos 36.072 registros, o CPU p50 foi 13,4088 s na conexão fria, 13,3969 s na quente e 21,3606 s em concorrência. O lote concorrente durou 20,763 s. Foram observados 18 comandos SQLite, p50 de 0,0979 s para a consulta isolada com índice e pico RSS de 283,4 MiB. O orçamento nominal de 10 s tem pontos de verificação. O processamento não foi interrompido imediatamente em todas as etapas.

**Resultado parcial.** O corpus sintético de 250 registros mensais concluiu todas as consultas. O corpus de 1.000 registros mensais em 36 meses atingiu o limite em todas as tentativas. O proprietário autorizou a Fase 3.2 com essa limitação. Ficam no backlog a avaliação do volume acumulado real, a interrupção cooperativa e a análise de otimização estrutural. Os resultados da emulação continuam no relatório histórico. [Relatório da Fase 3.1](FINANCE_V17_FASE_3_1_RELATORIO.md)
