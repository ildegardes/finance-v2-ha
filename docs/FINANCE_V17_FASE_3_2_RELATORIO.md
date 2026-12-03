# Finance V17 — Fase 3.2

## Parecer

**GO de engenharia para disponibilização da candidata e revisão isolada pelo proprietário. NO-GO para iniciar a Fase 4 até a revisão, as homologações da candidata e a autorização explícita.** A visão ajustada pode ser aberta pelo painel ou pelo Open Finance. Produção, padrão de navegação e contratos MCP foram preservados. A limitação conhecida para histórico de maior densidade permanece registrada.

| Item | Referência |
| --- | --- |
| Base | `253308da792f771d222746a74ca19a403101b7db`, tag `v0.1.44-open-finance.1`, schema 18 |
| Ambiente de trabalho | `G:/Codex/FinanceV17-Fase3-2` |
| Branch remota | `codex/finance-v17-fase-3-2` |
| Implementação | `b01f21e` |
| Candidata | `0.1.45-open-finance.1`, tag `v0.1.45-open-finance.1`, schema 18 |
| Commit publicado | A tag aponta para o commit integral registrado em `RELEASE_MANIFEST.json`. Consulte também `git rev-parse v0.1.45-open-finance.1^{commit}` |
| Distribuição | [GitHub — pré-release 0.1.45-open-finance.1](https://github.com/ildegardes/finance-v2-ha/releases/tag/v0.1.45-open-finance.1) |

### Homologação física anterior

O proprietário executou a candidata 0.1.44 no Raspberry Pi 4 com Home Assistant OS e reportou o marcador de conclusão, 30 testes funcionais aprovados e 214/240 consultas concluídas. A matriz com 250 registros por mês completou as quatro janelas. Em 36.072 registros, as 26 tentativas atingiram o orçamento nominal. CPU e duração do lote mostram que o processamento pode continuar além de 10 s antes de alcançar um ponto de verificação. O pico de RSS foi 283,4 MiB. A documentação conserva os ensaios históricos emulados e separa os resultados nativos informados pelo proprietário. [Adendo de homologação nativa](FINANCE_V17_FASE_3_1_HOMOLOGACAO_NATIVA.md) · [Relatório histórico](FINANCE_V17_FASE_3_1_RELATORIO.md).

## Cards, filtros e fonte única

O painel financeiro ajustado e a aba correspondente do Open Finance montam o mesmo componente. Cada abertura ou consulta explícita dispara um `GET /api/v2/open-finance/adjusted?view=cards`. Os cards, indicadores, taxas e gráfico vêm desse único resultado. O frontend formata moeda e percentuais. O cálculo financeiro, a classificação, o calendário de apropriação e a política de faturas continuam no motor canônico SQLite e Decimal.

- **De onde veio** organiza entradas, receitas efetivas, salários, rendimentos, outras receitas, resgates, devoluções de capital, ajustes e pendências. Receitas efetivas têm uma apresentação separada. Resgates e devoluções preservam sua classificação financeira.
- **Para onde foi** apresenta saídas ajustadas, consumo, aportes, ajustes e pendências. Rendimentos, aplicações voluntárias e instrumentos identificados preservam suas categorias e sua natureza. Liquidações da B3 com descrição genérica continuam disponíveis para revisão, com produto e ticker editáveis quando há evidência.
- Os dois cards oferecem hierarquia por grupo, categoria e subcategoria com dados do backend. A ausência de categoria ou subcategoria é indicada explicitamente. Período mensal, anual ou personalizado, moeda, instituição/conexão, conta, cartão, categoria, subcategoria, natureza e ticker compõem o recorte por data de apropriação.
- Grupos de receita usam receitas efetivas como denominador. Grupos de saída usam saídas ajustadas. As categorias de consumo usam consumo como denominador. Outras categorias usam a direção ajustada correspondente. O painel mostra separadamente taxas de aporte, consumo e poupança relativas às receitas efetivas. O motor declara não aplicável quando a base é insuficiente.
- A auditoria de ignoradas filtra `disposition=excluded`. Supressões por conciliação permanecem nos fatos e no diagnóstico. Registros pendentes elegíveis permanecem nos grupos próprios, com valores e contagem. Condições de qualidade e vínculos em revisão aparecem no resumo e levam ao diagnóstico. Valores desconhecidos ficam indisponíveis. A cobertura observada continua explícita.

### Contratos aditivos e rastreabilidade

A consulta padrão preservou `FINANCE-ADJUSTED/1`. `view=cards` acrescenta o resumo por direção e moeda, razões decimais, denominadores e filtros canônicos nos nós da hierarquia. A página de fatos é carregada sob demanda. `view=facts` entrega total assinado por moeda para o recorte inteiro e a página solicitada, incluindo identidades, origens, apropriação, vencimento e informações de classificação quando há registro importado editável. O cliente envia o token `snapshot` da tela. Um token diferente retorna `PROJECTION_STALE` e requer atualização. Uma referência primária de um fato conciliado pode habilitar edição por origem. Fontes adicionais ficam em evidências e o montante do fato aparece uma vez.

O relatório diagnóstico continua usando `FINANCE-ADJUSTED-DIAGNOSTICS/1`. Residuais, supressões, estornos, pagamentos incertos e conciliações vêm da mesma avaliação da Fase 3.1. A expansão de grupo e categoria só abre os dados já recebidos. A solicitação de fatos ainda captura e avalia a projeção inteira para preservar dependências cruzadas, e omite a reconstrução dos indicadores, da hierarquia e do gráfico. O histórico necessário continua disponível ao motor, com o orçamento de 10 s vigente.

## Central de Classificação

As ações rápidas aparecem no detalhe dos cards e na Central de Movimentações. A seleção permite categorizar, trocar subcategoria, ignorar, voltar à política padrão e incluir explicitamente. Na volta à política padrão, a política canônica pode continuar excluindo o movimento. A origem, a condição de regra, a categoria, o motivo e o vínculo ficam visíveis nos detalhes. O editor avançado mantém natureza, categoria, subcategoria, ticker, produto de investimento, provento, participação e justificativa. Cada gravação conserva a proteção do snapshot manual completo.

A seleção aceita até 100 identidades únicas com seus eventos. A prévia compara o efeito direto com o efeito ajustado. O digest da seleção valida composição e revisão. O digest financeiro valida o snapshot e o recorte antes da escrita. O backend mantém atomicidade, idempotência, auditoria e reversão pelo contrato existente. O fluxo também cobre a substituição integral pelo editor avançado. Foi corrigida uma falha no lote sobre uma movimentação já classificada, preservando a decisão JSON anterior no diário. O teste na interface exercita a falha de revisão, a nova simulação e a aplicação.

A criação de regra a partir do detalhe usa descrição, direção, conta e conexão. A evidência verificada do conector é usada quando disponível. Natureza, categoria, participação e subcategoria são editáveis. O ticker da transação não é copiado para a regra. Operações prospectivas e retroativas seguem a modelagem de regras existente, com prévia, precedência manual, tratamento de conflitos, desativação e auditoria.

### Consistência e tempo de resposta na jornada

| Jornada | Leituras de projeção | Avaliações canônicas de fatos | Indicadores reconstruídos |
| --- | --- | --- | --- |
| Abrir painel ajustado | 1 `cards`, além de uma leitura de catálogos | 1 | 1 |
| Expandir grupo ou categoria | 0 | 0 | 0 |
| Abrir um recorte ou trocar a página | 1 `facts` | 1 | 0 |
| Simular uma seleção | 1 POST de prévia | 2 avaliações sobre uma captura | Antes e depois da simulação |
| Confirmar seleção com detalhe aberto | 1 POST e 2 GETs, `cards` e `facts` | 2 avaliações para atualizar a tela. A confirmação verifica o token na transação de gravação | 1 |
| Abrir diagnóstico | 1 leitura com diagnóstico | 1 | 1 |

Após mutação da Central, a tela refaz a projeção uma vez e atualiza o detalhe aberto com o novo token, mantendo recorte e hierarquia. A página do detalhe volta à primeira posição para refletir o conjunto resultante. Um resultado obsoleto é descartado. Seleção, campos e proposta permanecem disponíveis durante timeout de prévia, com nova tentativa explícita. A consulta principal informa timeout, sugere um período menor e rotula claramente os últimos indicadores como referência. A UI não trata uma falha como saldo zero. Reutilização é confinada à resposta da tela e ao cache por requisição da Fase 3.1.

A jornada no navegador usou a aplicação WSGI e dados sintéticos. A falha de prazo e os conflitos foram injetados em requisições específicas para verificar a interface. A revisão de snapshot também foi testada com duas escritas reais em SQLite sintético. Na amostra integrada, a abertura demorou 330 ms. As duas expansões locais somaram 100 ms. O drill-down levou 94 ms, a alternância de card 96 ms e a confirmação seguida de atualização levou 161 ms. São observações isoladas do navegador local. [Evidência de requisições](open-finance/fase-3-2-evidencias/jornada-requisicoes.json).

## Evidências visuais

| Tela | Captura sintética |
| --- | --- |
| Painel e ambos os cards | [Painel](open-finance/fase-3-2-evidencias/01-dashboard.png) |
| De onde veio expandido | [Entradas](open-finance/fase-3-2-evidencias/02-de-onde-veio.png) |
| Para onde foi expandido | [Saídas](open-finance/fase-3-2-evidencias/03-para-onde-foi.png) |
| Categoria | [Categoria](open-finance/fase-3-2-evidencias/04-categoria.png) |
| Subcategoria | [Subcategoria](open-finance/fase-3-2-evidencias/05-subcategoria.png) |
| Pendências elegíveis | [Pendências](open-finance/fase-3-2-evidencias/06-pendentes.png) |
| Excluídas | [Ignoradas](open-finance/fase-3-2-evidencias/07-ignoradas.png) |
| Ações rápidas | [Ações](open-finance/fase-3-2-evidencias/08-acoes-rapidas.png) |
| Editor avançado | [Editor](open-finance/fase-3-2-evidencias/09-editor-avancado.png) |
| Seleção em lote | [Lote](open-finance/fase-3-2-evidencias/10-lote.png) |
| Comparação financeira | [Prévia](open-finance/fase-3-2-evidencias/11-previa-financeira.png) |
| Regra iniciada nas origens | [Nova regra](open-finance/fase-3-2-evidencias/12-criacao-regra.png) |
| Diagnóstico de faturas | [Cobertura](open-finance/fase-3-2-evidencias/13-cobertura.png) |
| Referência e nova tentativa | [Timeout](open-finance/fase-3-2-evidencias/14-timeout.png) |
| Largura móvel de 390 px | [Móvel](open-finance/fase-3-2-evidencias/15-mobile.png) |

## Equivalência, regressão e schema

| Verificação | Resultado |
| --- | --- |
| A — Mensal | R$ 111.000 e R$ 107.000 brutos. R$ 85.000 excluídos de cada direção. R$ 6.000 de pagamento suprimido e R$ 6.000 de compras de cartão apropriadas. Receita e entradas ajustadas de R$ 26.000, consumo R$ 14.000, aportes R$ 8.000, saídas ajustadas R$ 22.000, resultado R$ 4.000 e poupança R$ 12.000. Aporte 30,77%, consumo 53,85% e poupança 46,15% da receita efetiva |
| B — Anual | R$ 1.860.000 e R$ 1.800.000 brutos. Exclusões R$ 1.620.000 em cada direção, com assimetria mensal preservada. Receitas R$ 240.000, consumo R$ 180.000 e resultado R$ 60.000 |
| C — Fatura | Total elegível R$ 5.000. Residuais R$ 5.000, R$ 1.500, R$ 500 e zero conforme o detalhamento. Evidência e tratamento de divergências preservados |
| D — Conciliação | R$ 4.000 antes, R$ 2.000 conciliados uma vez e R$ 4.000 após reversão. Fontes mantidas. Casos de alocação parcial, concorrência, previsão e reversão aprovados |
| Comparação canônica | 61 respostas completas, cinco planos de classificação, três prévias e dois caminhos exclusivos de digest contra a Fase 3.1 |
| Windows e navegador | 414 aprovados de 418 descobertos, com quatro casos de keyring POSIX omitidos. Oito scripts existentes e jornadas WSGI/Playwright aprovados |
| Linux ARM64 emulado | 46/46 na imagem candidata, incluindo keyring. Pacote de benchmark testado em ARM64 emulado com 34/34 funcionais e marcador de conclusão |
| MCP e C6R | Seis verificações MCP e 100/100 iterações C6R |
| Schema | 18. Hashes e arquivos de migrations iguais aos da Fase 3.1. Testes de migração, integridade e restauração sintética aprovados |

A regressão acrescentou quatro testes de backend e uma jornada integrada de interface. `finance_get_summary`, OAuth, escopos, autenticação e respostas MCP mantêm sua semântica. A identificação de versão corresponde ao manifesto do add-on.

## Regressão de desempenho

As comparações usam o mesmo host Windows x64, Python 3.10 e a mesma fixture descartável por recorte. A matriz contempla 250 e 1.000 registros por mês, com dois consolidados por mês, nos recortes 1, 3, 12 e 36. O harness mede p50, p95, p99, taxas de conclusão, CPU, RSS e comandos SQLite. Os percentis por posição em amostras pequenas descrevem o lote e podem coincidir. Fria significa uma nova conexão SQLite. Quente reutiliza a conexão e uma consulta de aquecimento. A suíte de modos também inclui a serialização JSON. A medição da UI inclui DOM e transporte WSGI local. O teste emulado da imagem e os dados nativos informados pelo proprietário têm seções próprias.

| Registros por mês | Meses | Diagnóstico base p50/p95 (s) | Diagnóstico candidata p50/p95 (s) | Prévia base → candidata p50 (s) |
| ---: | ---: | --- | --- | --- |
| 250 | 1 | 0,0194 / 0,0227 | 0,0190 / 0,0229 | 0,0234 → 0,0224 |
| 250 | 3 | 0,0515 / 0,0539 | 0,0525 / 0,0549 | 0,0630 → 0,0633 |
| 250 | 12 | 0,2097 / 0,2136 | 0,2111 / 0,2229 | 0,2605 → 0,2597 |
| 250 | 36 | 0,6666 / 0,7046 | 0,6931 / 0,9072 | 0,8234 → 0,8349 |
| 1.000 | 1 | 0,0698 / 0,0793 | 0,0690 / 0,0765 | 0,0834 → 0,0847 |
| 1.000 | 3 | 0,2077 / 0,2141 | 0,2099 / 0,2114 | 0,2572 → 0,2561 |
| 1.000 | 12 | 0,8900 / 0,8978 | 0,9069 / 1,1194 | 1,1066 → 1,1189 |
| 1.000 | 36 | 2,8609 / 2,8821 | 2,8071 / 2,8333 | 3,6243 → 3,5978 |

As células usaram sete amostras por versão e modo, todas concluídas. Na densidade 250, o modo `cards` teve p50 de 0,0176 / 0,0489 / 0,2014 / 0,6326 s, e `facts` de 0,0180 / 0,0474 / 0,1935 / 0,6083 s nas quatro janelas. As leituras normais dos dois modos executaram 18 comandos SQLite. A prévia completa executou 30.

### Investigação das diferenças superiores a 10%

A primeira matriz mostrou cauda maior no p95 do diagnóstico em 12.024 e 9.072 registros. A repetição alternada executou 20 consultas isoladas por versão na mesma base e comparou a resposta financeira antes de medir. As conclusões foram 20/20 nos dois recortes. O aumento de cauda isolada não se repetiu.

| Recorte | Base p50 / p95 / p99 (s) | Candidata p50 / p95 / p99 (s) |
| --- | --- | --- |
| 12 meses, 1.000/mês | 0,8884 / 0,9053 / 0,9066 | 0,8875 / 0,9058 / 0,9100 |
| 36 meses, 250/mês | 0,6809 / 0,7056 / 0,7360 | 0,6778 / 0,7031 / 0,7100 |

A investigação concorrente alternou seis pares por versão nos mesmos recortes. As consultas completaram 12/12 em cada versão. No anual denso, o p50 por consulta foi de 1,3020 para 1,5564 s e o p95 de 1,9694 para 2,0070 s. Em 36 meses com 250/mês, o p50 passou de 0,8764 para 1,1790 s e o p95 de 1,4649 para 1,4827 s. O CPU p50 por thread foi de 1,0469 s em ambas as versões no anual e mudou de 0,7656 para 0,7812 s em 36 meses. A dispersão da latência concorrente no Windows e os aumentos de mediana ficam registrados como resultado parcial. A variação de CPU foi menor do que a diferença de tempo de parede. A causa precisa segue sem confirmação.

Na matriz fria/quente/concorrente, cada combinação concluiu 5/5 frias, 5/5 quentes e 2/2 concorrentes nas duas versões. Em 36.072 registros, as medianas fria e quente passaram de 3,4126 e 4,1298 s para 2,9705 e 2,9384 s. O p95 concorrente passou de 7,1124 para 6,1327 s. O pico RSS do lote mudou de 228,6 para 234,6 MiB. As amostras Windows concluídas nessa janela não homologam o volume equivalente no Raspberry Pi. Na imagem candidata ARM64 emulada, o pacote isolado também concluiu o teste de um mês e 252 registros para `cards` e `facts` em 0,3009 e 0,2862 s respectivamente, uma amostra por modo.

Os scripts e registros estão na branch candidata. Use `PYTHONPATH` com `finance-v17/src` e `tests`. Ao testar a base com o harness novo, aponte esse `PYTHONPATH` para o worktree 3.1 e selecione os modos equivalentes `diagnostics preview`.

```text
python tests/benchmark_open_finance_stage31.py --months 1 3 12 36 --per-month 250 --samples 7 --modes diagnostics preview
python tests/benchmark_open_finance_stage31.py --months 1 3 12 36 --per-month 1000 --samples 7 --modes diagnostics preview
python tests/benchmark_open_finance_stage31.py --months 1 3 12 36 --per-month 250 --samples 7 --modes cards facts
python tests/benchmark_open_finance_stage3.py --months 1 3 12 36 --per-month 250 --iterations 5
python tests/benchmark_open_finance_stage3.py --months 1 3 12 36 --per-month 1000 --iterations 5
python tests/verify_open_finance_stage31_equivalence.py <worktree-da-fase-3-1>
python tests/benchmark_open_finance_stage32_interleaved.py <worktree-da-fase-3-1> --samples 20
python tests/benchmark_open_finance_stage32_interleaved.py <worktree-da-fase-3-1> --samples 0 --pairs 6
```

[Registros de desempenho e regressão](open-finance/fase-3-2-evidencias/).

## Instalação isolada, homologação e rollback

1. Confira a tag, o commit, o schema e os hashes em `RELEASE_MANIFEST.json` e `SHA256SUMS`. Faça backup pelo Supervisor antes de qualquer manuseio da instalação principal. Preserve o artefato e o backup correspondentes.
2. Para a homologação física sintética, extraia `finance-v17-0.1.45-benchmark-home-assistant.zip` para o catálogo local do Home Assistant OS, usando o compartilhamento local do proprietário. Instale **Finance V17 — benchmark sintético 3.2** como app local. O slug isolado é `local_finance_v17_benchmark_32`. A execução é manual e usa SQLite temporário em `/tmp`, sem portas publicadas e sem montar diretórios de produção. O runner conserva o orçamento da API, até dois workers, limite de 768 MiB de espaço virtual e 900 s de CPU por processo. Reserve espaço para o build, a imagem e as fixtures. [Guia de teste em dispositivo real do Home Assistant](https://contributors.home-assistant.io/apps/guides/testing/).
3. Salve os logs até `FINANCE_V17_BENCHMARK_DONE` e registre arquitetura, versão, schema, HAOS, RAM, armazenamento, carga de fundo, latências, conclusões e erros. Compare a matriz fria, quente e concorrente com o ensaio 3.1. O runner adiciona os modos `cards` e `facts` e conserva os ensaios de referência. Interrompa apenas o benchmark se houver pressão de recursos.
4. Para conferir a navegação, copie a pasta `finance-v17` do arquivo fonte para um catálogo local separado, com nome distinguível, slug `finance_v17_candidate_32`, início manual e uma porta externa livre, como `18766` para a porta interna 8766. Configure token separado e mantenha as integrações desabilitadas no teste sintético. A página do painel permite abrir os cards e o diagnóstico. Valide mês, ano, hierarquia, exclusões, pendências, lote, regra e tratamento de timeout. Use a aba Rede para conferir requisições e o diagnóstico para verificar a cobertura.
5. Validação com histórico real é uma operação posterior do proprietário, numa cópia isolada com o backup consistente da versão correspondente. Compare extrato, saldos, exclusões, receitas, consumo, aportes, faturas e conciliações. Verifique a integridade e divulgue apenas resultados ou códigos sanitizados.
6. Para rollback, pare e remova somente o app local de teste. Uma cópia com histórico deve restaurar o par de fonte e backup anteriores. A Fase 3.1 usa schema 18 e a referência estável 0.1.43 espera schema 16. Valide o schema e a integridade antes de abrir a cópia restaurada.

## Backlog

A Fase 4 recebe hierarquias, identidades, denominadores, rastreabilidade e drill-down dos cards para reuso. O Sankey continua reservado à autorização seguinte. Permanecem em avaliação o volume real acumulado, a interrupção cooperativa pelo orçamento, a proteção manual por atributo e eventual otimização estrutural. A alteração da visão padrão depende de homologação financeira e operacional e autorização posterior.

## Estado final

```text
FASE_3_2_STATUS=PARTIAL
ENGINEERING_VALIDATION_STATUS=PASS
PREVIOUS_NATIVE_BENCHMARK_DOCUMENTATION_STATUS=PASS
ENTRY_CARD_STATUS=PASS
EXIT_CARD_STATUS=PASS
HIERARCHY_DRILLDOWN_STATUS=PASS
QUICK_ACTIONS_STATUS=PASS
ADVANCED_EDITOR_STATUS=PASS
BATCH_CLASSIFICATION_STATUS=PASS
RULE_CREATION_STATUS=PASS
FINANCIAL_PREVIEW_STATUS=PASS
GLOBAL_EXCLUSION_STATUS=PASS
PENDING_CLASSIFICATION_STATUS=PASS
SHARED_PROJECTION_STATUS=PASS
SNAPSHOT_CONSISTENCY_STATUS=PASS
TIMEOUT_HANDLING_STATUS=PASS
FINANCIAL_EQUIVALENCE_STATUS=PASS
PERFORMANCE_REGRESSION_STATUS=PARTIAL
HIGH_VOLUME_LIMITATION_STATUS=PARTIAL
REGRESSION_TEST_STATUS=PASS
MCP_REGRESSION_STATUS=PASS
ARM64_EMULATED_STATUS=PASS
SCHEMA_VERIFICATION_STATUS=PASS
VISUAL_EVIDENCE_STATUS=PASS
VERSIONING_STATUS=PASS
GITHUB_PUBLICATION_STATUS=PASS
OWNER_VALIDATION_PROCEDURE_STATUS=PASS
RASPBERRY_PI_4_NATIVE_STATUS=PENDING_OWNER_VALIDATION
REAL_DATA_VALIDATION_STATUS=PENDING_OWNER_VALIDATION
SANKEY_BACKLOG_PRESERVED=PASS
ORIGINAL_CHECKOUT_PRESERVED=True
PRODUCTION_MODIFIED=False
DEFAULT_VIEW_CHANGED_IN_PRODUCTION=False
PUSH_EXECUTED=True
DEPLOYMENT_EXECUTED=False
CANDIDATE_VERSION=0.1.45-open-finance.1
CANDIDATE_COMMIT=SHA completo no RELEASE_MANIFEST.json
CANDIDATE_TAG=v0.1.45-open-finance.1
CANDIDATE_URL=https://github.com/ildegardes/finance-v2-ha/releases/tag/v0.1.45-open-finance.1
NEXT_PHASE_RECOMMENDATION=NO_GO_ATE_REVISAO_HOMOLOGACAO_E_AUTORIZACAO
```
