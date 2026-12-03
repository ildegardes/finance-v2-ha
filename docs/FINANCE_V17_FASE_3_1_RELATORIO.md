# Finance V17 — Fase 3.1

O proprietário posteriormente homologou em parte a candidata em hardware físico. O adendo registra os resultados nativos e conserva abaixo as observações históricas da emulação. [Homologação nativa da Fase 3.1](FINANCE_V17_FASE_3_1_HOMOLOGACAO_NATIVA.md)

## Decisão

**GO de engenharia para revisão e homologação pelo proprietário. NO-GO operacional e financeiro até a validação do proprietário.** O candidato preservou os resultados financeiros e reduziu o custo da consulta ajustada. A latência anual segue acima da meta de engenharia no ARM64 emulado. As duplas de 36 meses com diagnóstico ainda atingem o orçamento da API. A Fase 3.2 e a Fase 4 seguem pendentes de autorização. A visão inicial permanece bancária.

## Base, schema e candidato

| Item | Valor |
| --- | --- |
| Repositório | `ildegardes/finance-v2-ha` |
| Branch do candidato | `codex/finance-v17-fase-3-1` |
| Worktree isolado | `G:/Codex/FinanceV17-Fase3-1` |
| Base Fase 3 | `438332065159f3731cf58156b8c3fed3ce06d3f2` e `d4c9b1ec3f15c64192862ef3a091c7f8885cf290` |
| Base Fase 2 | `674b2a89b747550567977465cb95fe1fb2c1b097` e `d5fa1d3d187d3c761c694a48625a5dccee2906ed` |
| Base Fase 1 verificada | `3d1aa6f27b04e3afbc0daf5bd53f15afcf6bed00` |
| Aplicativo | `0.1.44-open-finance.1` |
| Schema efetivo | **18**. Migration `018_finance_projection_links` |
| Commit de implementação | `7bd029b` |
| Tag do candidato | `v0.1.44-open-finance.1`. O SHA completo do commit apontado pela tag consta no `RELEASE_MANIFEST.json` da candidata |
| Distribuição | [Candidata 0.1.44-open-finance.1](https://github.com/ildegardes/finance-v2-ha/releases/tag/v0.1.44-open-finance.1) |
| Release estável de referência | `v0.1.43-open-finance.1` em `master`, com schema 16 |

A branch da Fase 3 estava limpa em `4383320`. A sequência 17→18 já vinha da Fase 2. A referência a schema 17 no relatório da Fase 3 descrevia a origem do teste de upgrade. O texto foi corrigido no candidato. O teste sintético cria o esquema 17, aplica exatamente a migration 18, verifica reaplicação vazia e restauração com fonte e backup compatíveis. O ensaio adicional na imagem candidata partiu do schema de distribuição 16 e aplicou [17, 18], com `integrity_check=ok` e zero falhas de chave estrangeira. O diff de migrations da Fase 3.1 está vazio.

## Profiling e alterações

A reprodução oficial utilizou os dois scripts existentes antes das alterações. O corpus original teve 250 transações e dois consolidados de cartão por mês, com as mesmas regras e decisões sintéticas em ambas as versões. Docker Desktop em Windows x64 executou Linux ARM64 `aarch64` emulado, rede desativada, montagens de código somente leitura e SQLite descartável. O baseline foi repetido com quatro leituras isoladas de cada modo, uma dupla simultânea por janela e 10 s de orçamento vigente. A variante offline de 45 s foi usada na reprodução do baseline de 36 meses para observar as conclusões. O candidato principal usou oito leituras frias, oito quentes e uma dupla por janela. As medições de matriz no Windows usaram 12 leituras por modo e a serialização JSON do resultado. As duplas de cenários distintos usaram 12 pares no Windows. São percentis por posição, em segundos. Nos lotes pequenos p95 e p99 coincidem frequentemente. Percentis de conclusão só consideram sucessos e acompanham o denominador completo. Conexão fria significa conexão SQLite nova, com cache do sistema operacional possivelmente aquecido. Quente reutiliza a conexão e, no benchmark original, executa uma consulta de aquecimento.

`cProfile` mediu chamadas, tempo próprio e acumulado após criar a fixture. `tracemalloc` foi executado em amostra separada para estimar alocações da consulta. `set_trace_callback` contou instruções SQLite, incluindo a transação. O processo inteiro fornece tempo de CPU e RSS de pico. No ensaio pareado, cada worker informa também seu tempo de CPU de thread. A serialização do corpo foi medida separadamente com JSON compacto. Os perfis incluem SQLite execute e fetch, JSON, fatos da classificação, resolução de regras, índices em memória, conciliações, construção de fatos, apropriação, residuais, filtros, agregação, hierarquia, diagnóstico, ponte, seleção de página, rastreio, prévia e token. A ordenação da página na base está dentro de `_report`; no candidato é identificável como `_page_facts`. A verificação do digest compara um token canônico recalculado dentro da transação; o CLI mede esse caminho e o teste diferencial verifica o valor exato.

| Perfil anual Windows, 3.024 linhas sintéticas | Base, s acumulados | Candidata, s acumulados |
| --- | ---: | ---: |
| Consulta diagnóstica total | 0,591 | 0,345 |
| Captura do snapshot | 0,469 | 0,218 |
| Token integral de snapshot | 0,060 | 0,057 |
| Diagnóstico, inclusive ponte | 0,021 | 0,016 |
| Prévia com plano e serialização | 0,683 | 0,417 |
| Plano e verificação por token | 0,552 | 0,301 |
| Pico de alocação Python na consulta diagnóstica | 15.257.611 bytes | 10.696.714 bytes |

A base executou aproximadamente 3 mil construções de fatos de classificação e 8,5 mil chamadas de normalização no perfil anual. O SQLite somou cerca de 16 ms entre execute e fetch nesse perfil. O custo maior concentrou-se na montagem do snapshot. O tempo de perfil tem sobrecarga, e tempos cumulativos sobrepõem chamadas filhas. A pequena mudança no custo do token concentra o ganho nas outras etapas. A cópia versionada do perfil substitui prefixos absolutos por caminhos relativos.

- Cada observação é desserializada com um decoder decimal da leitura. A criação da origem materializa a decisão uma vez. A estrutura retém dados auxiliares para prévia apenas nas identidades que recebem overrides.
- A leitura reutiliza a evidência de conexão já coletada pelo classificador. A contagem usual cai de 19 para 18 instruções e a prévia de 31 para 30. O encoder conserva byte a byte a codificação usada em identidades e digests.
- A normalização e a leitura de decisões idênticas usam dicionários limitados à requisição, com 2.048 e 1.024 entradas. Nenhuma identidade é fundida. A decisão classificada continua própria da observação. Fatos, origens e dados de classificação usam estruturas com slots para reduzir a sobrecarga por objeto.
- A consulta avalia só os filtros enviados. Para páginas iniciais pequenas, usa seleção limitada dos fatos na mesma ordenação e conserva a estabilidade dos empates. A hierarquia e o total mantêm o conjunto completo. A tabela de pagamentos acumula parcelas somente para referências de pagamento, com as mesmas disposições e métricas.
- A interface da Fase 3 já solicita `diagnostics=1` apenas na aba de diagnóstico. A visão ajustada apresenta cobertura essencial e pendências com a resposta comum. Cada resposta com diagnóstico inclui seus totais e seu token do mesmo snapshot; a interface descarta respostas obsoletas pela geração da consulta. A consulta resumida medida é interna, usada na prévia. As consultas com hierarquia e página são a mesma API, com páginas diferentes.

### Alternativas e escala

O histórico integral continua disponível à conciliação. Uma transação fora do período pode completar vínculo de fatura ou transferência, representar estorno, afetar residual ou invalidar o digest. Aplicar um corte antes desse trabalho mudaria o conjunto de evidências. Na dupla anual/mensal, ambas leem o corpus anual e depois filtram. A leitura e as agregações são lineares em registros e fatos, além do custo de avaliar as regras elegíveis por observação. Apropriação e alocações preservam a ordenação cronológica. O token ordena identidades. Para uma página inicial com limite pequeno `k` e `N` fatos, a seleção usa memória auxiliar proporcional a `k` e tempo até `O(N log k)`; ordenação completa permanece quando a página abrange parcela relevante.

O plano SQLite manteve a busca por recurso, conexão e conta em `of_resource_record_order`. A consulta forçada com `NOT INDEXED` varreu a tabela. No baseline de 36 meses, a microconsulta isolada de cerca de 3 mil linhas teve p50 de 80,5 ms com índice e 79,4 ms com varredura. O diário de vínculos manteve buscas pelo índice composto de ID e revisão. Estes resultados não demonstram benefício sustentado que justifique novo índice, custo de escrita ou crescimento da base. O orçamento da API é 10 s. A Estratégia B ficou na reutilização interna. Coalescer chamadas de snapshots diferentes permitiria reutilizar evidência obsoleta. A materialização incremental é uma alternativa para avaliação futura. Exigiria dependências por origem e versão de regra, reconstrução idempotente, troca atômica de uma geração completa, recuperação com base canônica e avaliação de armazenamento, escrita e migrations.

## Desempenho e conclusão

| Janela / registros | Base fria p50/p95/p99 (s) | Candidata fria p50/p95/p99 (s) | Candidata quente p50/p95/p99 (s) | Candidata concorrente p50/p95/p99 (s) | CPU p50 fria/quente candidata (s) | RSS pico candidata |
| --- | --- | --- | --- | --- | --- | --- |
| 1 / 252 | 0,4851 / 0,5544 / 0,5544, 4/4 | 0,3544 / 0,3881 / 0,3881, 8/8 | 0,3505 / 0,7323 / 0,7323, 8/8 | 0,7126 / 0,8605 / 0,8605, 2/2 | 0,3533 / 0,3497 | 103,1 MiB |
| 3 / 756 | Janela adicional | 1,0418 / 1,1356 / 1,1356, 8/8 | 1,0021 / 1,4778 / 1,4778, 8/8 | 1,7406 / 2,1738 / 2,1738, 2/2 | 1,0417 / 1,0932 | 107,3 MiB |
| 12 / 3.024 | 5,3139 / 5,9086 / 5,9086, 4/4 | 3,8312 / 4,3612 / 4,3612, 8/8 | 3,6053 / 4,1654 / 4,1654, 8/8 | 7,7889 / 8,6675 / 8,6675, 2/2 | 4,0162 / 3,9330 | 124,9 MiB |
| 36 / 9.072 | Timeout, 0/4 | Timeout, 0/8 | Timeout, 0/8 | Timeout, 0/2 | 12,6844 / 12,4770 | 160,1 MiB |

A latência fria anual com diagnóstico caiu cerca de 28%. No baseline a dupla anual terminou 1/2, e o lote levou 10,209 s. No candidato terminou 2/2, em lote de 8,736 s. Em 36 meses o lote do candidato levou 16,473 s com ambos os trabalhos interrompidos por orçamento. O script original sem diagnóstico conseguiu concluir uma leitura de 36 meses em 9,550 s. A prévia de 36 meses excedeu o orçamento. A prévia anual no caminho original passou de 6,222 s para 4,082 s, em amostras individuais. A medição da API é do motor no backend, sem incluir transporte HTTP.

A referência de 36 meses offline na repetição do baseline atingiu p50 fria de 15,2993 s e p50 concorrente de 31,6833 s. A medição histórica da Fase 3 registrava 16,7333 s e 30,7666 s respectivamente. A candidata offline concluiu 3/3 frias com p50/p95/p99 de 9,5116 / 9,5619 / 9,5619 s, 3/3 quentes com 9,6296 / 9,6449 / 9,6449 s e 2/2 concorrentes com 23,1946 / 24,6916 / 24,6916 s. O p50 frio caiu cerca de 38% e o concorrente caiu cerca de 27% na reprodução. O pico de RSS foi 169,5 MiB. O ensaio usa limite offline de 45 s e ocorre em outra campanha, com carga diferente no host. O orçamento vigente da API continua em 10 s. A repetição adicional com orçamento de 10 s e sem a matriz do Windows concorrendo no host obteve fria 0/4, sem percentis de conclusão, quente 0/4, sem percentis de conclusão e dupla 0/2, sem percentis de conclusão. Os logs preservam CPU, memória, p50, p95, p99, amostras, timeouts e planos por volume.

### Matriz Windows x64 e custo dos modos

| Registros por mês | Janela | Diagnóstico base p50/p95/p99 (s) | Diagnóstico candidata p50/p95/p99 (s) |
| --- | --- | --- | --- |
| 250 | 1 | 0,0319 / 0,0398 / 0,0398 | 0,0205 / 0,0241 / 0,0241 |
| 250 | 3 | 0,0900 / 0,0969 / 0,0969 | 0,0587 / 0,0635 / 0,0635 |
| 250 | 12 | 0,3678 / 0,4132 / 0,4132 | 0,2251 / 0,2344 / 0,2344 |
| 250 | 36 | 1,1432 / 1,1526 / 1,1526 | 0,7183 / 0,7595 / 0,7595 |
| 1.000 | 1 | 0,1192 / 0,1280 / 0,1280 | 0,0738 / 0,0804 / 0,0804 |
| 1.000 | 3 | 0,3747 / 0,4530 / 0,4530 | 0,2274 / 0,3001 / 0,3001 |
| 1.000 | 12 | 1,5264 / 1,5766 / 1,5766 | 1,0007 / 1,3742 / 1,3742 |
| 1.000 | 36 | 4,9738 / 5,0775 / 5,0775 | 2,9208 / 3,0879 / 3,0879 |

Todas as células de diagnóstico Windows concluíram 12/12 em cada versão. A maior janela de 36.072 linhas melhorou 41% no p50. Seu pico RSS na série diagnóstica caiu de 230,3 para 183,5 MiB. Os dois perfis usaram duas faturas por mês, além das evidências fixas da fixture. No ensaio ARM64 emulado de densidade 1.000, houve uma tentativa isolada por janela e versão, com diagnóstico. Um mês passou de 1,8640 s para 1,2049 s e três meses de 5,4390 s para 3,3741 s. No anual e em 36 meses, cada versão concluiu 0/1. A amostra de estresse complementa a matriz de 12 repetições no Windows.

| Modo anual, 250 por mês | Base p50 (s) | Candidata p50 (s) |
| --- | ---: | ---: |
| Resumido interno | 0,2921 | 0,1597 |
| Hierarquia e página padrão | 0,3498 | 0,2158 |
| Página 2 com até 200 fatos | 0,3581 | 0,2162 |
| Diagnóstico integral | 0,3678 | 0,2251 |
| Prévia financeira com simulação | 0,4251 | 0,2839 |
| Plano e token sem simulação | 0,3360 | 0,2101 |

Cada modo acima completou 12/12 em cada versão. A diferença observada no p50 entre diagnóstico e hierarquia com a mesma página padrão foi de 18 ms na base e 9 ms no candidato. Modo resumido conserva os totais e a cobertura essencial, com custo inferior.

### Pares anuais no Windows

| Disputa | Base p50/p95 do lote (s) | Candidata p50/p95 do lote (s) |
| --- | --- | --- |
| Recortes idênticos | 0,7877 / 0,8143 | 0,4901 / 0,5137 |
| Filtros distintos | 0,7634 / 0,7800 | 0,4637 / 0,5126 |
| Anual e mensal | 0,7656 / 0,7819 | 0,4710 / 0,4820 |
| Anual e prévia financeira | 0,8075 / 0,8193 | 0,5120 / 0,5410 |

Foram 12/12 pares concluídos por cenário e versão. A variante trimestral de 1.000 por mês adicionou contas e cartão, regras, aplicações automáticas, estorno, pagamento sem vínculo e fatura parcial atestada. Diagnóstico de 0,3587 para 0,2171 s no p50 e prévia de 0,4272 para 0,2744 s. Todos os modos desse cenário completaram 12/12.

| Meta de engenharia no ARM64 emulado | Resultado |
| --- | --- |
| Mensal p50 ≤ 0,300 s e p95 ≤ 0,750 s | Parcial. p95 atingido em fria e quente |
| Trimestral p50 ≤ 0,500 s e p95 ≤ 1,000 s | Acima da meta nas duas medidas |
| Anual p50 ≤ 1 s e p95 ≤ 2 s | Acima da meta. Todas as amostras isoladas concluíram |
| 36 meses p50 ≤ 2 s e p95 ≤ 4 s | Acima da meta. A medição offline e o reteste distinguem o custo das conclusões. As duplas com diagnóstico continuam atingindo o orçamento |
| Anuais concorrentes p50 ≤ 2 s e p95 ≤ 4 s | Acima da meta. As duas chamadas concluíram sob o orçamento |
| Critério operacional de 12 e 36 meses, isolados e concorrentes | Pendente no Pi 4 físico. A dupla de 36 meses ainda excede o orçamento na emulação |

### Reprodução

A raiz de importação deve ser `finance-v17/src` e `tests`, separadas pelo separador de caminhos da plataforma. Use o mesmo runtime e conjunto de dados ao comparar versões. Os comandos abaixo usam o caminho à fonte original como argumento na verificação diferencial.

```text
python tests/benchmark_open_finance_adjusted.py --months 1 12 36 --per-month 250
python tests/benchmark_open_finance_stage3.py --months 1 12 36 --per-month 250 --iterations 4
python tests/benchmark_open_finance_stage3.py --months 1 3 12 36 --per-month 250 --iterations 8
python tests/benchmark_open_finance_stage3.py --months 36 --per-month 250 --iterations 3 --offline-budget 45
python tests/benchmark_open_finance_stage31.py --months 1 3 12 36 --per-month 1000 --samples 12
python tests/benchmark_open_finance_stage31.py --months 12 --per-month 250 --samples 0 --pairs 12
python tests/benchmark_open_finance_stage31.py --months 12 --samples 0 --modes diagnostics preview digest --profile --allocations
python tests/verify_open_finance_stage31_equivalence.py <worktree-da-fase-3>
```

[Dados brutos, em JSONL, perfis e regressão](open-finance/fase-3-1-evidencias/).

## Equivalência, concorrência e regressão

O comparador carrega a implementação da Fase 3 em namespace separado. Para as consultas, ambas as implementações leem a mesma transação SQLite, incluindo o token de snapshot. Foram comparadas 61 respostas ajustadas completas, cinco planos de classificação, três prévias financeiras e dois caminhos exclusivos do digest. A comparação cobre identidades, moedas, valores e escala decimais, datas, categorias, participação, exclusões, supressões, vínculos, cobertura, resíduos, qualidade, hierarquias, drill-down, paginação e ponte. A amostra contém consultas sem dados, disposições, filtros de conta e cartão, páginas vazias e primeira página limitada.

| Aceite | Resultado sintético |
| --- | --- |
| A — Mensal | R$ 26.000 de receita, R$ 14.000 de consumo, R$ 8.000 de aporte, R$ 12.000 de capacidade de poupança e R$ 4.000 de resultado. R$ 85.000 excluídos em cada direção. R$ 6.000 suprimidos por duplicidade. Delta inexplicado zero |
| B — Anual | Bruto de R$ 1.860.000 e R$ 1.800.000. Receitas de R$ 240.000, consumo de R$ 180.000, resultado de R$ 60.000 e exclusões assimétricas |
| C — Fatura | R$ 5.000 apropriados ao longo da substituição do residual em R$ 5.000, R$ 1.500, R$ 500 e zero. Divergência negativa preservada |
| D — Conciliação | R$ 4.000 antes, R$ 2.000 conciliados uma vez e R$ 4.000 após reversão. Trilha e registros preservados |
| Pagamentos sem vínculo | Mesma separação entre provisório, retido e parcela com evidência. Vínculo depende da comprovação e supressão limitada ao valor representado |
| Concorrência | Snapshot capturado antes da sincronização sintética, classificação ou confirmação permaneceu idêntico. A próxima leitura teve novo token. Uma consulta cancelada liberou a transação e permitiu contingência na mesma conexão |
| Regressão Windows | 413 casos, 409 aprovados e 4 de keyring POSIX omitidos no Windows |
| Regressão Linux ARM64 | 42/42 na imagem candidata ARM64 emulada, incluindo quatro de keyring e quatro de concorrência |
| Transporte, UI e estresse | Oito scripts de navegador, testes WSGI/Playwright, seis verificações MCP e 100/100 iterações C6R |

`FINANCE-ADJUSTED/1`, `FINANCE-ADJUSTED-DIAGNOSTICS/1`, classificação v2, conciliação e digests preservaram seus contratos. Sessões, autenticação, CSRF, OAuth, escopos, privacidade, `finance_get_summary`, saldos observados, extrato original e MCP continuam com a semântica vigente. A versão anunciada em MCP segue a versão do aplicativo.

## Homologação exclusiva do proprietário

### Preparação e execução sintética no Home Assistant OS

1. Identifique a versão e o SHA pelo manifesto da release candidata. Verifique `SHA256SUMS` dos arquivos. Faça um backup prévio do add-on instalado pelo Supervisor e guarde o arquivo com a versão que o produziu. Mantenha o Finance V17 instalado em execução, com seu diretório e suas configurações próprios.
2. Para medir no Pi físico, extraia `finance-v17-0.1.44-benchmark-home-assistant.zip` e copie a pasta `finance_v17_benchmark_31` para o compartilhamento **local_apps** do Samba ou seu equivalente **addons** na instalação. Use o mecanismo local já disponível ao proprietário. Atualize a lista de apps e instale **Finance V17 — benchmark sintético 3.1** em **Apps locais**. O slug separado no Supervisor é `local_finance_v17_benchmark_31`. O Supervisor executa o build e inicia o app. [Teste em dispositivo real, Home Assistant](https://contributors.home-assistant.io/apps/guides/testing/)
3. O app de benchmark inicia manualmente, sem portas publicadas e sem montar diretórios de produção. O processo usa SQLite sintético temporário em `/tmp`, até dois workers simultâneos, limite de 768 MiB de espaço virtual e 900 s de CPU por processo. Reserve cerca de 1 GiB de armazenamento livre para build, imagem e fixtures, além do espaço do backup. O build obtém a imagem-base e dependências publicadas. Durante o teste, o uso de CPU, memória e disco pode competir com os serviços do HAOS. Acompanhe o Supervisor e interrompa apenas o app de benchmark se houver pressão.
4. Inicie o app de benchmark e guarde seus logs do início até `FINANCE_V17_BENCHMARK_DONE`. A primeira linha identifica `aarch64`, versão e schema. O teste executa A–D, cobertura, conciliação e concorrência. Em seguida mede 1, 3, 12 e 36 meses nas densidades 250 e 1.000, conexão nova, conexão reutilizada e 2 consultas simultâneas. O último bloco separa pares anuais idênticos, anuais com filtro distinto, ano/mês e ano/prévia. Registre Pi 4, RAM, meio de armazenamento, versão HAOS e carga de fundo. Registre p50/p95/p99, numeradores, denominadores, CPU em segundos, RSS em MiB e `QUERY_BUDGET_EXCEEDED`. O Supervisor também disponibiliza estatísticas e logs do app. [Estatísticas de apps do Supervisor](https://contributors.home-assistant.io/apps/supervisor-api/apps/#usage-and-logs)
5. O mínimo operacional é concluir as consultas de 12 e 36 meses, isoladas e concorrentes, dentro do orçamento vigente no ambiente físico representativo. Guarde os logs antes de parar e desinstalar **apenas** o app de benchmark. O Supervisor remove o contêiner. Apague somente a pasta isolada copiada para o catálogo local quando a homologação terminar.

### Atualização manual, conferência financeira e retorno

- Para conferir a interface da candidata, extraia a pasta `finance-v17` de `finance-v17-0.1.44-source.zip` para uma pasta local separada. Na cópia do manifesto, use nome distinguível, slug `finance_v17_candidate_31`, início manual e porta externa livre, por exemplo `8766/tcp: 18766`. Remova o mapeamento `ssl` se o teste dispensar TLS privado. Preserve o container na porta 8766. No Supervisor, instale a instância local do candidato e configure um token próprio. Deixe integrações e coletas desabilitadas na instalação sintética. O schema 18 é criado por migrations no `/data` exclusivo desse app. Para atualizar uma instalação isolada, substitua apenas os arquivos desse catálogo local pelo novo candidato, reaplique os mesmos ajustes locais, atualize a lista e reconstrua o app isolado.
- Com dados sintéticos, alterne entre Bancária, Financeira ajustada e Diagnóstico. Use as ferramentas de rede do navegador para confirmar prazo, status e resposta de cada consulta e guardar apenas metadados. Faça recortes mensal, trimestral, anual e plurianual e dispare duas leituras em abas separadas para confirmar a experiência HTTP. Verifique IDs de origem, os vínculos autorizados de fatura e a cobertura parcial. Confira A–D pelos logs do app de benchmark.
- A homologação financeira real é uma ação posterior do proprietário. Em cópia isolada que o proprietário tenha escolhido autorizar, restaure apenas um backup consistente e compatível com a fonte que o produziu. Verifique saldos e extrato antes e depois da migração, schema, histórico e integridade, receitas efetivas, consumo, aportes, exclusões, faturas e resíduos, pagamentos sem vínculo, conciliações e reversões. Compare os totais mensais e anuais e as diferenças da ponte. Guarde os dados e logs financeiros localmente. Informe apenas o resultado e códigos de falha sanitizados.
- Para rollback sintético, pare e remova a candidata isolada. Para rollback de uma cópia que tenha recebido migração, restaure o **par artefato anterior e backup pré-atualização** correspondente. Uma imagem da distribuição 0.1.43 espera schema 16, e uma fonte da Fase 1 espera schema 17. Para comparação com Fase 3, a fonte e o banco do par continuam em schema 18. Valide a inicialização e a integridade do par. Uma eventual atualização da instância principal depende das duas homologações e de decisão explícita posterior.

## Backlog preservado para 3.2

| Entrega | Escopo preservado |
| --- | --- |
| De onde veio | Card independente do Sankey. Receitas efetivas, salários e proventos, categorias/subcategorias, percentuais, resgates/devoluções separados, entradas a classificar e ignoradas. Drill-down, classificação individual e em lote, ignorar/incluir e criação de regras |
| Para onde foi | Card independente. Saídas ajustadas, consumo e aportes, categorias/subcategorias, percentuais, saídas a classificar, ajustes e ignoradas. Drill-down, classificação e regras |
| Central de classificação | Ações rápidas, editor avançado, terminologia simplificada, navegação contextual, preservação de filtros, atualização dos indicadores e distinção de impactos |
| Visão final | Adoção da ajustada como padrão condicionada às homologações. Bancária bruta acessível para auditoria. Sankey em escopo futuro autorizado |

A recomendação é revisar a candidata e reunir medições do proprietário antes de autorizar a Fase 3.2. Os dois cards e a Central podem reutilizar o motor canônico. Os portões operacionais e financeiros seguem independentes do parecer de engenharia.

## Estado final

```text
FASE_3_1_STATUS=PARTIAL
ENGINEERING_VALIDATION_STATUS=PASS
PROFILING_STATUS=PASS
OPTIMIZATION_STATUS=PASS
FINANCIAL_EQUIVALENCE_STATUS=PASS
MONTHLY_PERFORMANCE_STATUS=PARTIAL
ANNUAL_PERFORMANCE_STATUS=PARTIAL
MULTIYEAR_PERFORMANCE_STATUS=PARTIAL
CONCURRENT_PERFORMANCE_STATUS=PARTIAL
CACHE_CONSISTENCY_STATUS=PASS
ARM64_EMULATED_STATUS=PASS
RASPBERRY_PI_4_NATIVE_STATUS=PENDING_OWNER_VALIDATION
REAL_DATA_VALIDATION_STATUS=PENDING_OWNER_VALIDATION
SCHEMA_VERIFICATION_STATUS=PASS
REGRESSION_TEST_STATUS=PASS
MCP_REGRESSION_STATUS=PASS
CARDS_BACKLOG_PRESERVED=PASS
VERSIONING_STATUS=PASS
GITHUB_PUBLICATION_STATUS=PASS
CANDIDATE_VERSION=0.1.44-open-finance.1
CANDIDATE_COMMIT=SHA completo no RELEASE_MANIFEST.json
CANDIDATE_TAG=v0.1.44-open-finance.1
CANDIDATE_URL=https://github.com/ildegardes/finance-v2-ha/releases/tag/v0.1.44-open-finance.1
OWNER_VALIDATION_PROCEDURE_STATUS=PASS
ORIGINAL_CHECKOUT_PRESERVED=True
PRODUCTION_MODIFIED=False
DEFAULT_VIEW_CHANGED_IN_PRODUCTION=False
PUSH_EXECUTED=True
DEPLOYMENT_EXECUTED=False
```
