# Finance V17 · Correções da Fase 3.3

## Versão e distribuição

`0.1.47-open-finance.1`, schema 20, sucede `0.1.46-open-finance.1`, schema 19. A distribuição usa `master`, com a mesma identidade do app `8327184f_finance_v17`, o slug `finance_v17`, a porta 8766 e o diretório `/data`. O commit funcional está na tag `v0.1.47-open-finance.1` e no manifesto da release. A entrega conserva os 17 contratos legados, as 58 ferramentas de gestão e os nove escopos da versão anterior. [Release 0.1.47](https://github.com/ildegardes/finance-v2-ha/releases/tag/v0.1.47-open-finance.1) · [Release anterior 0.1.46](https://github.com/ildegardes/finance-v2-ha/releases/tag/v0.1.46-open-finance.1)

## Reconhecimento de ativos

O padrão anterior exigia quatro letras antes do número final. Ele rejeitava `B3SA3` na definição de resultado, nos padrões nativos e nos argumentos MCP. O código da B3 usa um número no prefixo do emissor. O padrão atual aceita um prefixo de quatro caracteres alfanuméricos com letra inicial, seguido de um ou dois dígitos. O servidor normaliza para maiúsculas. A extração exige o código completo e limita correspondências a tokens independentes. A validação de formato cobre o universo de códigos da classificação local. A existência de um ativo na bolsa depende de seu cadastro. [Código de negociação da B3](https://ri.b3.com.br/pt-br/b3/dados-cadastrais/)

Em nova importação Itaú verificada, `Entrada COR JSCP B3SA3` recebe `INVESTMENT_INCOME`, `interest_equity`, ativo `B3SA3` e participação `DEFAULT`. O crédito entra em proventos no `FINANCE-ADJUSTED/1`. A opção `extract_asset: true` antes permitia confirmação mesmo sem ticker. Agora a regra deixa a movimentação `UNKNOWN/PENDING` se não encontrar um código válido ou encontrar mais de um código distinto. A auditoria indica a regra e o motivo. A prévia de regra histórica sinaliza esses itens como inelegíveis e a confirmação não os grava automaticamente.

Os testes cobrem dividendos PETR4, JSCP ITUB3 e B3SA3, distribuição MXRF11, rendimentos automáticos, renda fixa, juros do Tesouro Direto, aplicação e resgate automáticos Itaú e remuneração de aplicação automática Santander. Uma regra genérica de proventos por prefixo ou termos cede ao padrão específico de renda fixa comprovado. Aplicações e resgates automáticos permanecem excluídos por padrão. Seus rendimentos elegíveis entram como receita efetiva.

## Prospecção e preservação do histórico

A migração 020 cria duas tabelas. Uma registra a maior sequência já existente em `of_classification_import_order`. A outra registra a evidência automática de decisões prospectivas no mesmo commit da página de importação, com identidade do movimento, execução, hash da observação, regra, revisão, origem e evidência. O contrato de decisão mantém os IDs manuais e o catálogo expõe o histórico recente de importação separadamente. Repetir o mesmo payload não duplica o evento. Uma decisão manual conserva precedência. Uma revisão nova da configuração segue o corte prospectivo já existente para regras personalizadas.

Movimentos cuja primeira importação é anterior à fronteira continuam com a classificação efetiva da versão anterior. Essa proteção inclui movimentações sem sequência comprovada. Uma nova coleta da mesma identidade histórica não a converte retroativamente. A migração não grava decisões históricas, muda configurações ou ativa regras personalizadas. Os 14 interruptores nativos anteriores permanecem. A regra nativa de remuneração Santander vale apenas para novas observações verificadas.

As dez movimentações históricas apontadas pelo proprietário ficam para revisão explícita. Após a atualização, localize as pendências, confira a seleção e simule uma decisão com `asset: "B3SA3"`, `provent: "interest_equity"` e participação `DEFAULT`. A homologação do efeito deve comparar a prévia ao resultado autorizado e à auditoria.

## Catálogo Itaú

O catálogo exigia evidência de um único Item da Pluggy, com identidade e conector verificáveis, além de um nome aceito pela lista de aliases. Um Item sintético com a marca `Itaú Empresas` reproduziu a omissão. A validação agora reconhece variantes explícitas do nome do conector, inclusive Itaú Empresas, PF e PJ, sem usar apenas o rótulo local como prova. A regra de remuneração Santander também exige evidência de conector. Com Item ausente, ambíguo ou divergente, a ausência da conexão em `itau_connections` continua possível. O motivo exato da ocorrência na produção depende da confirmação pelo proprietário. [Cobertura de conectores da Pluggy](https://docs.pluggy.ai/en/docs/open-finance/institutions-coverage) · [Conectores diretos](https://docs.pluggy.ai/en/docs/connections/connectors-coverage)

## Concorrência MCP

O servidor usa até 16 conexões HTTP concorrentes. A saturação reproduzida separadamente retornava HTTP 503 sem corpo. A versão atual responde HTTP 503 com `SERVER_BUSY`, corpo JSON e `Retry-After: 1`. A consulta seguinte concluiu depois de liberar a capacidade. Respostas de orçamento da aplicação continuam usando `QUERY_BUDGET_EXCEEDED`.

| Consultas HTTP em paralelo | 0.1.46 | 0.1.47 |
| ---: | --- | --- |
| 1 | 1/1 em 6,54 s | 1/1 em 6,21 s |
| 4 | 0/4, orçamento atingido | 0/4, orçamento atingido |
| 8 | 0/8, orçamento atingido | 0/8, orçamento atingido |

Ensaio local com 3.024 registros sintéticos, doze meses, diagnóstico habilitado, ARM64 emulado, dois CPUs e 768 MiB. Nas duas versões, as falhas concorrentes retornaram o código de orçamento da aplicação. O limite nominal permaneceu em 10 s, com retorno no ponto de verificação. O ensaio não identificou erro SQLite ou demonstrou que os erros no conector do proprietário tiveram a mesma causa. As medições são indicativas e não equivalem a um benchmark nativo.

## Testes e artefatos

| Verificação | Resultado |
| --- | --- |
| Windows | 439 testes enumerados, 435 aprovados e quatro saltos POSIX. Inclui API, MCP, auditoria, OAuth, projeção, A–D e suítes visuais. A verificação de validade do campo `asset` foi repetida no navegador. |
| Linux ARM64 | 64 testes passaram na compilação de qualificação. A imagem final repetiu os cinco testes das correções. A diferença entre as duas compilações foi a preservação da terminação de linha original no módulo de coleta. |
| Linux AMD64 | Os cinco testes das correções passaram na imagem final. As dependências foram verificadas nas duas arquiteturas. |
| Migração | Startup sintético 0.1.46 → 0.1.47 aplicou somente 020. As migrações 001–019 e as 77 tabelas anteriores conservaram os hashes e contagens comparados. `integrity_check=ok` e zero violações de FK. O banco tinha lançamentos, importações, auditoria de classificação, controles de conexão, conciliação e OAuth. |
| Preservação financeira | Dashboard, projeção ajustada e catálogo MCP legado conservaram os resultados antes e depois da migração. A amostra de um `B3SA3` histórico ficou pendente. O corte não gerou eventos prospectivos para os movimentos já presentes. |
| Reinício e rollback | Reinício sem reaplicar migrações. A imagem 0.1.46 rejeitou o schema 20. O restore isolado do backup 19 retornou à 0.1.46 e reproduziu os resultados, histórico e configurações da referência. |

A primeira tentativa do ensaio de startup rodou junto com outros contêineres de teste e excedeu o prazo do processo auxiliar, embora o health local tenha respondido 200. O upgrade e o rollback passaram na reexecução isolada. Os resultados detalhados do ensaio, benchmarks e regressões estão no asset `finance-v17-0.1.47-evidencias.zip`.

## Arquivos e contratos

| Área | Arquivos principais |
| --- | --- |
| Regras, importação e auditoria | `open_finance_classification.py`, `open_finance_classification_admin.py`, `open_finance_prospective.py`, `open_finance_coverage.py` |
| REST, MCP e frontend | `open_finance_http.py`, `mcp_management_classification.py`, `mcp_management_open_finance.py`, `web/open-finance-classification-ui.js` |
| Concorrência e banco | `http_runtime.py`, migração `020_prospective_classification_audit.sql`, `migrations.py`, guarda de schema do registro Open Finance |
| Distribuição e documentação | `finance-v17/config.yaml`, `Dockerfile`, pacote Python, changelog, documentação e contratos |
| Regressão e homologação | `tests/test_open_finance_prospective.py`, suíte do navegador e `tests/benchmark_mcp_parallel_reads.py` |

[Catálogo e schemas MCP](open-finance/fase-3-3/catalogo-mcp.json) · [Contrato REST](open-finance/fase-3-3/contratos-api.json)

## Atualização e rollback no Home Assistant

1. Na instalação `8327184f_finance_v17`, confirme versão 0.1.46, schema 19 e porta 8766. Pare o Finance V17 e faça um backup do app e do volume completo. Guarde a cópia, a chave do backup e os artefatos 0.1.46. O par de rollback precisa do banco SQLite 19, das opções, do chaveiro e das credenciais e configurações do mesmo backup.
2. Recarregue o catálogo do Supervisor, abra o Finance V17 instalado e escolha **Atualizar** quando aparecer `0.1.47-open-finance.1`. Mantenha a instalação existente e verifique nos logs a aplicação da migração 020, o servidor e o scheduler. Confirme versão e schema após reiniciar. [Backup e restauração de apps](https://www.home-assistant.io/common-tasks/general/backups/)
3. Se precisar voltar, pare a 0.1.47 e preserve separadamente uma cópia do volume pós-upgrade para análise. Restaure a versão 0.1.46 com o backup anterior de schema 19 e confira login, dashboard, MCP, integrações e auditoria. A versão anterior rejeita um banco schema 20.

## Checklist pós-instalação

- Comece por consultas sequenciais. Confira versão, schema 20, escopos, dashboard, visão ajustada, movimentações, regras e auditoria. Verifique que os movimentos históricos e regras reportados antes da atualização continuam disponíveis.
- Atualize o catálogo do conector Finance V17 se ele ainda anunciar o padrão antigo do campo `asset`. Os escopos não mudaram com esta correção. [Roteiro de autorização e refresh do conector](FINANCE_V17_FASE_3_3_PUBLICACAO_RELATORIO.md)
- Confira `itau_connections` e a presença de Item verificado. Observe as próximas importações regulares para validar a auditoria prospectiva e o comportamento de extração, inclusive sem ticker. Mantenha a homologação de alterações históricas sob prévia e autorização explícita.
- Em caso de erro concorrente, registre o horário, a ferramenta, a janela, a contagem de solicitações e o erro recebido, se houver. Compare a mesma consulta individualmente. Guarde localmente o diagnóstico e os dados da instalação.

`PRODUCTION_MODIFIED=false` e `DEPLOYMENT_EXECUTED=false`. A homologação nativa, visual e com dados reais cabe ao proprietário. A cobertura funcional parcial da Fase 3.3 e o backlog do Sankey permanecem.
