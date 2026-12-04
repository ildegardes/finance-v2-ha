# Finance V17 · Fase 3.4 · Diagnóstico inicial

## Referência de distribuição

O repositório oficial é `ildegardes/finance-v2-ha`. O canal do Supervisor é a branch `master`, identificada pelo commit `2fa889419d36a7f6e5b23a29a4f2232352199d4e` na abertura da fase. A API do GitHub apontou a release estável `v0.1.48-open-finance.1`, alvo `1cd3ed7f37c9038beb5b87599ab18f6058162966`, com imagem ARM64 e cinco outros assets. O add-on declara `aarch64` e `amd64` e é construído pelo Supervisor a partir do Dockerfile da branch. O workflow oficial constrói e testa as duas arquiteturas. Atualmente, o manifesto do Supervisor não referencia um registry de imagens.

## Estado inicial e plano

| Itens | Causa observada no código publicado | Caminho de implementação |
| --- | --- | --- |
| FIN-01 | O motor possui override individual de forma de pagamento. Vencimento explícito é rejeitado para cartões, cuja data de obrigação vem da fatura. | Dimensionar a edição isolada com as invariantes da fatura e cobrir prévia, conflito e reversão. |
| FIN-02 | OWN_TRANSFER já sai do fluxo ajustado sob participação padrão. O fluxo de conciliação não propõe automaticamente pares bancários. | Indexar pares candidatos, exigir evidência de titularidade e unicidade mútua. |
| FIN-03.1–3.5 | O catálogo nativo usa expressões ancoradas. O contrato põe em PENDING um nativo sem evidência de instituição, mesmo que a regra tenha revisão CONFIRMED. A projeção já calcula cobertura, evidência de pagamento e residual. | Expandir reconhecimento com evidência verificável, manter status bancário separado e aproveitar o diagnóstico e as alocações canônicas. |
| FIN-04 | O padrão B3 nativo cobre saída. A entrada e as frações exigem avaliação adicional, preservando os registros confirmados. | Reconhecer descrições inequívocas sem atribuir ticker ausente. |
| FIN-05, FIN-06 | A classificação histórica simula uma regra por vez. O agrupamento operacional não faz parte do contrato atual. | Avaliar regras locais e grupos em uma leitura consistente. Registrar prioridades, divergências e dados insuficientes. |
| FIN-07 | A natureza REVERSAL existe. Falta investigação de contrapartidas para revisão consolidada. | Propor candidatos com contexto de conta, moeda, data e indícios explícitos de estorno. |
| FIN-08 | As Fases 3 e 3.1 registram limite de consulta diagnóstica simultânea e plurianual em ARM64 emulado. A qualificação .48 também reproduziu o limite da fila SQLite. | Medir a versão publicada e a candidata sob a mesma carga sintética. Limitar paginação e volume sem fragmentar transações. |
| FIN-09 | As escritas existentes são ligadas a um digest, mas aceitam uma decisão e até 100 movimentos. | Usar a classificação, a prévia ajustada e o diário de eventos oficiais numa operação multicategoria compartilhada. |

Os números da homologação estão registrados como evidência fornecida pelo titular. A referência local foi levantada com dados sintéticos. A reprodução de cada cenário distingue reconhecimento, qualidade e cobertura do provedor, configuração da regra e validação do cliente MCP.

## Referência de desempenho

Os scripts existentes iniciaram antes das mudanças do domínio. Usaram 100 recursos sintéticos por mês e janelas de 1, 12 e 36 meses, duas duplas anuais e diagnósticos com a política de tempo publicada. No Windows AMD64, a janela de 36 meses com 3.672 recursos completou 5/5 diagnósticos e 5/5 prévias. Os p50 foram 0,2994 s e 0,3685 s, com 20 e 37 instruções SQLite e pico de RSS de 56,3 MiB. O caminho MCP anual via loopback concluiu as 13 chamadas normais com 1, 4 e 8 leitores. O teste de saturação artificial encerrou com conexão abortada pelo host. No ARM64 emulado, a execução carrega o pacote do contêiner .48 e utiliza banco sintético descartável. O relatório comparativo deve registrar todos os denominadores e timeouts.

Referências internas da análise: Fases 2, 3, 3.1 e 3.3 e relatório de prefixo literal.
