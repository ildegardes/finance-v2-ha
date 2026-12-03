# Finance V17 · Publicação regular da Fase 3.3

## Distribuição no GitHub

Versão `0.1.46-open-finance.1`, schema 19. A tag `v0.1.46-open-finance.1` aponta para o commit funcional `a92aff2d56bd08f672380f41641255e46734b1f3`. O merge de distribuição em `master` é `96998e1cf2c64f9bbe22476cae519b28df8a6cf0`. Este relatório e os testes de promoção são uma revisão documental posterior ao merge. As árvores `finance-v17` e `repository.yaml` da distribuição correspondem à tag. [Release 0.1.46](https://github.com/ildegardes/finance-v2-ha/releases/tag/v0.1.46-open-finance.1) · [Release anterior 0.1.45](https://github.com/ildegardes/finance-v2-ha/releases/tag/v0.1.45-open-finance.1)

Os seis assets da candidata e os cinco da 0.1.45 foram baixados e conferidos com os registros do GitHub, os manifests e `SHA256SUMS`. Nos tarballs ARM64, o hash do config OCI coincidiu com a imagem efetivamente executada nos testes. Os IDs, bytes e SHA-256 dos assets constam em [pré-verificação dos artefatos](open-finance/fase-3-3-publicacao-evidencias/preflight.json). O manifesto de build continua descrevendo a candidata como pré-release na data da geração. O estado atual de distribuição é o da página do GitHub.

## Compatibilidade com o Supervisor

A diferença em `finance-v17/config.yaml` é o valor de `version`. O hash do repositório registrado gera o prefixo `8327184f`, e o slug `finance_v17` conserva o identificador `8327184f_finance_v17`. A versão está no mesmo diretório de build do repositório. As arquiteturas aarch64 e amd64, a porta 8766, o diretório `/data`, o banco `finance_v2.sqlite3` e o esquema de opções permanecem compatíveis. O Supervisor compila a imagem a partir de `master`. O tar ARM64 é um artefato para verificação e recuperação isolada. A atualização na interface e o build no Raspberry Pi do proprietário seguem para homologação física. [Como o Supervisor distribui apps](https://contributors.home-assistant.io/apps/how-apps-work/) · [Configuração dos apps](https://contributors.home-assistant.io/apps/reference/configuration/)

As opções de interface, OAuth, clientes externos, Pluggy, SnapTrade e sincronização continuam no volume do app. Os contratos do endpoint HTTPS e as rotas encaminhadas pelo túnel permanecem compatíveis no código. O tráfego do túnel Cloudflare do proprietário fica para a validação operacional.

## Upgrade e rollback sintéticos

| Verificação | Resultado |
| --- | --- |
| Migração e reinício | As imagens publicadas reproduziram 18 → 19 no mesmo volume e aplicaram apenas 019. Os 18 registros anteriores do histórico, incluindo os checksums, coincidiram. O segundo startup e a chamada direta de migração não reaplicaram operações. |
| Banco e dados | `integrity_check=ok`, zero violações de FKs. Hashes e contagens de 77 tabelas nas colunas anteriores preservados, incluindo registros financeiros, resultados importados, relações, decisões, regras desativadas e uma conciliação existente. |
| Configuração | Opções, registro de integrações e chaveiro preservados por SHA-256. A mesma chave abriu a mesma credencial gerenciada sintética antes e depois. As conexões Itaú e Santander e o agendador permaneceram configurados. As opções SnapTrade foram verificadas por identidade do manifesto e do código de configuração. |
| OAuth legado | O mesmo access token da 0.1.45 funcionou na 0.1.46 e após restaurar a cópia 18. A migração preservou os grants, famílias e tokens válidos e inicializou os novos campos com string vazia. O refresh antigo girou com o mesmo conjunto de escopos. A tentativa de ampliar por refresh foi rejeitada. |
| MCP e REST | O catálogo legado de 17 definições e as respostas do dashboard tiveram equivalência. A autorização nova com escopos de leitura retornou 46 ferramentas. Com os nove escopos, o cliente recebeu 75, incluindo 58 de gestão. Os testes verificaram schemas de entrada, anotações e `structuredContent`. O privilégio de escrita foi negado por escopo, e a prévia, a confirmação e o replay funcionaram no dado sintético após as comparações de preservação. |
| Equivalência financeira | A projeção ajustada REST tinha o mesmo hash nos dois binários e após rollback. Seis regressões A–D passaram na imagem final ARM64. A visão padrão e a árvore incluída na distribuição correspondem à candidata. |
| Rollback | O binário 0.1.45 rejeitou schema 19. Em outro volume, a cópia SQLite consistente de schema 18, com as mesmas opções e chaveiro, iniciou a 0.1.45 e reproduziu os hashes, o dashboard, a projeção e o MCP anteriores. |

O ensaio usou imagens ARM64 publicadas, emuladas em volumes descartáveis, sem rede e sem portas publicadas. Os processos de startup, servidor e scheduler foram iniciados e encerrados no próprio contêiner. O script usa os dois tarballs já carregados no Docker e um destino de evidências inexistente. [Upgrade, escopos e rollback](open-finance/fase-3-3-publicacao-evidencias/upgrade-results.json) · [Cenários A–D](open-finance/fase-3-3-publicacao-evidencias/financial-a-d.txt)

```powershell
python tests/promotion33/validate_container_upgrade.py C:/Temp/finance-promotion-evidence
```

## OAuth e catálogo MCP

| Escopo | Capacidade |
| --- | --- |
| `finance:read` | Consultas legadas e base para os escopos adicionais |
| `finance:write` | Escritas legadas em conjunto com `finance:read` |
| `finance:management:read` | Consultas de cadastro e do domínio financeiro manual |
| `finance:management:write` | Criação de receitas, séries de receita e parcelamentos |
| `finance:catalog:write` | Renomeação de categoria, criação de subcategoria e versão de calendário |
| `finance:openfinance:read` | Movimentos, classificação, projeção, conciliação, posições e estado da coleta |
| `finance:classification:write` | Regras personalizadas, prévia, confirmação e reversão de classificações. Exige também `finance:openfinance:read` |
| `finance:reconciliation:write` | Prévia, confirmação e reversão de vínculos. Exige também `finance:openfinance:read` |
| `finance:settlement:write` | Registro e estorno de pagamentos e recebimentos locais |

Os dois documentos públicos de descoberta, `/.well-known/oauth-protected-resource/mcp` e `/.well-known/oauth-authorization-server`, anunciam os nove escopos. Uma solicitação sem `scope` recebe `finance:read`. O desafio inicial também anuncia leitura. Um access token legado mantém as 17 ferramentas. A rotação de um refresh token conserva ou reduz os escopos do grant original. O servidor valida chamadas diretas e devolve `insufficient_scope` quando aplicável. A lista filtra ferramentas de gestão pelo token da sessão. [Matriz por ferramenta](open-finance/fase-3-3/matriz-de-ferramentas.md)

O campo `oauth_clients` nas opções do Finance V17 é uma string JSON e registra cliente público, identidade interna e callbacks exatos. O servidor reconhece escopos por código e por consentimento. O cadastro atual precisa de alteração apenas se mudar o identificador ou callback do conector. Preserve o registro e a identidade já usados pela conexão. Um novo identificador não herda automaticamente os grants antigos.

```yaml
oauth_clients: >-
  {"cliente-exemplo":{"identity_client_id":"CLIENT:finance-exemplo","redirect_uris":["https://exemplo.invalid/oauth/callback"]}}
```

O exemplo contém apenas valores ilustrativos. Se precisar registrar outro cliente autorizado, copie o identificador e o URI de retorno exatos fornecidos pela configuração do conector. O Finance usa cliente público com `token_endpoint_auth_method=none`, PKCE S256 e o recurso HTTPS exato do servidor terminado em `/mcp`. Configurações que solicitam cadastro dinâmico ou um segredo de cliente OAuth exigem outro modo compatível no conector.

### Atualizar o Finance V2 no ChatGPT

1. Após atualizar o app e verificar `initialize`, abra a conexão Finance V2 no ChatGPT web. Se o plano e a configuração expuserem escopos de autorização, solicite inicialmente `finance:read finance:management:read finance:openfinance:read`. Em uma configuração por manifesto compatível com cliente OAuth fornecido, esses três valores podem ser incluídos em `baseScopes`. Preserve o ID e callback da conexão. [Configuração OAuth de plugins](https://developers.openai.com/plugins/build/plugins)
2. Inicie uma nova autorização pelo conector e confira os itens exibidos no consentimento do Finance. Para o primeiro teste, aceite leitura do domínio manual e do Open Finance. Reserve escopos de escrita para um consentimento posterior. Reconectar só amplia o catálogo se a nova solicitação contiver os escopos novos. Uma solicitação com apenas `finance:read` mantém o catálogo legado.
3. Use **Refresh** na conexão. Para um catálogo fixo gerenciado pelo workspace, use **Admin Console → Plugins → Manage Legacy Apps → Tool control → Refresh** e revise as ferramentas habilitadas. Abra uma conversa nova com o Finance V2. [Atualizar ferramentas no ChatGPT](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt) · [Testar e atualizar metadados de um plugin](https://developers.openai.com/plugins/deploy/connect-chatgpt)
4. Consulte `finance_get_management_context` e compare os escopos efetivos com o consentimento. Se a interface da conexão existente só permitir o escopo padrão, registrar um novo cliente no Home Assistant por si só não muda o que o ChatGPT envia. Use uma configuração de conexão que aceite escopos explícitos, quando disponível no workspace. Registre somente a versão, os nomes dos escopos e a contagem de ferramentas na homologação.

A solicitação OAuth efetiva do conector instalado depende da configuração do ChatGPT. Ela não foi observada no ambiente do proprietário. O servidor atual também não declara `securitySchemes` por ferramenta nem usa o envelope Apps SDK para reautorização granular por ferramenta. Assim, o roteiro usa a nova autorização da conexão e o refresh do catálogo. A abertura automática de uma tela de ampliação de escopo a partir de uma ferramenta oculta segue sem homologação. [Autenticação e reautorização de ferramentas](https://developers.openai.com/plugins/build/auth)

## Roteiro para o proprietário

### Backup, atualização e retorno

1. Confira a instalação `8327184f_finance_v17`, a versão 0.1.45 e a porta 8766. Pare o app e aguarde o término do processo. Em **Configurações → Sistema → Backups**, faça um backup que inclua o app Finance V17 principal e seus dados. Guarde uma cópia e a chave de recuperação. O par de retorno é a imagem 0.1.45 com o volume de schema 18. O backup deve conservar o volume completo, incluindo banco, opções, chaveiro, credenciais criptografadas e registros OAuth. Uma cópia manual de SQLite requer o app parado e o volume completo, ou a API de backup do SQLite para uma cópia consistente.
2. Atualize o catálogo do Supervisor e selecione **Atualizar** na instalação existente ao aparecer 0.1.46. Confira nos logs a migração 019, a inicialização do servidor e do scheduler e o health com schema 19. Reinicie uma vez para confirmar que a migração é reaplicável sem alterações. Preserve repositório, slug e opções.
3. Se houver erro de migração, divergência de dados, reinício contínuo ou falha de autenticação, pare o app. Antes de restaurar, guarde um backup separado do volume pós-upgrade, com versão e data, para investigação ou recuperação. Restaure somente o Finance V17 a partir do backup anterior, com a imagem 0.1.45 e o banco 18 do mesmo par. Valide versão, schema, login, dashboard e MCP. O binário 0.1.45 rejeita schema 19. [Backup e restauração parcial no Home Assistant](https://www.home-assistant.io/common-tasks/general/backups/)

### Homologação com o conector

Comece apenas com consultas. Verifique versão e escopos, categorias e subcategorias, movimentos importados, movimentos pendentes, projeção ajustada e regras existentes. Confira também o dashboard padrão e compare os resultados com a interface e a referência anterior.

Prepare então uma proposta para uma seleção pequena e explícita. Simule o impacto com a prévia financeira. Confirme somente após autorização explícita do proprietário, usando os mesmos argumentos e o token e digest da prévia. Consulte os resultados e a auditoria. Se o proprietário autorizar o teste de reversão, obtenha uma prévia de undo e confirme essa ação separadamente. O roteiro inicial não requer classificar o histórico nem ativar regras.

## Limitações e backlog da Fase 3.3.1

A distribuição mantém a cobertura parcial da Fase 3.3. O backlog inclui:

- Mesclagem de categorias, ativação e desativação de categorias pelo MCP, renomeação e reorganização de subcategorias, edição de contas, cartões e tags.
- Edição e cancelamento de despesas e receitas, gestão avançada de recorrências, parcelamentos com entrada e valores desiguais, cancelamento de parcelas futuras, gestão complementar de faturas e correção e substituição de pagamentos.
- Criação de regras derivadas de movimentos, gestão de regras nativas, disparo de sincronização e alteração de preferências por MCP, filtros adicionais de movimentos, complementação de auditoria e reversão e equivalência integral entre REST, interface e MCP.
- Demais lacunas registradas no [relatório funcional da Fase 3.3](FINANCE_V17_FASE_3_3_RELATORIO.md). O limite conhecido das consultas longas com diagnóstico continua sujeito à homologação física.

## Status

| Status | Resultado |
| --- | --- |
| `RELEASE_PUBLICATION_STATUS` | PASS · release regular, latest e assets verificados pelo GitHub |
| `SUPERVISOR_UPDATE_COMPATIBILITY_STATUS` | PASS · identidade, manifesto e build de distribuição verificados. Observação no aparelho pendente |
| `UPGRADE_SCHEMA_18_TO_19_STATUS` | PASS |
| `DATABASE_INTEGRITY_STATUS` | PASS |
| `DATA_PRESERVATION_STATUS` | PASS |
| `CONFIGURATION_PRESERVATION_STATUS` | PASS · esquema de opções e fixture sintética |
| `OAUTH_GRANT_PRESERVATION_STATUS` | PASS |
| `OAUTH_SCOPE_DISCOVERY_STATUS` | PASS · servidor e OAuth sintético |
| `LEGACY_MCP_COMPATIBILITY_STATUS` | PASS |
| `MANAGEMENT_MCP_DISCOVERY_STATUS` | PASS |
| `MCP_AUTHORIZATION_STATUS` | PASS |
| `CHATGPT_CONNECTOR_UPDATE_PROCEDURE_STATUS` | PASS · procedimento condicionado à capacidade da configuração da conexão |
| `CHATGPT_CONNECTOR_LIVE_VALIDATION_STATUS` | PENDING_OWNER_VALIDATION |
| `FINANCIAL_EQUIVALENCE_STATUS` | PASS |
| `ROLLBACK_TEST_STATUS` | PASS |
| `RASPBERRY_PI_4_NATIVE_STATUS` | PENDING_OWNER_VALIDATION |
| `REAL_DATA_VALIDATION_STATUS` | PENDING_OWNER_VALIDATION |
| `FASE_3_3_STATUS` | PARTIAL |
| `FASE_3_3_1_BACKLOG_PRESERVED` | PASS |
| `SANKEY_BACKLOG_PRESERVED` | PASS |
| `DEFAULT_VIEW_PRESERVED` | PASS |
| `PRODUCTION_MODIFIED` | false |
| `DEPLOYMENT_EXECUTED` | false |
| `RELEASE_VERSION` | `0.1.46-open-finance.1` |
| `RELEASE_COMMIT` | `a92aff2d56bd08f672380f41641255e46734b1f3` |
| `DISTRIBUTION_COMMIT` | `96998e1cf2c64f9bbe22476cae519b28df8a6cf0` · merge de distribuição |
| `RELEASE_TAG` | `v0.1.46-open-finance.1` |
| `RELEASE_URL` | [Finance V17 0.1.46](https://github.com/ildegardes/finance-v2-ha/releases/tag/v0.1.46-open-finance.1) |
| `NEXT_PHASE_RECOMMENDATION` | O proprietário faz backup, atualiza o app existente e inicia a homologação em leitura. A evolução do backlog depende de autorização posterior. |
