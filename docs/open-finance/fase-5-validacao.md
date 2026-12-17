# Fase 5 · Evidência de desenvolvimento

Base oficial v0.1.56-open-finance.1. Desenvolvimento local em branch isolada. A decisão técnica para 0.1.57-open-finance.1 consta abaixo. O inventário do catálogo está em fase-5-catalogo.json e o contrato em fase-5.md.

## Verificações

| Item | Ensaio e evidência | Resultado |
| --- | --- | --- |
| FIN-05.01 e 02 | test_phase5_ui.py e finance_sankey_ui.cjs. Duas telas em 375, 390, 768, 1024, 1280 e 1440 px, persistência de tema, ocultação de valores e estado ativo de Fluxos | PASS para o recorte automatizado. Revisão em navegador realizada. Avaliação no HAOS após instalação |
| FIN-05.03 | test_phase5.OverviewTests.test_parity compara receita, consumo, hierarquia e snapshot no WSGI e no MCP | PASS |
| FIN-05.04 | test_invoices_not_truncated cria seis faturas com seis compras. A consulta antiga limitava quatro linhas | PASS sintético. Divergência histórica real não conferida |
| FIN-05.05 | test_open_finance_038, 039 e 038_ui. Subtotais, carteira, moedas e proventos. O contrato anterior mantém composition e a nova leitura expõe effective_composition | PASS nos casos testados |
| FIN-05.06 | test_phase5.ClassTests. 43 posições, diversificação, ADR, mercado, posição zerada, FII, paginação, conflito, digest, token vencido, escopo, repetição e reversão | PASS para a mesma identidade. Mudança de identificador não herda a decisão |
| FIN-05.07 | Catálogo com cinco adições. A suíte de Sankey recalcula o hash das 113 definições anteriores | PASS local |
| FIN-05.08 | Regressões do modelo ajustado, conciliação, Sankey, preservação de vínculos e migração do banco sintético | PASS técnico. Pendências privadas reservadas à conferência posterior |
| FIN-05.09 | Campanha C6R de quatro conexões, 100 iterações sintéticas | 100 aprovadas |

A descoberta conjunta de testes carrega restrições globais de SQLite do pacote auto_sync. Por isso os módulos de gate, instrumentação, D08 e recuperação Santander precisam de processos próprios. O teste do gate B usou o runtime local da versão 0.1.26 com esquema 10 para restaurar a cópia sintética.

No Linux AMD64 a seleção inicial de 76 testes passou. Sob emulação ARM64 o teste de 12 mil atividades e 5.001 posições excedeu o orçamento de uma consulta no código original e no primeiro candidato. O ajuste seleciona os instrumentos referenciados e evita construir registros completos fora da página. Sem alterar o prazo da consulta, a seleção posterior de 34 testes passou nas duas arquiteturas com OF_TEST_NO_MEMORY_TRACE=1. O rastreamento de alocações permanece no Windows. Os contêineres rodaram sem rede, com raiz somente leitura e código candidato montado. São ensaios de código usando imagens locais de qualificação, sem build de imagem de release. ARM64 emulado não caracteriza o Raspberry Pi.

## Tempo do servidor

O ensaio tests/benchmark_phase5.py compara duas leituras da projeção canônica com uma leitura de visão geral, em milissegundos. Cada janela é a profundidade da base sintética, com recorte final de um mês e série de seis. Houve 20 amostras por método e janela. O p99 corresponde ao máximo observado. Os tempos não incluem navegador.

| Meses na base | Registros | Duas leituras p50 / p95 / p99 | Visão geral p50 / p95 / p99 |
| --- | ---: | --- | --- |
| 1 | 2.002 | 336,3 / 347,5 / 347,5 | 217,1 / 228,6 / 228,9 |
| 12 | 2.028 | 326,8 / 337,8 / 399,6 | 207,1 / 223,1 / 228,2 |
| 36 | 2.088 | 330,0 / 349,0 / 349,9 | 204,0 / 212,7 / 221,5 |

A contagem de comandos SQLite passou de 44 para 22. O pico acumulado do processo ficou entre 47,1 e 48,2 MiB. Esta comparação mede a consolidação das consultas e não mede o aplicativo anterior inteiro.

## Resultado no Windows

A última execução do conjunto principal registrou 378 casos, 374 aprovados e quatro testes POSIX pulados. Os módulos executados separadamente passaram com 1 teste de instrumentação, 8 D08, 18 gate B, 14 gate C1, 8 gate C6R e 38 de recuperação. Os totais não são deduplicados entre suítes. Uma rodada anterior detectou perda do agrupamento bruto em analytics. A implementação foi corrigida para devolver os dois agrupamentos. O ensaio de paridade anterior foi mantido.

## Decisão

G1 a G4 aprovados para publicação técnica. G5 tem GO para a versão regular, condicionado à verificação das imagens e do manifesto antes de atualizar o canal do Supervisor. Os digests e o resultado de publicação ficam nas [notas da versão](https://github.com/ildegardes/finance-v2-ha/releases/tag/v0.1.57-open-finance.1).

A [qualificação nativa](https://github.com/ildegardes/finance-v2-ha/actions/runs/50111201320) do código c4aec25 passou nos três trabalhos. Foram 527 testes em 48 módulos por arquitetura, além da suíte de navegador e de 100/100 iterações C6R em cada arquitetura. A comparação nativa de consultas com carga idêntica passou nos limites da [matriz FIN-04.01 a FIN-04.39](../FINANCE_V17_FASE_4_10_MATRIZ.md). Houve aumentos de latência dentro do orçamento. O maior p95 observado em 36 meses passou de 969,57 para 1.143,92 ms em AMD64 e de 1.708,17 para 1.741,66 ms em ARM64. Os artefatos qualification contêm as séries por consulta.

O conjunto FIN-04 mantém as verificações operacionais individuais da matriz vinculada. Para FIN-04.39 a migração atual é de 23 para 24. A execução cobre regressão sintética e não atesta resultados na carteira instalada. Após a qualificação do aplicativo foram incluídos apenas documentação e um teste adicional de reimportação, executado no Windows e em contêineres Linux AMD64 e ARM64 localmente. Duas posições da mesma identidade retêm a decisão. Mudar ticker, ISIN, identificador ou bolsa requer nova revisão. Uma reversão com identidade ausente é recusada. Não há associação automática por semelhança.

## Revisão visual e interação

| Método | Verificação |
| --- | --- |
| emil-design-eng, apple-design | Hierarquia, contraste e geometria das duas telas em seis larguras e dois temas. O estado sem cobertura ocupa espaço próprio para impedir leitura como saldo zero. |
| mobile-native, prototype | Navegação inferior, preferência de tema, período, filtros recolhíveis e privacidade em navegador. Protótipo funcional limitado às duas propostas aprovadas. |
| break-ui | 16 combinações extras em 320, 375, 720 e 1440 px. Valores sintéticos de doze dígitos inteiros nos indicadores, sem recorte medido ou rolagem horizontal. Foco visível com Tab. |
| find-animation-opportunities, review-animations | Período e indicadores com resposta direta. Sem contagem animada de saldos. Nenhuma animação ativa nas medições com movimento reduzido. |
| animation-performance | Alterar textos e consultar a geometria dos indicadores levou de 1,3 a 3,9 ms em amostras locais. A medição exclui pintura e não representa FPS em aparelho físico. |
| fix-layout-shift | Matriz de CLS abaixo. |

## Estabilidade visual

Edge local, dados sintéticos, cache desligado, Slow 4G e CPU móvel limitada em 4×. Carga, período, tema e moeda quando aplicável. As medidas anteriores são da primeira implementação dos pilotos.

| Tela | Tema inicial | Largura em px | CLS antes | CLS depois |
| --- | --- | ---: | ---: | ---: |
| Visão geral | Analítica | 1440 | 0.00003715 | 0.00000000 |
| Visão geral | Analítica | 390 | 0.00071563 | 0.00000000 |
| Visão geral | Editorial | 1440 | 0.00004298 | 0.00000000 |
| Visão geral | Editorial | 390 | 0.00071563 | 0.00000000 |
| Open Finance | Analítica | 1440 | 0.00003534 | 0.00000000 |
| Open Finance | Analítica | 390 | 0.00071563 | 0.00000000 |
| Open Finance | Editorial | 1440 | 0.00004049 | 0.00000000 |
| Open Finance | Editorial | 390 | 0.01853846 | 0.00000000 |

O botão Filtros ficou estável. A expansão voluntária desloca o conteúdo abaixo 391,69 px no celular. Esse movimento imediato tem hadRecentInput verdadeiro. Nenhum outro deslocamento foi registrado na rodada final. A adaptação restrita usou capturas, sem vídeo. Um timeout intermediário foi registrado e a matriz foi repetida integralmente.

A execução adicional de 19 testes no Linux AMD64 e ARM64 passou nas duas arquiteturas, incluindo os quatro testes de permissões POSIX que não rodam no Windows. A suíte específica de navegador dos pilotos foi repetida após o último ajuste de contraste.
