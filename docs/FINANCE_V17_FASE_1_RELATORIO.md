# Finance V17 — Relatório técnico da Fase 1

3 de dezembro de 2026

## Entrega e base

A Fase 1 implementa o contrato versionado de classificação, a participação independente da natureza, a evolução das regras e a edição individual e em lote na Central. O impacto direto da classificação fica disponível antes de escrever decisões retroativas. A projeção financeira ajustada, a apropriação de cartão e a conciliação pertencem à Fase 2. O cálculo e os contratos dos indicadores existentes permanecem com suas bases legadas.

| Item | Referência |
| --- | --- |
| Repositório | `ildegardes/finance-v2-ha` |
| Checkout isolado | `G:\Codex\FinanceV17-Fase1`, branch `codex/finance-v17-fase-1` |
| Base aprovada | `6a23a1e5fa3de8740a2df30d76e12be786a3e903`, aplicação 0.1.43-open-finance.1 e schema 16 |
| Comparação remota inicial | `refs/heads/master` no mesmo commit. Checkout limpo antes da edição. Busca sem `AGENTS.md` aplicável |
| Implementação | `e9f1141a0fb1b19db5326033f52306fb183151b4` e `25f93255d4c2a6a381e0d6de19734e856ece9e18` |
| Relatório e capturas | Commit seguinte da mesma branch, listado por `git log --oneline 6a23a1e..HEAD` |
| Schema candidato | 17, migration aditiva. A identificação da versão e os manifests publicados permanecem na versão de referência |

O checkout original em `G:\Codex\Finance_V2` ficou intacto. Todo SQLite usado nos testes foi gerado por fixtures. Os commits são locais. O manifesto auditado descreve um artefato da versão de referência e não estabelece a versão instalada no Home Assistant.

## Contrato da classificação

O resultado legado `items[].classification` segue disponível. A consulta analítica adiciona `items[].classification_contract` com `version: 2`. O classificador usa os mesmos resultados legados, regras, eventos e view `of_classification_current`. A classificação continua separada do payload original e do diário oficial.

| Campo | Semântica |
| --- | --- |
| `identity` | `connection_id`, `account_id`, `transaction_id`, `resource=transactions`. Idêntica à chave usada para gravar e auditar escolhas. IDs de conta e transação têm validade dentro da conexão |
| `source`, `institution`, `connector_id`, `product` | Provedor, referência da observação quando disponível, chave da categoria bancária, rótulo exibido, identificador do conector comprovado e tipo de produto |
| `direction`, `date`, `currency`, `amount`, `status` | Dados de escopo e da apropriação futura. O valor é decimal em texto ou `null`. A descrição e a categoria originais continuam na linha analítica e no extrato |
| `nature`, `legacy_nature`, `category`, `subcategory`, IDs e `asset` | Natureza financeira canônica e codificação histórica, categoria e subcategoria legadas, IDs explícitos quando vinculados, ticker opcional |
| `participation`, `included`, `exclusion_reason` | Política selecionada, participação resolvida para a classificação e motivo. Participação por si só não determina elegibilidade da movimentação |
| `state`, `eligible_event` | `CLASSIFIED`, `PENDING` ou `QUALITY`. Elegibilidade exige status efetivado e direção, valor, moeda e data conhecidos. Uma linha elegível e pendente fica em Entradas ou Saídas a classificar na futura projeção |
| `origin`, `review`, `rule_id`, `rule_revision`, `event`, `evidence`, `note` | Origem, revisão, vínculo da regra, evento vigente, evidência disponível e observação. Os eventos carregam os snapshots anterior e posterior |

**Participação.** `DEFAULT` resolve a política da natureza. Aplicações e resgates automáticos identificados e transferências próprias usam exclusão padrão. `INCLUDE` e `EXCLUDE` são decisões explícitas e `EXCLUDE` exige motivo. Marcar `INCLUDE` remove a exclusão direta; voltar a `DEFAULT` restaura a política da natureza. O rótulo da instituição isoladamente não valida uma decisão nativa no contrato v2. Esse caso fica pendente para revisão, com as informações legadas ainda consultáveis. A inclusão de uma liquidação por fatura depende da evidência de conciliação da Fase 2.

**Naturezas.** `INCOME` e `SALARY` representam receitas. `INVESTMENT_INCOME` representa proventos. `EXPENSE` representa consumo e `APPLICATION` aporte. `REDEMPTION` cobre resgate ou venda quando confirmado, e `CAPITAL_RETURN` devolução de capital. `OWN_TRANSFER` e `CARD_PAYMENT` representam transferência própria e liquidação de fatura. `ADJUSTMENT` representa ajuste e `UNKNOWN` pendência. Foram adicionadas `AUTOMATIC_APPLICATION` e `AUTOMATIC_REDEMPTION`. Os resultados legados com `investment=Aplic Aut Mais` mapeiam essas duas naturezas no contrato v2 sem regravar o histórico.

**Categorias.** Uma escolha pode manter rótulo textual ou usar ID do catálogo oficial compartilhado com receitas e despesas. A subcategoria tem identidade estável subordinada à categoria oficial. A gravação valida a relação pai–filho e conserva o rótulo no snapshot. A interface permite criar subcategorias sob categorias ativas e representar categorias históricas. Casos textuais antigos continuam disponíveis e não recebem um ID por semelhança de nome. A categoria bancária de origem é um campo separado.

## Identidade, precedência e regras

Regras personalizadas usam conexão, conta opcional e produto. O contrato consulta a observação de Item da própria conexão e exige que ela seja única, com ID de Item e conector válidos. A regra nova registra a vinculação local quando disponível. Uma condição de conector exige também a evidência do Item correspondente. Reconexão sem prova da mesma associação não transfere a regra ou uma decisão manual para outra conta. O reconhecimento legado permanece acessível; as sementes requerem evidência do provedor, e mudar só o nome exibido não invalida essa evidência.

A decisão persistida vem antes das inferências. Uma edição parcial materializa a classificação efetiva vigente com as alterações solicitadas e protege o resultado completo, inclusive os atributos preservados. As regras prospectivas avaliam a revisão aplicável à primeira coleta da identidade. Maior prioridade vence; empate com ações diferentes fica em conflito. A regra nativa é avaliada como fallback. Os defaults resolvem participação depois da escolha. A desativação cria uma revisão para a aplicação futura. Arquivar mantém a definição e o histórico consultáveis e impede novas edições da regra arquivada. Reverter classificações já produzidas é uma ação do histórico do lote.

Os modos original exato, exato normalizado, contém expressão, prefixo e todos os termos continuam suportados. Sufixo delimitado foi adicionado. Valor mínimo/máximo exige moeda explícita e compara a magnitude decimal. A condição de contraparte exige coincidência exata normalizada com a evidência disponível. O contrato atual de coleta descarta nomes de pagador e recebedor, portanto essas regras normalmente ficam sem correspondência. A ampliação dos campos de origem depende de autorização e revisão de privacidade. **Regex configurável foi adiada** porque o matcher atual não consegue garantir um limite previsível para padrões livres sobre o histórico. As expressões nativas continuam sendo padrões fixos do código.

### Sementes Itaú

O proprietário pode preparar oito regras editáveis para uma conexão Itaú comprovada, sem criar duplicatas ao repetir a preparação. Elas nascem desativadas e com aplicação prospectiva desligada, admitem prévia e precisam de habilitação e confirmação explícitas para aplicação histórica. A identidade do conector e a direção são condições independentes.

| Descrição | Direção | Decisão inicial |
| --- | --- | --- |
| COR ITAUCOR COMPRA TD | Saída | Aportes / Tesouro Direto, incluir |
| COR ITAUCOR LIQUIDACAO | Saída | Aportes / Renda variável, sugerida, incluir após validação do padrão |
| COR OPERACOES B3 | Saída | Aportes / Renda variável, sugerida, incluir após validação do padrão |
| APL APLIC AUT MAIS | Saída | Aplicação automática, ignorar com motivo |
| RES APLIC AUT MAIS | Entrada | Resgate automático, ignorar com motivo |
| COR RENDIMENTO | Entrada | Proventos / Rendimentos, incluir |
| COR DIVIDENDOS | Entrada | Proventos / Dividendos, incluir |
| COR JSCP | Entrada | Proventos / JCP, incluir |

Os prefixos opcionais são avaliados sobre `descriptionRaw`, com fallback para `description`; o rótulo visual Entrada ou Saída não compõe a condição. Os dois padrões de renda variável não imputam subtipo nem ticker. A extração nativa de proventos permanece. Uma regra pode optar por extração dinâmica de um único ticker distinto da descrição ou por um ticker fixo informado conscientemente. O editor remove o ticker individual ao iniciar uma regra a partir de uma transação.

## Operações de proprietário e Central

Os endpoints estão sob `/api/v2/open-finance/classification/`. A sessão do proprietário, autorização de rota e proteções de CSRF continuam aplicáveis. Em particular, os endpoints novos não herdam acesso das ferramentas OAuth/MCP.

| Endpoint | Contrato |
| --- | --- |
| `GET catalog` | Regras, naturezas, categorias oficiais com IDs, subcategorias e conexões aptas a preparar sementes |
| `POST manual` | Identidade, revisão esperada `event` e decisão. `partial: true` preserva os atributos do snapshot vigente e protege a revisão |
| `POST rule` | Contrato existente de regra/revisão. Adições em condições e ação, e `archived: true` para arquivamento de uma revisão desativada |
| `POST preview`, `POST apply` | Regra, revisão e intervalo. A prévia aceita moeda específica ou `ALL` e agrupa sem converter. Digest e confirmação explícita são obrigatórios para aplicar |
| `POST batch-preview`, `POST batch-apply` | Até 100 identidades distintas com suas revisões e uma decisão manual parcial. Prévia e apply usam a mesma seleção. A aplicação rejeita revisão ou digest obsoletos, persiste atomicamente e faz replay idempotente |
| `GET audit`, `POST undo` | Auditoria de revisões, eventos e lotes. Undo explícito restaura o snapshot anterior somente quando o evento do lote permanece vigente. Conflitos e reversões anteriores são contabilizados separadamente |
| `POST seed` | Prepara as oito regras desativadas da conexão informada, se comprovada como Itaú |
| `POST subcategory` | Cria ou retorna subcategoria pelo nome normalizado em uma categoria pai ativa |

A prévia retorna estados de proteção manual, conflitos, classificações anterior e proposta, razões de exclusão e grupos com valores por conta, direção e moeda. `impact.basis=DIRECT_CLASSIFICATION` sinaliza a medição direta. Grupos mantêm contagens de valores indisponíveis e totais nulos quando não há valor conhecido. A Central usa o mesmo editor para entrada e saída, filtros de participação, estado, conta, período, natureza, categoria/subcategoria, regra e ativo, seleção explícita e atualização após aplicar ou desfazer. A consulta de qualidade pode mostrar linhas sem data atribuível no recorte, identificadas como qualidade. Valores do preview recebem a máscara de privacidade existente.

### Capturas sintéticas

- [Central e filtros](open-finance/fase-1-capturas/central-de-classificacao.png)
- [Editor individual](open-finance/fase-1-capturas/editor-de-movimentacao.png)
- [Prévia retroativa](open-finance/fase-1-capturas/simulacao-retroativa.png)
- [Prévia da seleção manual em lote](open-finance/fase-1-capturas/fase-1-previa-do-lote.png)
- [Consulta de movimentos ignorados](open-finance/fase-1-capturas/fase-1-consulta-de-ignoradas.png)

## Migração e rollback

A migration 017 cria `of_finance_subcategories` e `of_classification_manual_batches`, relaciona a seleção manual com `of_classification_events.manual_batch_id` e indexa o histórico da seleção. As migrations 001 a 016 conservam seus hashes. A checagem de recuperação aceita o schema candidato apenas se as estruturas adicionais corresponderem à DDL qualificada. A instalação vazia, a migração da 16 e os caminhos históricos executados pelas fixtures preservaram as entidades anteriores. Os testes verificaram `integrity_check`, `foreign_key_check`, preservação de payloads, categorias históricas, saldos observados e repetição idempotente da migration.

Antes de qualquer implantação futura, guardar um backup SQLite quiescente ou por backup online e ensaiar a restauração do par **backup schema 16 + artefato 0.1.43**. Verificar hashes/histórico de migrations e integridade e conferir contagens, saldos observados e estado das classificações em cópia. O binário de schema 16 rejeita a base 17. Registrar as alterações posteriores ao corte para decidir sobre recuperação antes de restaurar uma imagem anterior. A reversão de um lote usa `undo` e não exige restaurar o SQLite.

## Validação

| Verificação | Resultado |
| --- | --- |
| Baseline da Fase 0 | 370 testes Python passaram no Windows, quatro foram omitidos por keyring POSIX, oito scripts de navegador e 100 iterações de estresse passaram. Dois asserts históricos de versão MCP falharam |
| Fase 1, suíte Python no Windows | **382 casos em 38 módulos, 378 aprovados, quatro omitidos no Windows, nenhuma falha na passagem integral**. Inclui oito testes novos do contrato e migração. Após o ajuste final de vinculação e UI, 51 verificações de classificação e analytics e a jornada do navegador foram repetidas com sucesso |
| Linux ARM64 | **12 testes aprovados** em contêiner descartável, sem rede, usando o runtime 0.1.43 com fonte e migrations candidatas montadas em leitura. Inclui os quatro de keyring omitidos no Windows e oito do contrato/migração |
| Artefato 0.1.43 sem alterações da Fase 1 | Em cópias sintéticas descartáveis, aceitou o schema 16 e rejeitou o schema 17. Confirma a dependência entre restauração e versão do binário |
| Navegador | Oito scripts JavaScript de regressão passaram. A jornada integrada da Central passou com SQLite e WSGI sintéticos, inclusive seleção, prévia, exclusão, consulta de ignoradas, reversão, privacidade e prevenção de copiar ticker. Essa jornada está incluída na suíte Python |
| Concorrência C6R | **100 de 100 iterações** passaram. Foram exercitados importação concorrente, reexecução e integridade |
| MCP | **6 de 6 testes** do runner passaram, incluindo os asserts de versão corrigidos |
| Falhas durante a implementação | Expectativas do schema antigo, guardas de recuperação e uma espera do seletor no navegador falharam em rodadas intermediárias. Os módulos afetados foram reexecutados com sucesso. Nenhuma falha remanescente foi observada nas verificações executadas |

Método reprodutível no Windows: executar cada `tests/test_*.py` e `tests/auto_sync/test_*.py` em processo separado, com `PYTHONPATH=finance-v17/src;tests`, fixtures descartáveis, referência de schema 10 do commit `62fb50e` para o Gate B e Playwright 1.56.1 com navegador local. A separação é necessária porque a suíte de coleta automática instala um audit hook global que bloqueia SQLite fora da própria pasta de fixtures. A campanha C6R usa `python tests/c6r_stress_campaign.py --iterations 100`. O runner MCP usa `python tests/release_mcp.py`.

### Resultado por módulo

| Módulo | Casos | Resultado |
| --- | ---: | --- |
| `test_addon_config_integration` | 8 | Aprovado |
| `test_c6r_stress_instrumentation` | 1 | Aprovado |
| `test_cancellation` | 12 | Aprovado |
| `test_consent_presentation` | 13 | Aprovado |
| `test_d08_auth` | 8 | Aprovado |
| `test_diagnostics` | 30 | Aprovado |
| `test_full_coverage` | 21 | Aprovado |
| `test_gate_b` | 18 | Aprovado |
| `test_gate_c1` | 14 | Aprovado |
| `test_gate_c6r` | 8 | Aprovado |
| `test_open_finance_034` | 5 | Aprovado |
| `test_open_finance_035` | 10 | Aprovado |
| `test_open_finance_038_ui` | 4 | Aprovado |
| `test_open_finance_038` | 8 | Aprovado |
| `test_open_finance_039` | 9 | Aprovado |
| `test_open_finance_040` | 5 | Aprovado |
| `test_open_finance_041_ui` | 1 | Aprovado |
| `test_open_finance_041` | 4 | Aprovado |
| `test_open_finance_042_ui` | 1 | Aprovado |
| `test_open_finance_042` | 4 | Aprovado |
| `test_open_finance_analytics` | 35 | Aprovado |
| `test_open_finance_classification_contract` | 8 | Aprovado |
| `test_open_finance_classification_ui` | 1 | Aprovado |
| `test_open_finance_classification` | 8 | Aprovado |
| `test_open_finance_integrated_ui` | 1 | Aprovado |
| `test_open_finance_registry_admin` | 17 | Aprovado |
| `test_output_privacy` | 6 | Aprovado |
| `test_personal_proxy` | 22 | Aprovado |
| `test_pluggy_credential_protection` | 7 | Aprovado |
| `test_pluggy_keyring` | 4 | Omitidos no Windows, aprovados no Linux |
| `test_private_registry_tls` | 1 | Aprovado |
| `test_release_policy` | 10 | Aprovado |
| `test_santander_binding_recovery` | 38 | Aprovado |
| `test_snaptrade_036_ui` | 1 | Aprovado |
| `test_snaptrade_036` | 14 | Aprovado |
| `test_snaptrade_037_ui` | 1 | Aprovado |
| `test_snaptrade_037` | 6 | Aprovado |
| `test_sqlite_validation` | 18 | Aprovado |

As duas falhas de versão do runner MCP histórico vinham dos asserts fixados em 0.1.27. O runner agora valida a versão declarada no manifest contra a do módulo e a resposta HTTP, mantendo as verificações da inicialização JSON/SSE, ferramentas e autorização. A Fase 1 não altera a semântica de `finance_get_summary`, as ferramentas, os escopos ou a autenticação OAuth. A validação do empacotamento se baseia nos testes de configuração e no runtime Linux ARM64 existente com fonte e migrations candidatas montadas em modo leitura. Uma nova imagem de distribuição não foi construída.

## Inventário de arquivos

- `finance-v17/migrations/017_open_finance_classification_contract.sql`
- `finance-v17/src/finance_v2/migrations.py`
- `finance-v17/src/finance_v2/open_finance_analytics.py`
- `finance-v17/src/finance_v2/open_finance_classification.py`
- `finance-v17/src/finance_v2/open_finance_classification_admin.py`
- `finance-v17/src/finance_v2/open_finance_http.py`
- `finance-v17/src/finance_v2/open_finance_insights.py`
- `finance-v17/src/finance_v2/open_finance_recovery_checks.py`
- `finance-v17/src/finance_v2/web/open-finance-classification-ui.js`
- `finance-v17/src/finance_v2/web/open-finance-flow.js`
- `tests/auto_sync/test_sqlite_validation.py`
- `tests/open_finance_classification_ui.cjs`
- `tests/release_mcp.py`
- `tests/test_full_coverage.py`
- `tests/test_gate_b.py`
- `tests/test_gate_c1.py`
- `tests/test_open_finance_classification_contract.py`
- `tests/test_open_finance_classification_ui.py`
- `tests/test_santander_binding_recovery.py`
- `tests/test_snaptrade_036.py`
- `docs/FINANCE_V17_FASE_1_RELATORIO.md`
- Cinco PNGs em `docs/open-finance/fase-1-capturas/`.

## Integração com a Fase 2 e decisão

A futura projeção deve ler a classificação sob o mesmo snapshot das observações, vínculos e faturas. Verificar `eligible_event` antes de apropriar um registro, aplicar participação e agrupar estados pendentes elegíveis por direção, sem promovê-los a receita, consumo ou aporte. Dados insuficientes ficam no inventário de qualidade. Usar IDs de categoria e subcategoria quando presentes e manter rótulo histórico para compatibilidade. O impacto direto do preview fornece identidades e estados anterior/proposto para a revisão futura com a projeção canônica. Comparações, cards e Sankey dependerão dessa fonte.

- Transferência própria comprovada fica fora do ajustado inclusive quando o filtro seleciona apenas uma conta. Valor semelhante por si só é insuficiente.
- Uma conciliação confirmada mantém registros originais, ajustes manuais e eventos do diário oficial. A futura projeção conta um fato e oferece vínculo reversível.
- Compras e parcelas de cartão usam vencimento de fatura. Cobertura parcial exige residual elegível que cede lugar aos itens detalhados. Pagamentos bancários ficam auditáveis e o principal refinanciado já apropriado não entra duas vezes.
- O produto de indicadores será unificado na projeção comum. Os dois cards usam a Central, e De onde veio funciona independentemente do Sankey. Uma eventual exposição ao plugin deve ser explícita e aprovada.

**Recomendação — GO para revisão e, depois de autorização explícita, início da Fase 2 sobre esta branch.** Regex livre e contraparte sem evidência ficam documentadas. O recorte histórico real, a consolidação, a reconciliação de cartões, a cobertura residual e a homologação do artefato em instalação representativa continuam pendentes. O trabalho desta etapa termina com os commits locais e as evidências sintéticas.
