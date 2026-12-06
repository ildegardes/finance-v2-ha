# Finance V17 · Homologação e restauração da Fase 3.6

| Identificação | Valor |
| --- | --- |
| Baseline público | `0.1.50-open-finance.1`, commit `2ba77fe15ccfe1fe47a38ce17f83e76bd1a4788c` |
| Versão avaliada | `0.1.51-open-finance.1` |
| Branch isolada | `codex/finance-v17-fase-3-6` |
| Implementação | `de7cd95ef3078d560a117449575e9cb75d2e665e` |
| Contratos e testes adicionais | `5360f9705860d8a76acd6ebf5cb5187bb6aa3c39` |
| Revisão da aplicação | `9bf0a9cece82116c747d54318601484870ae0cff` |
| Revisão qualificada em CI | `fe4e64736803a2a17014f9e741cbaeafc7ca86c8` |
| Schema | 22 nas duas versões |
| Canal regular | Publicação regular autorizada pelo titular. A instalação permanece manual. |

A carga sintética usa SQLite e serviços descartáveis. Os testes de pacote Linux usam contêiner sem rede. Os cenários locais de restauração usam volumes descartáveis, sem portas publicadas, sem rede e sem integrações reais. Nenhuma leitura ou gravação operacional está incluída nesta qualificação.

## Procedimento de atualização e backup

1. Registre a versão em execução, schema, saúde, ferramentas e totais ajustados por período e moeda. Anote a identidade da imagem anterior. Suspenda o agendamento e pare o add-on para obter um ponto de restauração coerente.
2. Use backup consistente de SQLite e preserve também opções, registro de conexões, chave privada do keyring e seus modos de acesso. Inclua os artefatos no mesmo ponto de restauração. Confira a existência do backup e sua restauração em ambiente isolado antes de atualizar.
3. Instale somente a origem autorizada. Verifique versão real, schema 22, logs, saúde, contagens das categorias, regras, conciliações, classificações protegidas e resultados por moeda. Compare classificações e vínculos existentes com o inventário controlado.
4. Rode prévias equivalentes de estorno, cartão externo, crédito parcial, edição de compra recorrente e manual/importado. Confira projeção ajustada em janelas de 1, 12 e 36 meses. Registre latência e memória na plataforma física. Obtenha autorização específica para cada confirmação operacional planejada.

## Procedimento de rollback

1. Pare a versão avaliada e mantenha cópia separada do estado posterior. Registre alterações que ocorreram na janela para decidir com o titular como tratá-las.
2. Volte à imagem `0.1.50-open-finance.1` e restaure em conjunto o banco do ponto de atualização, opções, registro e keyring correspondente. Confira as permissões da chave.
3. Verifique integridade SQLite, FKs, inicialização, capacidade de descriptografar credenciais, saúde, totais e trilha prévia. Retome o coletor e scheduler somente dentro da janela autorizada.
4. Apesar do schema 22 comum, vínculos criados com `EXTERNAL_STATEMENT` usam uma semântica nova. Se houve gravação após atualização, separe-a do rollback e revise a reconciliação antes de reaplicá-la.

## Restrições operacionais

A instalação e a homologação operacional são realizadas em janela controlada pelo titular. Os relatórios reais e os backups contêm material privado. Preserve as evidências operacionais fora do repositório. Para iniciar a Fase 4, use também a [matriz de preparação](FINANCE_V17_FASE_4_READINESS.md).

## Evidência de backup, atualização e rollback

AMD64 nativo em Docker e ARM64 emulado passaram com a sequência `22 → 22 → 22`. A migração reaplicada retornou lista vazia. Os ensaios usaram as imagens finais listadas abaixo. As duas execuções preservaram as 83 tabelas verificadas, a lista e os hashes das migrações e o conteúdo auditado. O cenário inclui dois arranques da versão avaliada, restauração com a imagem anterior, checagens SQLite e de FKs, opções, registro e descriptografia de credencial sintética. As consultas REST e MCP preservaram o conteúdo comparável da projeção e o acesso OAuth legado. A versão e o identificador do snapshot evoluíram na atualização. A restauração reproduziu também o snapshot da versão anterior.

## Builds locais

| Plataforma | Identificador local do build `0.1.51-open-finance.1` |
| --- | --- |
| Linux AMD64 | `sha256:b15102de4f9051505978e9d1956d66bf9c6d5ac040494148f7381906ee78ace9` |
| Linux ARM64 | `sha256:6e409b068be96f2999a4b8a45bceab53c17187e52c12bd4b768005fce8d283b9` |

Os builds também foram exercitados em runners Linux das duas arquiteturas. As imagens locais são evidência da qualificação. A publicação regular reutiliza os arquivos já qualificados.

## Cobertura da regressão

A regressão Windows concluiu 493 PASS, 0 FAIL e 4 SKIP em 52 suítes. Os quatro SKIP são testes que exigem permissões POSIX de arquivo e de symlink para o keyring. A execução usa processos separados para as suítes que instalam ganchos globais de auditoria e inclui o diretório `tests/auto_sync` no caminho de importação.

1. `test_insecure_file_or_symlink_fails_closed`
2. `test_missing_key_with_encrypted_credentials_never_creates_replacement`
3. `test_opt_in_owner_permissions_and_idempotent_restarts`
4. `test_sqlite_snapshot_and_matching_private_key_restore_credentials`

Os testes de navegador têm suas próprias dependências. Os pacotes Linux são exercitados com nove módulos de navegador separados da regressão em contêiner. A execução Windows inclui esses módulos. O job Linux AMD64 de origem também roda cenários de navegador em WSGI.

Em Linux AMD64 nativo, o pacote registrou 485 PASS, 0 FAIL e 0 SKIP entre os testes Python executados. Sete suítes WSGI de navegador e os cenários JavaScript passaram em job separado. Em Linux ARM64 nativo, o pacote registrou 485 PASS, 0 FAIL e 0 SKIP entre os testes Python executados. Os nove módulos WSGI de navegador ficaram fora do contêiner do add-on e não houve navegador ARM64 físico nesta qualificação. O teste sintético de estresse de concorrência do SQLite passou em 100 de 100 iterações. [Evidência de CI](https://github.com/ildegardes/finance-v2-ha/actions/runs/47695425423)

## Parecer por gate

| Gate | Decisão | Evidência |
| --- | --- | --- |
| 1 · Diagnóstico | GO | Referência verificada, matriz de requisitos, reprodução sintética e causas identificadas. |
| 2 · Integridade | GO em ambiente isolado | A prévia bloqueia divergência sem evidência, mantém os vínculos válidos, identifica os 52 vínculos da fixture paginada e preserva a paridade REST/MCP. O contrato de exclusão mantém o marcador auditável `DELETED` da migration 005. |
| 3 · Regressão e segurança | GO em ambiente isolado | Regressões, autorização, isolamento, replay, atomicidade e reversão validados. |
| 4 · Candidata | GO para distribuição dos artefatos qualificados | Builds e rollback aprovados. A comparação ARM64 nativa da revisão final resolveu o critério de desempenho da qualificação. As pendências de cobertura P1/P2 estão na matriz. |
| 5 · Homologação operacional | Pendente | Instalação no Supervisor e validação no Raspberry Pi físico. |
| 6 · Fase 4 | NO-GO | Depende da aprovação operacional e da confirmação de integridade sobre os recortes reais. |

A publicação foi autorizada para o canal regular. O Supervisor usa o índice AMD64/ARM64 do GHCR e reserva a instalação ao titular. Use os arquivos `tar.gz` e `SHA256SUMS` para verificar os mesmos artefatos de origem. Consulte o [procedimento de atualização e rollback](FINANCE_V17_FASE_3_6_ATUALIZACAO_ROLLBACK.md). O Gate 5 permanece pendente dos testes físicos.
