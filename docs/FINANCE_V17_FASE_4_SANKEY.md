# Finance V17 Fase 4 · Baseline e decisão de arquitetura

## Baseline de desenvolvimento

Em 6 de dezembro de 2026, a tag anotada `v0.1.52-open-finance.1` e o `master` oficial resolviam para `6d09cde75856bff68cb24dff98b4fa36e421349a`. O desenvolvimento começa na branch isolada `codex/finance-v17-fase-4`.

O checkout inicial apontava para outro repositório, `ildegardes/finance-v2`, e registrava 38 modificações e 756 entradas não rastreadas. Seu `master` local estava em `5fd73ea`, sem commits à frente de seu próprio `origin/master`. O estado do checkout foi preservado durante o fetch e a criação do worktree.

No Windows, Python 3.10, passaram 94 testes de integridade, projeção ajustada, classificação, conciliação e MCP, além de 6 testes de metadados MCP. Uma base SQLite sintética chegou ao schema 22, com 84 tabelas de aplicação incluindo o histórico de migrações, `integrity_check=ok` e nenhuma violação de FK. O catálogo completo oferece 103 nomes únicos. O SHA-256 de suas definições JSON serializadas com chaves ordenadas e ferramentas ordenadas por nome é `c44f2669dee20de0d71cb1ae71c32445686c11ac45ef84d8b07bc0ce3512c7e7`.

A prova de integridade acima se aplica à fixture local. A execução em ARM64 físico, a concorrência com sincronização autorizada, a paridade integral REST/MCP no contêiner regular e o aceite visual continuam como gates de publicação.

## ADR · Renderização SVG nativa

O produto usa módulos JavaScript locais e WSGI sem etapa de empacotamento frontend. Sankey entra na navegação de Open Finance e reaproveita a sessão, a infraestrutura de privacidade, os filtros e a projeção canônica. Os módulos de categoria, qualidade e detalhe leem a mesma base de fatos.

| Opção | Avaliação |
| --- | --- |
| SVG nativo | Controle de ordem e hierarquia por vista, markup acessível com alternativa HTML, exportação independente do DOM do app e zero novas dependências de runtime. O layout se limita a colunas fixas e passa uma vez pelos nós e arestas. |
| d3-sankey | BSD-3-Clause, ordenação configurável e layout de DAG reutilizável. Exigiria empacotar módulos e dependências e implementar o contrato acessível e de exportação em torno do layout. [Projeto oficial](https://github.com/d3/d3-sankey) |
| Apache ECharts | Apache-2.0, Sankey e renderizador SVG disponíveis. Exigiria empacotar runtime e módulos gráficos, integrar seu modelo de eventos e adaptar o controle de ordem, foco e apresentação. [Renderizadores](https://echarts.apache.org/handbook/en/best-practices/canvas-vs-svg/) |

Adotar SVG local para os diagramas com escala comum, dados monetários decimais calculados no servidor e alternativa em tabela. Medir o custo no ARM64 físico antes de homologar. A meta inicial de agregação é p95 de até 3 s e regressão de até 20% para recortes equivalentes. A qualificação exige amostras de frio e quente, percentis e observação de falhas de armazenamento.

## Contrato

`FINANCE-SANKEY/1` usa diretamente `FINANCE-ADJUSTED/1`. Um grafo inclui nós estáveis, valores decimais assinados, moeda, base e razão, e arestas de magnitude não negativa. Arestas preservam semântica e sinal econômico. Uma necessidade de financiamento fecha um déficit como fonte gráfica separada. Créditos líquidos de consumo podem aparecer como contrafluxo. Uma composição assinada que não fecha pelas regras canônicas disponibiliza a tabela com o motivo.

As orientações operacionais da Fase 3.6 continuam válidas. [Correções operacionais](FINANCE_V17_FASE_3_6_CORRECOES_OPERACIONAIS.md)
