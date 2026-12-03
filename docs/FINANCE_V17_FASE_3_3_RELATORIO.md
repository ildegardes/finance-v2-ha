# Finance V17 · Fase 3.3

## Auditoria inicial

Base de distribuição `3d8f847390c15cb13158d42d74d90b0399dade4c`, versão `0.1.45-open-finance.1`, schema 18. O [inventário extraído antes das alterações](open-finance/fase-3-3/inventario-base.json) registra as 17 definições MCP, as 135 rotas REST e as assinaturas de 53 módulos. As respostas legadas usam conteúdo textual e estruturado, com payload por ferramenta derivado das operações vigentes.

| Área | Cobertura MCP anterior | API, domínio e proteções antes da mudança | Lacuna identificada |
| --- | --- | --- | --- |
| Financeiro manual | Resumo mensal, despesas e cadastros básicos | Agregados separam competência, vencimento e realização. Rotas de auditoria por lançamento. | Diagnóstico e consultas de receitas, parcelas e faturas |
| Catálogo | Lista e cria categorias, contas e cartões | Estado ativo via PATCH de catálogo, card com calendário versionado. Nome normalizado único para categoria e tag. Subcategoria sob controle UI. | Renomeação canônica e grafo completo de referências para mesclagem |
| Despesas recorrentes | Sete ferramentas legadas | Versões materializadas sob limites e proteção de lançamentos pagos. Algumas mudanças amplas já estão no MCP legado. | Prévia que delimite a alteração e possa ser validada junto à escrita |
| Receitas, parcelas e faturas | Sem ferramentas específicas | Chaves permanentes em várias criações e liquidações. Determinadas edições e cancelamentos não usam essas chaves. | Operações amplas precisam validar a mesma revisão e registrar o resultado atomicamente |
| Open Finance | Sem ferramentas | REST exclusivo de UI, projeção FINANCE-ADJUSTED/1 e classificação v2. | Ponte de consulta com campos permitidos por tipo de resposta |
| Classificação | Sem ferramentas | CSRF e identidade UI. Lotes validam eventos, digest e snapshot. Regras têm revisão. Criação REST gera ID. | Vincular prévia à identidade MCP e garantir replay das novas escritas |
| Conciliação | Sem ferramentas | CSRF. Confirmação transacional dos tipos de vínculo e reversão com revisão. | Vincular prévia e confirmação ao cliente e à proposta |
| Investimentos e sincronização | Sem ferramentas | SnapTrade local e coleta protegida. O registro de conexões dá acesso a ações administrativas na UI. | Consulta com minimização. Disparo por MCP depende de reserva durável, cooldown por conexão e avaliação de autorização por conexão |
| OAuth | Leitura e escrita legadas | OAuth e credenciais externas compartilham validação da lista de escopos. | Novos escopos explícitos e descoberta filtrada, com consentimento e sem alteração de concessões existentes |

### Lacunas que condicionam a exposição

A mesclagem e a transferência dependem de uma política que preserve as versões históricas e valide todas as referências a categorias e subcategorias, inclusive referências em JSON de decisões e revisões de regras. O domínio atual não oferece essa operação. A API de liquidações possui idempotência em vários pontos, mas as operações destrutivas e abrangentes ainda precisam verificar a revisão da prévia na transação do efeito. A execução de sincronização por MCP também exige proteção durável contra replay e uma definição testável de quais conexões o cliente pode sincronizar. A candidata expõe cada operação conforme o mecanismo de segurança implementado e testado. A matriz posterior indica a cobertura efetiva.

## Cobertura posterior

| Domínio | Entrega da candidata | Lacunas com impacto na homologação |
| --- | --- | --- |
| Financeiro geral | Resumo mensal legado, agregados canônicos, busca por competência, listas, detalhes e auditoria | Os filtros de indicadores dependem do contrato canônico. |
| Categorias | Listagem, criação legada, detalhe, contagens de dependências, renomeação via REST e MCP. A renomeação preserva ID, verifica o nome anterior, normaliza unicidade e grava auditoria. | Mesclagem, alteração de atividade pelo MCP e controles visuais novos. A contagem de dependências apoia inspeção e ainda não serve como plano de migração de referências. |
| Subcategorias, contas, cartões e tags | Subcategorias com categoria pai e criação canônica. Consultas de cadastros ativos e inativos, criação legada de contas e cartões, detalhe de cartão e versão de calendário. | Renomeação, transferência e mesclagem de subcategorias, edição de contas e cartões, alteração de atividade e gestão de tags fora dos contratos expostos. |
| Despesas | Criação legada, filtros, detalhe, auditoria, registro e estorno de pagamento. | Edição, cancelamento, reativação, exclusão lógica, substituição de pagamento e transferência entre faturas por MCP. |
| Receitas | Criação, consulta, auditoria, recebimento e estorno. | Edição e cancelamento pelo MCP. |
| Recorrências | Sete ferramentas de despesas legadas, criação e consulta de séries de receita. | Previews abrangentes para despesas recorrentes e gestão de versões e materialização de receitas via MCP. |
| Parcelamentos | Criação canônica, lista e detalhes sem desagrupar a série. | Cancelamento futuro com prévia e séries com entrada e valores desiguais. |
| Faturas e pagamentos automáticos | Consulta de fatura manual, compras, revisões e pagamentos, registro e estornos. | Fechamento, cancelamento, correção, configuração de pagamento, mudança de fatura, controle de liquidações automáticas e inspeção das falhas do agendador por MCP. |
| Movimentos importados | Paginação e filtros do analytics existente, identidade e revisão da decisão manual e classificação v2. | Filtros analíticos adicionais de faixa de valor, instituição e alguns atributos combinados. A filtragem atual aceita instituição por conexão resolvida e cartão por produto e conta. |
| Projeção ajustada | FINANCE-ADJUSTED/1, ponte, hierarquia, cards e detalhe com snapshot. | As limitações de tempo e cobertura herdadas seguem aplicáveis. |
| Classificação e regras | Decisão individual como lote de um item, até 100 itens por lote, prévia financeira, confirmação, auditoria e undo. Regras personalizadas com precedência, revisão, arquivamento, preview e aplicação retroativa. | Editor de regra derivada automaticamente de um movimento e alterações de regras nativas pelo MCP. O histórico MCP é paginado globalmente. |
| Conciliação | Candidatos, consulta e quatro tipos canônicos de vínculo, prévia, confirmação e reversão. | Os metadados da reversão descrevem as referências e a nova revisão. A prévia de reversão ainda não calcula efeitos ajustados completos. |
| Investimentos | Posições normalizadas, patrimônio e atividades, leitura histórica e de rendimentos quando disponíveis. | Administração de regras de atividade de investimento pelo MCP. |
| Sincronização | Conexões, execuções, cobertura e preferências para consulta, com falhas sanitizadas. | Disparo, alterações de preferências e controle por conexão. O motor de coleta já limita concorrência por lease. Uma escrita MCP ainda precisa unir a reserva durável da operação ao lease e confirmar a política por conexão. |

A matriz por ferramenta inclui anotações de risco, os escopos e a operação canônica. Os schemas de saída REST podem ser cruzados com o contrato MCP que usa esses serviços. Na implementação nova, as respostas trazem um objeto em `structuredContent`. Há seleção de campos específicos para as leituras importadas. O catálogo atual anuncia schemas de entrada. [Matriz de ferramentas](open-finance/fase-3-3/matriz-de-ferramentas.md) · [Catálogo MCP completo](open-finance/fase-3-3/catalogo-mcp.json) · [Contrato REST](open-finance/fase-3-3/contratos-api.json)

Os blocos de aceite, a matriz de escopos e os controles de risco e replay estão descritos em detalhe. [Cobertura e permissões](open-finance/fase-3-3/COBERTURA.md)

## Compatibilidade, migração e auditoria

A migração 19 adiciona quatro colunas às tabelas OAuth para armazenar as permissões de gestão. Os checks e hashes de 1 a 18 permanecem preservados. Grants legados preservam escopos, identidade e validade. O owner concede escopos novos por autorização OAuth com PKCE. O refresh não expande a concessão. O teste de upgrade 18→19 verificou histórico preservado, FK, integridade e restauração da cópia 18 com a guarda da versão anterior. O modelo de verificação do registro Open Finance reconhece o schema 19 após checar o hash adicional e continua validando intactas as tabelas protegidas.

Os caminhos MCP novos usam o ator autenticado. Escritas manuais com chave permanente gravam correlação determinística, identidade e resultado canônico. Classificação e conciliação registram digest de domínio, revisões, atores e vínculos de reversão. A uniformização de correlação e resultado de falhas em todos os eventos e a auditoria avançada por recurso continuam parciais. A base de homologação não traz credenciais reais.

O tratamento de dados importados seleciona campos úteis, passa pela projeção de privacidade existente, retira payload bruto, contraparte estruturada e números identificáveis. Descrições podem conter conteúdo residual de texto livre e permanecem marcadas como não confiáveis. Entrada validada e lista fixa de operações impedem que esse conteúdo amplie escopos ou mude ferramentas.

## Testes, desempenho e homologação

Regressão Windows em processos independentes, 434 testes enumerados, 430 aprovados após a reexecução da suíte SnapTrade com os limites históricos de migração e 4 saltos POSIX. A regressão inclui cards e Central de Classificação em navegador headless, os cenários financeiros A–D e a preservação do MCP. Os testes novos cobrem autorização OAuth real sintética incluindo PKCE e refresh, chamadas diretas sem escopo, alterações entre prévia e confirmação, concorrência de lote, replay, auditoria, reversões, equivalência amostral e sanitização. A equivalência de todas as combinações das 58 novas ferramentas com a interface e REST permanece parcial.

O resumo de benchmark segue o mesmo relatório com diagnóstico em 1, 3, 12 e 36 meses, em 250 e 1.000 registros mensais, com três amostras. A comparação faz igualdade exata da projeção canônica 0.1.45 e candidata e mede separadamente o transporte MCP. O guia contém os comandos de homologação e o procedimento de atualização, nova autorização e refresh do conector. [Roteiro do proprietário](open-finance/fase-3-3/ROTEIRO_MCP.md)

| Meses | Registros/mês | Baseline p50 (s) | Candidata p50 (s) | MCP p50 (s) |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 250 | 0.0197 | 0.0194 | 0.0353 |
| 3 | 250 | 0.0548 | 0.0542 | 0.0688 |
| 12 | 250 | 0.2146 | 0.2216 | 0.2335 |
| 36 | 250 | 0.6869 | 0.6931 | 0.7120 |
| 1 | 1000 | 0.1190 | 0.0956 | 0.0870 |
| 3 | 1000 | 0.2112 | 0.2106 | 0.2339 |
| 12 | 1000 | 0.9353 | 0.9143 | 0.8994 |
| 36 | 1000 | 2.9411 | 2.9710 | 2.8379 |

O relatório canônico foi idêntico em oito cenários Windows. As leituras MCP completaram as três amostras de cada cenário. Os valores são medições sintéticas de latência de parede, com amostra curta. A limitação histórica de diagnóstico em 36 meses no Raspberry Pi 4 físico permanece pendente de homologação. Sem aumento de timeouts ou cache novo.

No ARM64 emulado, 59 testes passaram com o código candidato montado. A imagem final, com o código empacotado, repetiu os 31 testes de MCP e cobertura. A imagem AMD64 passou em dez testes MCP. As dependências foram verificadas em ambas as imagens. A base sintética do asset passou nas verificações SQLite e no teste HTTP da interface e da projeção MCP com os resultados de `fixture.json`.

## Candidata e publicação

Branch `codex/finance-v17-fase-3-3`. O commit imutável está em `RELEASE_MANIFEST.json` e na referência dereferenciada da tag `v0.1.46-open-finance.1`. O manifesto e `SHA256SUMS` identificam a fonte, a imagem ARM64, a base sintética e o pacote de benchmark e evidências. [Pré-release no GitHub](https://github.com/ildegardes/finance-v2-ha/releases/tag/v0.1.46-open-finance.1)

## Status

| Verificação | Resultado |
| --- | --- |
| `FASE_3_3_STATUS` | PARTIAL |
| `MCP_INVENTORY_STATUS` | PASS |
| `LEGACY_MCP_COMPATIBILITY_STATUS` | PASS |
| `MCP_DISCOVERY_STATUS` | PASS |
| `MCP_SCHEMA_VALIDATION_STATUS` | PASS |
| `OAUTH_SCOPE_STATUS` | PASS |
| `AUTHORIZATION_ISOLATION_STATUS` | PASS |
| `CATALOG_MANAGEMENT_STATUS` | PARTIAL |
| `CATEGORY_RENAME_STATUS` | PASS |
| `CATEGORY_MERGE_STATUS` | NOT_VERIFIED |
| `SUBCATEGORY_MANAGEMENT_STATUS` | PARTIAL |
| `EXPENSE_MANAGEMENT_STATUS` | PARTIAL |
| `REVENUE_MANAGEMENT_STATUS` | PARTIAL |
| `RECURRING_MANAGEMENT_STATUS` | PARTIAL |
| `INSTALLMENT_MANAGEMENT_STATUS` | PARTIAL |
| `INVOICE_MANAGEMENT_STATUS` | PARTIAL |
| `OPEN_FINANCE_READ_STATUS` | PARTIAL |
| `ADJUSTED_PROJECTION_STATUS` | PASS |
| `INDIVIDUAL_CLASSIFICATION_STATUS` | PARTIAL |
| `BATCH_CLASSIFICATION_STATUS` | PASS |
| `CLASSIFICATION_RULES_STATUS` | PARTIAL |
| `FINANCIAL_PREVIEW_STATUS` | PARTIAL |
| `RECONCILIATION_STATUS` | PASS |
| `INVESTMENT_READ_STATUS` | PARTIAL |
| `SYNC_MANAGEMENT_STATUS` | PARTIAL |
| `IDEMPOTENCY_STATUS` | PARTIAL |
| `CONCURRENCY_STATUS` | PASS |
| `AUDIT_STATUS` | PARTIAL |
| `REVERSAL_STATUS` | PARTIAL |
| `PRIVACY_STATUS` | PARTIAL |
| `UNTRUSTED_CONTENT_STATUS` | PASS |
| `REST_MCP_EQUIVALENCE_STATUS` | PARTIAL |
| `FINANCIAL_EQUIVALENCE_STATUS` | PASS |
| `PERFORMANCE_REGRESSION_STATUS` | PASS no Windows, limites do ARM64 nativo seguem pendentes |
| `SCHEMA_VERIFICATION_STATUS` | PASS |
| `REGRESSION_TEST_STATUS` | PASS no Windows com 4 saltos POSIX |
| `ARM64_EMULATED_STATUS` | PASS |
| `SYNTHETIC_HOMOLOGATION_DATA_STATUS` | PASS |
| `CHATGPT_CONNECTOR_UPDATE_PROCEDURE_STATUS` | PASS |
| `CHATGPT_CONNECTOR_LIVE_VALIDATION_STATUS` | PENDING_OWNER_VALIDATION |
| `RASPBERRY_PI_4_NATIVE_STATUS` | PENDING_OWNER_VALIDATION |
| `REAL_DATA_VALIDATION_STATUS` | PENDING_OWNER_VALIDATION |
| `VERSIONING_STATUS` | PASS |
| `GITHUB_PUBLICATION_STATUS` | Consulte o estado da pré-release e dos assets no GitHub |
| `SANKEY_BACKLOG_PRESERVED` | PASS |
| `ORIGINAL_CHECKOUT_PRESERVED` | PASS |
| `PRODUCTION_MODIFIED` | false |
| `DEPLOYMENT_EXECUTED` | false |
| `CANDIDATE_VERSION` | 0.1.46-open-finance.1 |
| `CANDIDATE_COMMIT` | commit apontado pela tag e registrado no manifesto |
| `CANDIDATE_TAG` | v0.1.46-open-finance.1 |
| `CANDIDATE_URL` | [Finance V17 0.1.46-open-finance.1](https://github.com/ildegardes/finance-v2-ha/releases/tag/v0.1.46-open-finance.1) |
| `NEXT_PHASE_RECOMMENDATION` | Completar as lacunas da 3.3 e aguardar a homologação e a autorização do proprietário. |
