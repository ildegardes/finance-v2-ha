## 0.1.59-open-finance.1 — Contribuição familiar

- Receitas classificadas na categoria Contribuição familiar, com ou sem identificação após o travessão, têm grupo próprio nos fluxos econômico e de caixa, na projeção ajustada e nos detalhes.
- A separação vale para o histórico e preserva os totais. Não há busca por nome no Pix nem alteração de lançamentos, regras ou esquema do banco.

## 0.1.58-open-finance.1 — Temas em todo o aplicativo

- Editorial, Analítica e Sistema agora acompanham a navegação, inclusive na entrada, cadastros, formulários e todas as abas do Open Finance.
- Tabelas, indicadores, avisos e ações usam a paleta compartilhada. Atalhos móveis disponíveis em todas as áreas autenticadas.
- Esquema 24 mantido. Sem mudanças nos cálculos financeiros.

## 0.1.57-open-finance.1 — Visões gerais e classes patrimoniais

- Temas Editorial e Analítica, opção de seguir o sistema e acesso direto a Análises de fluxo.
- Receita efetiva e consumo da projeção ajustada, histórico de seis meses e lista completa de faturas da competência.
- Open Finance com composição econômica, filtros móveis e proventos por classe atual.
- Cinco novas operações MCP, auditoria de classes e confirmação assinada de lotes reversíveis.
- Esquema 24. Faça backup completo antes de atualizar. Para voltar à versão anterior, restaure também o banco anterior. A atualização não importa propostas privadas nem confirma classificações.

## 0.1.56-open-finance.1 — Evidência comercial e qualificação da conciliação

- Regras prospectivas para homônimos comerciais, com precedência por evidência e preservação das decisões manuais.
- Auditoria paginada por competência e snapshot no REST e no MCP, com categoria original e decisão efetiva.
- Filtro de lançamentos manuais e importados na auditoria da central de conciliação.
- Componentes de lacunas de cobertura e diagnóstico de recomposição de faturas.
- Schema 23 preservado. A confirmação produtiva pelo conector permanece sujeita aos controles da plataforma.

[Contratos, procedimento de homologação e rollback](../docs/FINANCE_V17_FASE_4_10.md)

## 0.1.55-open-finance.1 — Homologação financeira e patrimonial

- Histórico de associações de contas e cartões com vigência, confirmação e revogação.
- Evidências de ciclos de cartão, pagamentos parciais, créditos e recomposição de fatura.
- Diagnósticos de remessas e posição patrimonial nas moedas originais.
- Auditoria com evidências de reimportação, fronteira de período e portabilidade salarial.
- Migração 23 aditiva e catálogo anterior preservado. Instalação manual no Supervisor.

[Validação operacional e rollback](../docs/FINANCE_V17_FASE_4_9.md)

## 0.1.54-open-finance.1 — Consistência financeira e conciliação

- Auditoria histórica e prospectiva com snapshot, paginação e evidências explicáveis no REST, MCP, na qualidade financeira e na central de conciliação.
- Prévia e confirmação explícita de eventos manuais e importados com divergência comprovada de conta ou valor. A reversão usa a trilha de vínculos existente.
- Hierarquia de receitas, memória de cálculo no Sankey e identificação do escopo dos indicadores locais.
- Schema 22 e 104 definições MCP da versão anterior preservados. A atualização pelo Supervisor exige confirmação manual.

[Auditoria, atualização e rollback](../docs/FINANCE_V17_FASE_4_8_CONCILIACAO.md)

## 0.1.53-open-finance.1 — Fluxos financeiros

- Seis vistas do Sankey para fluxo econômico, fluxo de caixa, categorias, lançamentos, comparação e qualidade financeira.
- Contrato somente leitura FINANCE-SANKEY/1, baseado na projeção FINANCE-ADJUSTED/1. Inclui gráficos conservados, alternativas tabulares, privacidade e exportações.
- Nova ferramenta MCP finance_get_financial_sankey. As 103 definições anteriores e o schema 22 são preservados.
- Atualização manual pelo canal regular do Supervisor. Consulte o procedimento de backup e rollback antes de atualizar.

O Supervisor exige confirmação manual para instalar esta versão. [Validação pós-atualização e rollback](../docs/FINANCE_V17_FASE_4_POS_ATUALIZACAO.md)

## 0.1.52-open-finance.1 — Correções da homologação da Fase 3.6

- O fallback de cartão externo informa o pré-requisito ausente na própria prévia e rejeita datas marcadas como estimadas.
- Regras com aliases informam requisitos de conta, produto, moeda, direção e correspondência exata.
- Auditoria independente dos fatos paginados REST/MCP e diagnóstico de leitura para o add-on regular.
- Schema 22, 103 ferramentas MCP e atualização manual no Supervisor.

## 0.1.51-open-finance.1 — estabilização operacional

- Prévia de estorno identifica pagamentos que voltariam às pendências e exige revisão da composição da fatura.
- Fallback explícito de consumo para pagamentos de cartão externo e substituição progressiva por detalhes vinculados.
- Revisão de estornos compostos e microcréditos, correções de ocorrência por data de compra e invariantes da projeção.
- Identidade utilizável de atividades SnapTrade e evidência de associação de retenções a dividendos.
- Cadastro em lote da taxonomia, correção somente de categorias, aliases com escopo e revisão de finalidades provisórias.

## 0.1.50-open-finance.1 — qualidade e conciliação financeira

- Conciliação em lote com prévia ajustada, seleção explícita, auditoria e reversão.
- Revisão de pagamentos interbancários de faturas, excedentes, portabilidade, estornos e remessas entre moedas.
- Cadastro prospectivo de regras em massa e sugestões apoiadas no histórico confirmado do estabelecimento.
- Gestão de categorias e subcategorias com prévia e preservação de IDs.
- Schema 22 com trilha das operações financeiras e migração das evidências de conciliação existentes.

## 0.1.49-open-finance.1 — classificação em massa e revisão operacional

- Central com grupos paginados, cobertura de regras, prévia multicategoria, efetivação atômica e reversão dos eventos elegíveis.
- Catálogo MCP e API com classificação em massa, sugestões de conciliação e correção do vencimento de uma ocorrência.
- Reconhecimento prospectivo de variações de fatura, liquidações B3 e estornos com evidência de instituição. Migração aditiva 021.
- Candidatos de transferências próprias com titularidade declarada, verificação mútua e proteção de salários. Pagamentos de fatura com crédito pendente ou sem cobertura detalhada continuam identificáveis.

## 0.1.48-open-finance.1 — prefixo literal de classificação

- Adiciona o modo opt-in `literal_prefix` ao domínio, REST, MCP e editor de regras.
- Mantém o prefixo por palavra e a aplicação explícita ao histórico. Schema 20.

## 0.1.47-open-finance.1 — correções da Fase 3.3

- Reconhecimento, validação e seleção explícita de tickers alfanuméricos como B3SA3. As mudanças de inferência passam a valer em novas importações.
- Auditoria de regras aplicadas na importação e pendência explícita quando a extração de ticker é inconclusiva. Preservação de decisões manuais e das regras existentes.
- Catálogo com aliases verificados da Pluggy para Itaú, reconhecimento de remuneração automática do Santander e erro HTTP estruturado quando a capacidade do servidor está ocupada.
- Migração aditiva 020 com fronteira de importação e auditoria prospectiva. A visão ajustada conserva o contrato FINANCE-ADJUSTED/1.

## 0.1.46-open-finance.1 — pré-release Fase 3.3

- Catálogo MCP Management com descoberta por escopo e preservação dos 17 contratos anteriores.
- Consultas manuais e Open Finance, mutações de classificação e conciliação, renomeação auditável de categoria e registro de pagamentos e recebimentos com prévia.
- Migração aditiva 19 para as novas permissões OAuth, com manutenção dos hashes e concessões anteriores.
- Escopo homologado e lacunas de cobertura no relatório da candidata.

## 0.1.45-open-finance.1 — candidata Fase 3.2

- Cards **De onde veio** e **Para onde foi** com uma única resposta financeira ajustada e detalhamento reconciliável.
- Ações rápidas e em lote, editor avançado e criação de regras com revisão e prévia financeira.
- Schema 18, com a visão ajustada disponível mediante seleção explícita.

## 0.1.44-open-finance.1 — candidata Fase 3.1

- Otimização da captura do snapshot, da classificação e da paginação do Open Finance ajustado.
- Projeção de competência e diagnóstico de faturas disponíveis por seleção explícita. A visão bancária continua sendo a entrada padrão.
- Schema efetivo 18. O candidato inclui as migrations 17 e 18 já aprovadas nas Fases 1 e 2.
- Homologações física e financeira reservadas ao proprietário. Candidata para instalação isolada.

## 0.1.43-open-finance.1

- O gráfico de investimentos pode usar coletas completas da instituição quando os ativos têm datas financeiras distintas. O eixo identifica a data de coleta e a inspeção dos pontos mostra as referências originais.
- A composição da carteira abre as posições filtradas por classe. As categorias de rendimentos abrem os créditos correspondentes, com o período e a moeda da Visão geral.
- O add-on usa o mesmo slug e o schema 16.

## 0.1.42-open-finance.1

- KPI e lista de cartões exibem o saldo em aberto nativo, com posições preservadas, datas e cobertura parcial.
- Conexões ativas têm preferência individual de coleta automática. Conexões arquivadas ficam em seção recolhível.
- A arte aprovada do Finance V17 aparece no catálogo, no cabeçalho e nos ícones locais do navegador.

## 0.1.41-open-finance.1

- Cartões exibem a última posição comprovada com a referência da coleta. A consolidação atual continua condicionada à auditoria de escopo e consentimento.
- O KPI, a Visão geral e a aba Cartões compartilham a mesma projeção de saldo utilizado e limite.
- Movimentações exibe datas em cada linha e apresenta diagnóstico quando a API entrega uma página incompleta ou quando a montagem falha.
- Faturas recebem título amigável e datas legíveis, com o horário e fuso da origem no detalhe. Schema 16.

## 0.1.40-open-finance.1

- BRL e USD são arredondados para duas casas na apresentação. Cotações PTAX e quantidades mantêm a precisão da fonte.
- Diagnóstico dos cartões diferencia falhas locais de vínculo, ausência de evidência de coleta e estado do consentimento.
- Cobertura de cartões é recuperável nos cenários de associação comprovada. A causa dos bloqueios reais permanece pendente de homologação.

## 0.1.39-open-finance.1

- Cartões usam o crédito utilizado documentado pela Pluggy. O resumo e a lista compartilham o cálculo, com limites verificáveis e motivos de exclusão.
- A carteira preserva as categorias Pluggy e exibe valores originais em destaque. O cache PTAX busca automaticamente as datas financeiras das posições, dos movimentos e dos snapshots.
- A coleta automática informa a política efetiva e permite ao proprietário configurar cada conexão gerenciada. A navegação usa ícones distintos.

## 0.1.38-open-finance.1

- Define a moeda de apresentação no cabeçalho e consolida Pluggy e SnapTrade nos seis indicadores.
- Integra as instituições, composição, rendimentos e séries patrimoniais. Mantém o caixa da corretora separado dos investimentos.
- Usa faturas atuais identificadas para o subtotal de cartões e explicita lacunas de cobertura ou cotação.
- Preserva o schema 16 e as consultas anteriores da API.

## 0.1.37-open-finance.1

- Corrige a descoberta Personal com o envelope `results` e o vínculo `connection_id` do SDK SnapTrade.
- Adiciona diagnóstico sanitizado da última tentativa, com correlação entre interface, resposta e log.
- Recupera o diagnóstico pelo status autenticado quando o proxy substitui a resposta da coleta. O schema permanece em 16.

## 0.1.36-open-finance.1

- SnapTrade Personal opcional e somente leitura para autorizações internacionais já conectadas, com cache e agendamento separado do Pluggy.
- Carteira unificada, caixa separado, posições, operações, proventos, snapshots e apresentação em moeda original, BRL ou USD com PTAX de venda.
- Migration aditiva 016 e diagnóstico de cobertura por conta. Homologação com Charles Schwab e Home Assistant pelo proprietário.

# 0.1.35-open-finance.1

- Reconhece despesas bancárias com categoria e evidência compatíveis, preservando a revisão e a proveniência original.
- Exibe compras identificadas do cartão separadamente, consolida saldos independentes e mostra a cobertura do subtotal.
- Organiza os indicadores em dois grupos, detalha a reconciliação bancária e dá ao histórico patrimonial um filtro próprio.
- Agenda a leitura automática do cache a cada 24 horas por padrão. A aba Conexões permite alterar as preferências.
- Permite ordenar o conjunto de movimentações antes da paginação e consultar até 500 registros por página.
- A migração aditiva 015 persiste e audita a preferência de sincronização, preservando o histórico patrimonial.

# 0.1.34-open-finance.1

- Categoria efetiva unificada entre ranking, movimentações e navegação contextual.
- Perspectivas econômica e bancária, seis indicadores e posições compactas por instituição e cartão.
- Controle de privacidade global, navegação mensal e anual, identidades locais e resumo de qualidade.
- Migration aditiva para schema 14 com snapshots prospectivos dos investimentos.

# 0.1.33-open-finance.1

- Classificação analítica local com regras nativas e personalizadas, revisão manual e auditoria.
- Simulação e aplicação retroativa com proteção de decisões manuais e reversão auditável.
- Fluxo ajustado, posições de cartões e rendimentos identificados no Open Finance.
- Migração aditiva do schema 12 para 13. Orientações de reversão em DOCS.md.

# 0.1.32-open-finance.1

- Visão geral do Open Finance com indicadores, fluxo agrupado, composição da carteira e ranking de saídas.
- Posições atuais restritas às conexões elegíveis, com zero confirmado distinto de saldo indisponível.
- Histórico completo, filtros rápidos, qualidade dos dados e modos de privacidade visual.
- Apresentação em português brasileiro. Schema 12 preservado.

# 0.1.31-open-finance.1

- Open Finance com visão geral, movimentações, cartões, investimentos, crédito e conexões.
- Consolidados e filtros por período, moeda e instituição, com indicação de cobertura e frescor quando disponíveis.
- Proteção visual de valores e navegação contextual entre registros relacionados.
- Schema 12 preservado. Homologação operacional pelo proprietário pendente.

# 0.1.30-open-finance.1

- Filtros operacionais do Open Finance mostram apenas conexões ativas. Todas mantém o histórico e a administração continua exibindo conexões arquivadas.

# 0.1.29-open-finance.1 — candidata em homologação

- Cadastro e administração privada de conexões Pluggy, com credenciais cifradas e versão por conexão.
- Arquivamento e substituição com novo identificador interno, mantendo o histórico e o vínculo arquivados.
- Migração aditiva para schema 12. Preserve um backup recuperável de schema 11 antes da atualização.

# 0.1.28-open-finance.1 — candidata em revisão

- Operação administrativa explícita para corrigir somente o binding Santander quando a inversão inicial for comprovada e não houver registros importados.
- Preserva histórico, Itaú e financeiro manual; inclui auditoria privada, confirmação de backup e reversão seletiva. Sem migrations ou chamadas Pluggy.
- Sem execução na inicialização ou navegação. Publicação limitada a PR draft; implantação e recuperação em produção dependem de autorização posterior.

# 0.1.27-open-finance.1

- Cobertura completa dos recursos Pluggy disponíveis no staging, com paginação e vínculos verificáveis, sem promoção automática a registros oficiais.
- Perfil explícito por conexão: strict (padrão), meupluggy_personal e sandbox, mantendo isolamento entre aplicações.
- No perfil pessoal, coleta financeira e auditoria de consentimento têm apresentação independente: coleta concluída e consentimento não validado mantêm resultado geral PARTIAL. Consentimentos estrangeiros continuam rejeitados.
- Preservação da moeda e proveniência temporal históricas, concorrência SQLite e proteção de navegação/geração por consulta.
- Schema 11 com migration 011; atualização a partir do schema 10 exige backup coordenado. Sincronização automática permanece desativada por padrão.
- Limitação conhecida: ITEM_ID_DIFFERENT na auditoria de consentimentos MeuPluggy, sem reassociação ou bypass de autorização.

# 0.1.27-open-finance.1 — Gate B, candidata local não publicada

- Projeções tipadas e navegação dos dez recursos de staging nas seis áreas existentes: contas/cartões, transações, faturas, posições/movimentos, crédito, extratos e consentimentos.
- Migration 011 aditiva: vínculos de fatura exatos, histórico dos vínculos, checkpoints e auditoria de FULL/INCREMENTAL/RESUME. Tabelas oficiais e migrations 001–010 preservadas.
- Reconciliação incremental por upsert de alterações e replay seguro de coleções; não usa createdAt como delta completo nem cursor persistido de snapshot mutável.
- Revisão explícita de D09: metadados de paginação aceitam números integrais finitos, inclusive Decimal; bool, fração e totais inconsistentes continuam rejeitados.
- Cache desatualizado, coleta vazia, indisponível, interrompida e não consultada são distintos. Nenhum patrimônio é inferido e nenhum extrato é baixado.
- Guarda de consentimento estrangeiro preservada. Histórico pode ser consultado com aviso sem autorizar nova ingestão inconsistente.
- Novo default de auto-sync false; opções já persistidas não são regravadas. Lifecycle, OAuth/MCP, scheduler e oito artefatos protegidos preservados.
- Validação local e sintética. Nenhuma publicação, coleta real ou homologação Supervisor é implicada.

# 0.1.26-open-finance.1 — D08 release candidate

- Corrige a invalidação concorrente de API Key por resposta 401 tardia.
- Preserva códigos de falha da coleta na interface e apresenta mensagens estáticas sanitizadas, sem atribuir credenciais inválidas a uma recusa genérica.
- Schema 10, migrations, guards de escopo, lifecycle e dados oficiais preservados.
- Santander/Itaú reais não verificados: esta release não promete corrigir rejeição externa ou divergência de Item.

# Finance V17

## 0.1.25-open-finance.1

- Add allowlisted Open Finance failure diagnostics for account/Item scope and application/resource authentication, correlated with local runs.
- Preserve original error codes, API responses, validation guards, provider calls, bank selection, staging and idempotency. No new migration or financial behavior.
- Never log banking identifiers, credentials, payloads or financial values. Existing configuration and auto-sync preferences are unchanged.
- Release evidence distinguishes synthetic ARM64/container checks from Supervisor homologation. See docs/open-finance/RELEASE_0.1.25.md for deployment and schema-10 rollback gates.

## 0.1.24-open-finance.1

- Replace the unsupported-auto-sync startup rejection with isolated cached-coverage workers. Enable the default only for new options; preserve explicit persisted false and document activation after update.
- Reuse manual coverage ingestion, per-connection leases, binding verification and revision history; record automatic runs as `AUTO:coverage` rather than impersonating the owner.
- Isolate incomplete institution credentials with fixed diagnostics, without preventing API startup or a valid peer connection.
- Serve HTTP requests concurrently with a limit of 16 workers. Keep the wrapper, financial scheduler, migrations, OAuth/MCP permissions and protected Unicode bytes unchanged.
- Incorporate H06-R cancellation: bounded ingestion shutdown, INTERRUPTED audit state, fenced lease recovery and discarded late I/O results; at most one unresolved transport call per institution.
- Avoid duplicate startup collections after a recent automatic success and back off after recent failure. Do not turn expired authorization into empty product snapshots; expose Item/consent diagnostics.
- No new migration, Item update, live balance, consent renewal, official financial promotion or automatic modification of existing options. Tests and residual Supervisor limitations are documented separately.

## 0.1.23-open-finance.1 — experimental review candidate

- Add versioned cached-read contracts for configured Items, resource permissions, consents, bank/credit accounts, balances, limits, transactions, investment positions/movements, loans, bills and statement references.
- Add migration 010 with extended staging, composite identities, parent/run foreign keys, revision history and collection quality. Preserve migrations 001–009 and all official financial tables.
- Reuse existing leases/fencing and save legacy/extended projections atomically per page. Manual full scans are idempotent; missing records are NOT_SEEN, never silently deleted.
- Add owner-only resource/history/progress queries and an explicitly confirmed manual cache-collection action. No remote Item update, live balance, SCR, consent modification, payment or automatic synchronization.
- Extend Open Finance to six responsive areas, with global privacy for monetary values and sensitive numerical fields. Do not infer balances, returns or consolidated wealth.
- Keep the eight historical protected artifacts, lifecycle, financial core, scheduler and OAuth/MCP permissions unchanged. MCP reports the candidate version.
- This candidate is published only for review on its work branch. No stable promotion, Supervisor homologation or Home Assistant update is implied.

## 0.1.22-open-finance.1 — local release preparation

- Add global monetary privacy with a header eye button, hidden-by-default presentation and a persistent local browser preference.
- Organize Open Finance into Overview, Flow, Assets and Connections; preserve existing query filters and pagination without inventing balances or investment positions.
- Improve Brazilian date/amount presentation, friendly account labels, keyboard navigation and responsive layouts.
- Preserve schema 9, migrations 001–009, HTTP contracts, authentication, financial rules, lifecycle and scheduler. No automatic bank sync or financial promotion.
- Privacy is presentation only: API responses, form values and browser memory are not encrypted or removed.
- Known pre-existing limitation: recurring revenue editing can also open a materialization dialog through the legacy delegated handler. Phase A did not fix or certify financial execution of that flow.
- This is a local, unpublished release preparation; publication, installation and Home Assistant operations require separate authorization.

## 0.1.21-open-finance.1 — local composition, not published

- Reuse the existing manual Pluggy staging, owner-only HTTP contracts and Open Finance query interface.
- Include additive migration 009 and the fixed Unicode13 search profile with its notices.
- Preserve the published 0.1.20-lifecycle.1 lifecycle functions and monitoring; add only private Pluggy options loading.
- Preserve financial rules, OAuth/MCP, existing options and the financial scheduler; no automatic bank sync or promotion.
- Local synthetic review candidate only. No production update, real banking access or installation is authorized.

## 0.1.18

- Add inclusive start/end expense_date competence bounds to finance_list_expenses, reusing the canonical expense API with existing search, pagination and lifecycle behavior.
- Add explicit Dashboard month selection to finance_get_summary; omitted month keeps the configured Finance clock/timezone's current month.
- Clarify tool schemas and descriptions: competence differs from due dates, invoice obligations and realized cash flow. Preserve the HTTP current_month due-date preset and schema 8 without migrations.

## 0.1.17

- Guarantee eligible recurring expense occurrences immediately after canonical HTTP/UI/MCP creation, using the shared domain materializer and scheduler year-end horizon.
- Commit new series, occurrences, invoice effects and permanent creation identity atomically; preserve replay and unique logical slots under concurrent scheduler/manual catch-up.
- Default the recurring expense UI materialization dialog to year end instead of today; explicit earlier limits remain supported and may legitimately create zero occurrences.
- Preserve OAuth refresh, seven recurring MCP tools, protected history, schema 8 and all existing migrations. Real-host scheduler/log status is not inferred from local fixtures.

## 0.1.16

- Add explicit MCP recurring-expense list/get/create, prospective change, this-and-future, individual planned-payment override and terminal end tools using canonical API/domain operations.
- Create one rule, not manual monthly expenses; keep materialization in the domain/scheduler and preserve paid/protected history, six methods and month-end calendar rules.
- Reuse permanent transactional identities for creation and all exposed writes; bind category in the new prospective external identity scope without changing legacy UI replay keys.
- Preserve OAuth authorization/refresh rotation, bearer capabilities and schema 8. BANK_TRANSFER recurrence support remains deferred; no migration or deployment is implied.

## 0.1.15

- Add durable public-client OAuth refresh tokens with schema migration 008.
- Keep access tokens short-lived (15 minutes); rotate single-use refresh tokens within a 30-day absolute authorization family lifetime.
- Store only token hashes; atomically rotate tokens and revoke a family on proven reuse, including its access tokens.
- Preserve client/resource binding, non-escalating scopes, legacy access tokens, PKCE, exact callbacks, consent, CSRF and browser CSP.
- Advertise the refresh_token grant and explain automatic renewal in the consent page. No deployment or real-client validation is implied by this local release.

## 0.1.14

- Add a clear planned-payment scope selector for recurring expenses: only this entry or this and eligible future entries, using the existing protected-history contracts.
- Keep prospective series edits separate, require the card when applicable, and normalize unused payment associations without recording payments.
- Keep the recurring-origin indicator inline with the entry name, with accessible expense/revenue tooltips.
- Preserve schema 7, scheduler, realized-flow semantics, and OAuth security; no new migration.

## 0.1.13

- Materialize recurring expenses on every scheduler cycle, preserving annual catch-up, slot identity, retries, and protected history.
- Use net payment/receipt flows by event date in the realized six-month chart, including reversals and invoice payments without double counting.
- Show current competence entries with a discreet recurring-origin indicator and links to the existing expense and revenue lists.
- Allow the six existing planned payment methods for only one recurring occurrence or this and future occurrences; preserve protected and paid history.
- Preserve prospective recurrence slot ordinals before materialization; no schema change or new migration.

## 0.1.12

- Allow the exact validated OAuth callback in the consent document's CSP so Chromium can follow the authorization redirect.
- Preserve the strict login CSP, other security directives, redirect validation, PKCE, CSRF, browser binding, and single-use authorization codes.

## 0.1.11

- Add an isolated MCP Inspector OAuth client with an exact loopback callback.

## 0.1.10

- Accept OAuth authorization POST requests from opaque browser origins (`Origin: null`) while preserving CSRF, binding, and exact-origin protections.

## 0.1.9

- Improve OAuth/MCP compatibility with legitimate optional request parameters, including ChatGPT's `ui_locales`.
- Preserve strict redirect, PKCE, scope, resource, CSRF, consent, and authorization-code validation.

## 0.1.8

- Automatically upgrade existing Finance V2 databases before startup.
- Apply the schema 6 to 7 upgrade safely before API and scheduler startup.
- Add release and migration consistency checks.
- Preserve the OAuth and MCP support introduced in 0.1.7.
