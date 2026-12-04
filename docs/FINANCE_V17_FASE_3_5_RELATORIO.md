# Finance V17 · Fase 3.5

## Diagnóstico e linha de base

A referência é a release 0.1.49-open-finance.1, schema 21, 83 ferramentas MCP. A branch master contém duas alterações de publicação após a tag, com a mesma árvore do add-on. A versão 0.1.50-open-finance.1 estava disponível na inspeção remota. A implementação usa um worktree dedicado e fixtures sintéticas.

A versão de referência autoriza e grava um vínculo por vez. Seu índice de créditos restringe a busca de pagamentos à mesma conexão. A liquidação de investimentos confirmada cai no grupo pendente por falta de mapeamento de `INVESTMENT_SETTLEMENT`. A cobertura representada na projeção depende de lançamentos e componentes observados. O valor total da fatura serve como limite de alocação.

A candidata valida o lote sobre um snapshot consistente e reaproveita o motor da consulta definitiva para a projeção. A escrita inicia após conferir o snapshot e grava vínculos e auditoria na mesma transação. O schema 22 conserva o diário anterior com sua sequência de leitura. Os dados do provedor, o razão manual e as classificações históricas conservam seus registros de origem.

## Requisitos e evidência

| Requisito | Implementação e ensaio | Limite observável |
|---|---|---|
| FIN-09.7 · Conciliação em massa | Seleção e contagens, prévia paginada, digests operacional e financeiro, confirmação atômica, resultado e reversão. Fixture com 20 vínculos e R$ 268.257,02. Falha na segunda gravação gera rollback integral. | Limite de 2.000 itens e corpo de 1 MB. |
| FIN-03.7 · Fatura interbancária | Contas e cartões declarados, débito bancário, crédito POSTED e referência para a fatura. Fixture com datas de lançamento divergentes. | O cruzamento depende de referência observada ou fica em revisão. |
| FIN-03.8 · Excedente | A alocação respeita o teto da fatura e a supressão respeita a parte representada. Fixture de R$ 150 em fatura de R$ 120 mantém R$ 30 pendentes. | O saldo de cobertura incerta continua visível. |
| FIN-04.1 · Liquidação de investimentos | Uma liquidação confirmada entra em ajuste de caixa. Há teste de exclusão das receitas efetivas. | Principal, impostos e tarifas exigem componentes identificados. |
| FIN-06.1 · Regras em massa | Até 50 revisões prospectivas com proteção de registros históricos, conflito observado ou estrutural, auditoria idempotente e reversão por revisão. | Condições ainda sem observabilidade mantêm a necessidade de revisão. |
| FIN-01.1 · Ocorrência | Ensaio de alteração de 30/11 para 10/11 por R$ 59,90 no Elo sintético. A reversão restaura as faturas e preserva a série. | A mudança real depende da confirmação posterior do titular. |
| FIN-10.1 · Segurança | REST com sessão e CSRF, MCP com escopos e token temporário. Ensaios de cliente incorreto, expiração, digest adulterado, snapshot obsoleto e confirmações concorrentes. | Sem resposta de confirmação, consulte a chave de idempotência. |
| FIN-02.1/02.2 · Transferências e portabilidade | Titularidade e tolerância explícitas, candidatura ambígua em revisão, aplicação posterior apenas contextual. Fixture de portabilidade com uma ou duas pernas reconhece o salário uma vez após conciliação. | Pluggy informa a data de lançamento das transações bancárias. Quando as datas adicionais de cartão estiverem presentes, aparecem como evidência distinta. |
| FIN-04.2 · Multimoeda e saldo externo | Duas remessas BRL/USD em fixtures, taxa efetiva por Decimal, aporte separado da aquisição e cobertura parcial para movimentações externas confirmadas. | A taxa efetiva inclui efeitos observados agregados. Extratos externos indisponíveis impedem provar despesas ou lucro. |
| FIN-04.3 · Proventos internacionais | Caixa de dividendos, retenções identificadas, ajustes assinados, taxas e valores em revisão. Fixture inclui estorno e tributo de sinal ambíguo. | A evidência explícita de tipo e sinal governa a identificação. |
| FIN-07 · Estornos | Vínculo parcial, integral ou composto pelo mesmo motor de alocações. Fixtures com um estorno parcial e quatro créditos contra a mesma compra. | Casos sem contrapartida ficam sinalizados para revisão. |
| FIN-03.9 · Cobertura | Projeção distingue cobertura de coleta, pendências, apropriação e pagamentos suprimidos. O objeto de cobertura declara que a completude do período continua indeterminada. | Sucesso da coleta é evidência operacional do provedor. |
| FIN-06.2 · Inteligência | Histórico confirmado, estabelecimento do provedor, MCC quando exposto, categoria, faixa de valor, direção, instituição e conta. Fixture de comerciante confirmado melhora cobertura sem promover PENDING. | Descrições genéricas e histórico conflitante mantêm revisão. |
| FIN-12.1 · Taxonomia | Prévia de nome, ordenação, ativação e arquivamento com referências e reversão. Testes REST, MCP e navegador. Proposta de hierarquia entregue à parte. | A reorganização real depende de autorização do titular. |
| FIN-11.1 · ARM64 | Medições de 100 a 2.000 registros, pacotes nativos e comparação com a imagem anterior. | A medição emulada e a imagem nativa de CI são diferentes de um Raspberry Pi com Home Assistant OS. |

As incongruências de data e valor permanecem explícitas. Proventos sem tipo verificável ficam em revisão. A regra de pagamento cruzado não presume que a soma de dívidas ou a ausência de compras prove a composição de uma fatura. Documentação primária para os campos usados [Pluggy Transactions](https://docs.pluggy.ai/en/docs/products/transactions), [Pluggy Credit Card Bills](https://docs.pluggy.ai/en/docs/products/credit-card-bills) e [SnapTrade Account Data](https://docs.snaptrade.com/docs/account-data).

## Compatibilidade e recuperação

A lista MCP com autorização integral passou de 83 para 97 ferramentas. A comparação entre as duas imagens mostrou definições idênticas para as 83 preexistentes. Os contratos novos são aditivos e compartilham o domínio entre REST e MCP.

O ensaio empacotado migrou 21 para 22, repetiu inicialização, preservou as 80 tabelas existentes e restaurou o backup com schema 21 na aplicação anterior. O teste de falha injeta uma instrução inválida no fim da migração e verifica versão, cursor anterior, repetição, integridade e chaves estrangeiras. O migrador anterior rejeita um banco já atualizado. O guia de migração descreve como preservar a cópia com operações posteriores à atualização.

## Regressão, concorrência e desempenho

O Windows executou 476 casos, com 472 aprovados e quatro testes de permissões POSIX de keyring delegados ao Linux. Os pacotes Linux AMD64 e ARM64 aprovaram 464 casos cada. As suítes com navegador rodaram separadamente no Windows e na validação Linux do GitHub. A base Windows tinha 455 aprovações e as mesmas quatro omissões de plataforma. A suíte dirigida do pacote tem 17 casos novos. [Qualificação nativa no GitHub Actions](https://github.com/ildegardes/finance-v2-ha/actions/runs/47423138243)

O stress repetiu 100 vezes classificação, conciliação, novas regras, reversão e reexecução idempotente. Um teste com duas confirmações concorrentes registrou uma operação e devolveu a mesma identificação na repetição. Em outro ensaio, o processo saiu imediatamente após inserir o primeiro vínculo. O SQLite devolveu zero vínculos e zero operações de lote, passou em integridade e permitiu repetir a mesma confirmação.

O stress legado de sincronização teve quatro falhas de admissão com contenção do SQLite na primeira tentativa da qualificação final. O reteste do mesmo código aprovou as 100 iterações. O ensaio emulado de quatro coletas e a consulta analítica de 20 mil movimentos também atingiram limites na própria imagem 0.1.49. O pacote ARM64 nativo aprovou os dois casos na regressão integral. As metas operacionais ARM64 emuladas para a Fase 3.5 foram atendidas nos volumes propostos.

Medições ARM64 emulado em segundos, três amostras por célula. A memória é o pico do processo. A classificação soma os tempos de prévia e confirmação da mesma repetição.

| Operação | Volume | 0.1.49 p50 / p95 | 0.1.50 p50 / p95 | Pico 0.1.50 |
|---|---:|---:|---:|---:|
| Classificação | 100 | 0,700 / 0,721 | 0,655 / 0,700 | 100,9 MiB |
| Classificação | 500 | 3,034 / 3,038 | 3,093 / 3,105 | 102,9 MiB |
| Classificação | 1.200 | 6,923 / 9,367 | 6,936 / 6,969 | 104,5 MiB |
| Classificação | 2.000 | 14,666 / 16,874 | 14,083 / 16,056 | 108,0 MiB |
| Conciliação em lote | 20 | operação individual na base | 0,323 / 0,687 | 103,4 MiB |
| Conciliação em lote | 100 | operação individual na base | 1,076 / 1,452 | 103,3 MiB |
| Conciliação em lote | 500 | operação individual na base | 4,648 / 4,945 | 106,7 MiB |
| Conciliação em lote | 1.200 | operação individual na base | 9,872 / 10,957 | 117,2 MiB |
| Conciliação em lote | 2.000 | operação individual na base | 17,271 / 17,943 | 129,6 MiB |
| Cadastro prospectivo em lote | 50 regras | operação individual na base | 1,480 / 1,651 | 103,1 MiB |
| Projeção com diagnósticos | 102 recursos, um mês | 0,315 / 0,374 | 0,176 / 0,215 | 103,2 MiB |
| Projeção com diagnósticos | 1.224 recursos, 12 meses | 2,240 / 2,451 | 1,435 / 1,477 | 103,2 MiB |
| Projeção com diagnósticos | 3.672 recursos, 36 meses | 5,437 / 5,674 | 4,641 / 4,786 | 115,4 MiB |

Os pares anuais idênticos foram de 4,052 s p50 para 3,416 s p50 por par. A projeção de 36 meses manteve 20 comandos SQLite. A prévia equivalente manteve 37. O MCP passou de uma a quatro respostas completas entre quatro consultas anuais simultâneas. Na rajada de oito consultas, as duas versões devolveram `QUERY_BUDGET_EXCEEDED`. Esse limite permaneceu visível e a leitura foi recuperada após o ensaio de saturação. A execução usa fixtures sintéticas e imagem ARM64 emulada, com a rede externa do contêiner desativada.

No lote de 2.000, a mediana correspondeu a 116 vínculos por segundo. O tempo médio de CPU para prévia mais confirmação foi de 18,006 s. O maior tráfego medido por chamada, somando requisição e resposta, foi de 595.447 bytes. Foram até 4.055 comandos SQLite entre as duas chamadas, com 22 na prévia. O volume de banco aumentou 8.736.768 bytes após inserir os movimentos sintéticos, confirmar e reverter os vínculos. As amostras brutas preservam medições de pico, p95, CPU, volume, comandos e reversão.

## Parecer de publicação

**GO técnico para publicar a versão 0.1.50-open-finance.1.** A publicação usa o repositório regular do Supervisor e a tag aponta para o código entregue. O manifesto da release vincula o commit às duas imagens verificadas, ao índice OCI e aos checksums dos arquivos. A homologação operacional pelo titular e o teste de desempenho no Raspberry Pi real são posteriores. A Fase 4 permanece fora do escopo.
