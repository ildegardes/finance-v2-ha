# Finance V17 — Publicação da Fase 3.2

## Versão distribuída

A versão `0.1.45-open-finance.1`, schema 18, foi disponibilizada no canal regular do repositório `ildegardes/finance-v2-ha`. A distribuição usa `master`, com o merge de código `5469a719d71a40f711826e2623f29707c2886a26` e este relatório em revisão documental posterior. A tag `v0.1.45-open-finance.1` continua apontando para a candidata homologada `f54f1b75548e6328daba1d8b58daafe626738710`. A árvore `finance-v17` e o `repository.yaml` da distribuição coincidem com a tag. O manifesto de artefatos registra o build da candidata. Os arquivos e seus checksums foram conservados na promoção. [Release regular 0.1.45](https://github.com/ildegardes/finance-v2-ha/releases/tag/v0.1.45-open-finance.1).

| Item | Origem | Atualização |
| --- | --- | --- |
| Versão | 0.1.43-open-finance.1 | 0.1.45-open-finance.1 |
| Schema | 16 | 18 |
| App no Supervisor | `8327184f_finance_v17` | `8327184f_finance_v17` |
| Repositório e diretório | `ildegardes/finance-v2-ha`, `finance-v17` | Mesma identidade |
| Porta externa | 8766 | 8766 |
| Dados persistentes no contêiner | `/data` | `/data` |
| Arquiteturas declaradas | ARM64 e AMD64 | ARM64 e AMD64 |

O teste reproduziu `8327184f` a partir da URL do repositório e conferiu a versão em `finance-v17/config.yaml`. O manifesto mantém configurações, esquema de opções, portas e mapeamentos. O app é compilado pelo Supervisor com o Dockerfile publicado, pois o manifesto usa build local. O tar ARM64 da release serve como artefato verificável, assim como o pacote fonte e o benchmark. A atualização deve aparecer no app existente quando o catálogo do Supervisor for atualizado. A observação no aparelho do proprietário faz parte da próxima etapa. [Identidade, build e atualização de apps](https://contributors.home-assistant.io/apps/how-apps-work/).

## Homologação nativa fornecida pelo proprietário

- Raspberry Pi 4 com Home Assistant OS e arquitetura aarch64 nativa. O benchmark sintético registrou **34/34 testes funcionais e 253/280 consultas concluídas**, incluindo **40/40** nos modos `cards` e `facts`.
- Os 27 timeouts incluíram 26 em 36.072 registros e um no cenário anual de alta densidade sob concorrência. O pico de RSS foi de 296,1 MiB. O proprietário reportou desempenho isolado equivalente ao da versão anterior.
- A candidata local `local_finance_v17` iniciou na porta externa 18766. Em base vazia, aplicou as migrations 001 a 018, iniciou o scheduler e serviu HTTP com autenticação funcional. Dashboard, Open Finance e projeção ajustada responderam HTTP 200. Os módulos JavaScript dos cards carregaram.
- O proprietário autorizou a atualização controlada e reservou a validação visual com movimentações e a homologação financeira com seu histórico para depois da atualização. O ensaio nativo do benchmark é distinto da execução de upgrade sintético abaixo.

## Atualização e reversão sintéticas

| Verificação | Resultado |
| --- | --- |
| Artefatos | Imagens publicadas 0.1.43 e 0.1.45 em ARM64 conferidas pelos manifests e hashes. Imagens 0.1.45 ARM64 e AMD64 com dependências válidas. Checksums dos nove assets das duas releases verificados |
| Upgrade direto | A imagem 0.1.43 criou e iniciou a base schema 16. A 0.1.45 iniciou sobre o mesmo volume e aplicou 017 e 018 nesta ordem |
| Integridade | `integrity_check=ok` e zero violações de chave estrangeira na origem, após upgrade e após restauração |
| Preservação | Inventário das 25 tabelas de origem comparadas. Linhas e valores existentes preservados, inclusive despesas, receitas, recebimentos, recorrências, parcelamentos, contas, categorias, cartão, fatura, observações importadas, conexões, preferências e decisões de classificação |
| Configuração e credenciais | Opções e chave do volume, configuração normalizada de conexões e armazenamento criptografado preservados. Credencial gerenciada sintética descriptografada com a mesma chave antes e depois. Ensaio sem rede |
| API e MCP | Dashboard e Open Finance autenticados, projeção ajustada e módulo dos cards acessíveis na nova versão. Mesma lista de ferramentas MCP e mesmos totais de `finance_get_summary`. Seis verificações MCP e vinte de configuração e compatibilidade aprovadas |
| Reinicialização e idempotência | Duas inicializações bem-sucedidas de 0.1.45. A reaplicação das migrations não registrou operações |
| Rollback | 0.1.43 rejeitou o banco já migrado. A imagem 0.1.43 voltou a iniciar com backup schema 16, opções e chave restaurados num volume separado. Dados, leituras HTTP e MCP voltaram à referência de origem |

O teste utilizou contêineres ARM64 emulados, sem rede e sem portas publicadas, em volumes descartáveis. A comparação preservou as colunas anteriores na tabela de eventos de classificação, que ganhou a coluna aditiva em 017. A visão bancária existente e o comportamento padrão da aplicação foram conferidos na regressão da candidata. A política de ativação das regras Itaú segue por confirmação explícita e sem aplicação retroativa no startup.

Para reproduzir, carregue os artefatos ARM64 de ambas as releases com os respectivos checksums e execute `python tests/promotion32/validate_container_upgrade.py <novo-diretorio-de-evidencias>` em Docker Linux com emulação ARM64 quando necessária. [Resultado do upgrade, reinício e rollback](open-finance/fase-3-2-publicacao-evidencias/upgrade-results.json).

## Roteiro para o proprietário no Home Assistant OS

### Backup e atualização controlada

1. No app instalado `8327184f_finance_v17`, confirme a versão 0.1.43, a porta 8766 e a identidade do repositório. Confira que a atualização automática está desligada para controlar o momento da migração.
2. Pare o Finance V17 pela tela do app e aguarde a parada. Em **Configurações → Sistema → Backups**, crie um backup manual parcial que inclua o **Finance V17 da instalação principal**. Nomeie com versão, schema anterior e data. Confirme que o backup concluiu e guarde uma cópia em local seguro, com a chave do backup. O par de retorno inclui o banco e suas opções, o chaveiro do app quando utilizado e a imagem 0.1.43. Guarde também a fonte, imagem ARM64 e checksums da versão anterior. [Backup de apps e restauração no HAOS](https://www.home-assistant.io/common-tasks/general/backups/) · [Artefatos 0.1.43](https://github.com/ildegardes/finance-v2-ha/releases/tag/v0.1.43-open-finance.1).
3. Atualize o catálogo ou verifique se há atualizações no Supervisor. Selecione **Atualizar** na entrada existente do Finance V17 quando ela anunciar 0.1.45. Preserve o mesmo repositório, o slug, a porta e as opções. Use também o backup pré-atualização oferecido pelo Supervisor, se disponível. Autorize o build, aguarde a conclusão e inicie o app se estiver parado.
4. Confirme que a versão ativa é 0.1.45. Nos logs, confira a passagem das migrations 017 e 018 e a inicialização do servidor e do scheduler. Em um reinício subsequente, confira que o schema permanece atual e a aplicação volta a responder. A migração do volume é feita pelo startup da própria imagem.

### Checklist após a atualização

Comece com leituras. Deixe alterações em lote, ativação de regras e aplicações retroativas para depois de conferir os resultados.

- Confirme login, dashboard inicial, extratos, saldos, despesas, receitas, recorrências, parcelamentos, cartões e faturas.
- Compare conexões, preferências de sincronização, estado das integrações e os resultados do MCP com a referência anterior.
- Abra a visão ajustada explicitamente. Compare **De onde veio**, **Para onde foi**, categorias, subcategorias, origens, ignoradas, pendências e cobertura. Observe a Central de Classificação e, se necessário, simule uma alteração sem confirmar. Confirme o estado das regras.
- Meça consultas mensais e anuais com o histórico real e registre recorte, conclusão e tempo de resposta. Preserve os dados localmente. Identifique se o prazo foi atingido apenas em consultas densas ou se afeta a navegação normal.

### Critérios para parar e restaurar

Pare a homologação se houver falha de migração, erro de integridade, reinícios em sequência, perda de acesso, falha na leitura das credenciais ou divergência inesperada nos registros, saldos ou contratos MCP. Um timeout em histórico extenso é uma limitação conhecida. Reduza o recorte e registre o ocorrido antes de decidir se o uso é aceitável.

Para rollback, pare a candidata e restaure pelo Supervisor o **backup anterior selecionando somente o app Finance V17**. Verifique que a imagem restaurada é 0.1.43 e que o banco correspondente é schema 16, com opções e chave do mesmo backup. Se a restauração não recuperar o par, mantenha o app parado e preserve os backups e artefatos antes de repetir. O código 0.1.43 não deve receber um banco schema 18. Depois de iniciar a versão anterior, verifique logs, login, dashboard, extrato, integrações e MCP. O teste de rollback foi feito no ambiente sintético de contêineres. A restauração pela interface do Supervisor no equipamento fica com o proprietário. [Restauração parcial no HAOS](https://www.home-assistant.io/common-tasks/general/backups/#to-restore-a-backup-on-your-current-system).

## Limitações e decisão

O extremo de 36.072 registros permanece sujeito a timeout. Consultas anuais densas concorrentes têm margem menor e o orçamento nominal pode ser excedido até o próximo ponto de verificação. A versão preserva o orçamento e a arquitetura da candidata. A validação visual e financeira com dados reais permanece pendente. A Fase 4 permanece condicionada à homologação e à autorização explícita do proprietário.
