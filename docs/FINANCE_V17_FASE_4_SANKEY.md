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

## Contrato e operação

REST `GET /api/v2/open-finance/sankey` usa a sessão do titular. MCP `finance_get_financial_sankey` usa o escopo `finance:openfinance:read`. A ferramenta acrescenta uma definição ao catálogo. As 103 anteriores preservam o hash do baseline.

- Informe `start`, `end` e `currency`. Os dias são inclusivos e seguem competência canônica. A API exige uma moeda original por consulta.
- `mode` aceita `economic`, `cash`, `categories`, `details`, `comparison` e `quality`. Comparação usa `a_start` e `a_end` para A e `start` e `end` para B. A magnitude do período A é o denominador da variação relativa. Taxas variam em pontos percentuais.
- Use filtros canônicos de conexão, instituição, conta, cartão, categoria, subcategoria, natureza, grupo, direção e histórico. `selection` e `child` são identidades retornadas pelo grafo. Em detalhes, use `page`, `page_size`, `order`, `search`, `classification`, `reconciliation` e `disposition`. O filtro `reason` consulta ocorrências de diagnóstico, que podem existir sem fato monetário.
- Fixe `expected_snapshot` para paginar uma seleção. Um HTTP 409 invalida o conjunto. A exportação percorre a seleção com snapshot fixado, neutraliza células que possam virar fórmulas e respeita a privacidade. O modo mascarado oculta valores. A privacidade total também oculta o gráfico proporcional.
- Nó informa identidade, moeda, valor decimal assinado, denominador, valor da base, razão, contagem quando disponível, cobertura e parâmetros de seleção. Aresta informa magnitude de layout, valor assinado e semântica. Nós intermediários conservam magnitudes. A tabela preserva composições que exigem valores assinados ou hierarquias extensas.

## Matriz de verificação

| Requisito | Verificação e evidência |
| --- | --- |
| Schema 22 e catálogo anterior | Inventário SQLite sintético, OpenAPI e hash das 103 definições via `test_finance_sankey.py`. |
| Conservação e competência | Déficit, crédito líquido, hierarquia, moeda, cobertura e regressão do motor em `test_finance_sankey.py`, `test_open_finance_adjusted.py` e `test_finance_phase36_integrity.py`. |
| Paridade REST/MCP | Seis modos com escopo de leitura. Auditor oficial paginado em recortes sintéticos mensal, anual e personalizado em `test_finance_sankey.py`. |
| Navegação, responsividade e exportações | WSGI e SQLite sintéticos com teclado, volta, refresh, CSV, SVG, PNG, privacidade e rolagem local em `test_finance_sankey_ui.py`. |
| Desempenho e rollback | `benchmark_finance_sankey.py` e logs locais de 1, 12 e 36 meses, 100 leituras concorrentes e ida e volta da imagem-base. |
| Publicação | Aferição física, regressão operacional, aceite visual e autorização final ainda exigem evidências. |

## Comparação visual

Foram geradas capturas de viewport em 1440×900, 1920×1080, 768×1024 e 390×844, além das páginas completas. Os pares lado a lado estão no diretório privado de evidências. As referências usam WebP com extensão `.png`. Seus arquivos e hashes foram preservados.

| Vista | Desvio e motivo |
| --- | --- |
| Fluxo econômico | A poupança termina nessa perspectiva. O ramo de consumo usa categorias da fixture e agrega as demais. |
| Fluxo de caixa | A razão de saídas usa seu denominador no rótulo. Ajustes e pendências aparecem em ramos próprios. |
| Categorias | O ramo ativo é âmbar. A ausência de subcategoria é explícita. Créditos sem geometria conservada ficam na tabela assinada. |
| Lançamentos | A hierarquia aparece no contexto superior. A tabela distingue data original, competência, vencimento e revisão. |
| Comparação | Recortes de fixture independentes usam uma só moeda e escala comum. |
| Qualidade | Ocorrências, fatos, classificação e conciliação têm contagens identificadas. A ponte e as supressões ficam no diagnóstico. |

## Gates residuais

Em sessão administrativa autorizada do host HAOS, execute o diagnóstico somente leitura no contêiner regular:

```sh
sh tools/finance_v17_diagnostico_regular.sh addon_8327184f_finance_v17 20
```

Repita as leituras em janela de sincronização já autorizada. Registre integridade SQLite, FKs, journal, processos, leases, scheduler, p50, p95, máximo, RAM, CPU e erros. Nenhum diagnóstico dispara coleta.

Em uma estação autorizada, configure `FINANCE_AUDIT_REST_TOKEN` e `FINANCE_AUDIT_MCP_TOKEN` no ambiente local. Execute o auditor em cada período mensal, anual ou personalizado:

```sh
python tools/finance_v17_projection_audit.py --rest-base "$FINANCE_URL" --mcp-base "$MCP_URL" \
  --start "$INICIO" --end "$FIM" --page-size 50
```

Compare a projeção auditada ao Sankey no mesmo snapshot e preserve o resultado em privado. Complete a homologação operacional da Fase 3.6, inclusive estornos, cartões externos, classificação, conciliação, recorrência, aliases e preservação do histórico. A qualificação em hardware ARM64 e em telefone físico permanece pendente. O aceite visual humano e o GO explícito do titular precedem a atualização de GitHub, GHCR e do canal regular do Supervisor. A instalação continua manual.

## Resultados locais

| Ambiente | Resultado |
| --- | --- |
| Windows | A bateria recolheu 512 testes. Quatro casos de keyring foram pulados por dependerem de Linux. Um teste UI legado de SnapTrade excedeu o tempo de espera na bateria e passou em reteste isolado na base e na candidata. A qualificação focal do Sankey inclui oito testes do contrato e uma execução em navegador. |
| Linux AMD64 no Docker Desktop | A bateria Python executou 497 testes. Os navegadores rodam em bateria separada. A revalidação focal posterior de 44 casos cobriu Sankey, integridade e rotas operacionais. |
| ARM64 emulado | Nove casos focais passaram, incluindo a repetição do caso do auditor que inicialmente falhou por falta do diretório de scripts no contêiner. O gate em hardware nativo permanece pendente. |
| Rollback sintético | A mesma fixture foi aberta pela imagem-base, pela candidata local e novamente pela imagem-base. As 84 tabelas, o hash do conteúdo lógico, o hash da projeção, a integridade SQLite e as FKs coincidiram. Nenhuma migração foi aplicada na candidata. |

Na rodada de 20 amostras quentes em Linux AMD64, a projeção econômica teve p95 de 20,77 ms para 1 mês, 85,53 ms para 12 meses e 222,25 ms para 36 meses. O recorte mensal ficou 69% acima da leitura canônica de cards nessa rodada. Os outros recortes ficaram abaixo da respectiva referência. Os resultados variaram entre rodadas, e o limite relativo de 20% para o recorte mensal ainda precisa ser qualificado. A rodada separada com 100 leituras concorrentes em 12 meses teve p50 de 1.411,68 ms, p95 de 1.524,20 ms e máximo de 1.571,85 ms, sem erros. O pico de RSS nessa rodada foi 63,0 MiB. Os logs incluem amostras frias, CPU, drill-down e comparação. O teste de carga não incluiu o scheduler ou provedor em produção.

O Git exigiu uma exceção `safe.directory` restrita ao novo worktree porque o volume dos metadados Git não informa propriedade. Nenhum manifesto regular, slug, opção, porta ou configuração de produção foi alterado. As imagens de teste foram criadas apenas no Docker Desktop local.
