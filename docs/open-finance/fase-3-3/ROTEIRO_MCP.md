# Homologação isolada do Finance MCP Management

## Base sintética e interface

Use um diretório descartável em homologação. Baixe o código-fonte, a base e o manifesto da pré-release. Compare os SHA-256 com `SHA256SUMS`. Extraia a base em um diretório próprio com `fixture.json` e `synthetic-stage33.sqlite3`. O manifesto da base contém o mês de referência, a receita, a fatura, o vínculo conciliado e os totais ajustados esperados.

Em um ambiente Python 3.12 com as dependências da aplicação e a partir da raiz do código-fonte, use estes comandos no PowerShell.

```powershell
$env:PYTHONPATH = 'finance-v17/src;tests'
python tests/finance_mcp_homologation.py serve 'C:/Temp/finance-stage33-fixture'
```

Abra a [interface local de homologação](http://127.0.0.1:18766/app/) e selecione outubro de 2026 na visão ajustada. Compare os totais e o vínculo com `fixture.json`. A Central de Classificação deve mostrar `fixture-pending` como pendente. O servidor de teste fixa o relógio da aplicação, inicia sem agendador, intercepta conexões externas e aceita apenas o arquivo sintético com o marcador de homologação. O token local da interface é `synthetic-stage33-local-owner`. O cliente sintético `synthetic-stage33-local-client` tem os novos escopos. O cliente `synthetic-stage33-local-legacy` é somente leitura legada. Esses valores pertencem ao roteiro local.

Para recriar a base antes dos testes, execute `python tests/finance_mcp_homologation.py build C:/Temp/finance-stage33-outra-base` com um destino inexistente. O script executa em banco temporário, coleta apenas do provedor simulado e faz uma cópia SQLite para homologação. Cada restauração de homologação deve partir de uma cópia desse arquivo.

## Contratos e sequência MCP

Envie JSON-RPC a `/mcp` e autentique com Bearer. A lista devolve o catálogo e os schemas de entrada. As respostas de sucesso estruturadas estão em `result.structuredContent`. Erros incluem o código, por exemplo `FORBIDDEN`, `VALIDATION_ERROR`, `CONFIRMATION_STALE`, `CLASSIFICATION_STALE`, `PROJECTION_STALE` ou `IDEMPOTENCY_CONFLICT`. Valores em centavos são inteiros nas funções manuais. Nas consultas Open Finance, valores monetários são strings decimais por moeda. Páginas expõem `has_more` quando o serviço canônico possui esse campo. IDs de auditoria e cursores são fornecidos pelo servidor.

Exemplo de chamada explícita sobre a base.

```json
{"jsonrpc":"2.0","id":12,"method":"tools/call","params":{"name":"finance_get_adjusted_projection","arguments":{"start":"2026-10-01","end":"2026-10-31","view":"cards","diagnostics":true}}}
```

A resposta inclui `contract: "FINANCE-ADJUSTED/1"`, `snapshot`, `currencies`, `cards` e `diagnostics` no conteúdo estruturado. Para abrir o detalhe, use a mesma janela e o `snapshot` em uma nova consulta com `view: "facts"`. Confira a hierarquia e a ponte entre bruto e ajustado na mesma janela.

| Fluxo | Sequência com os IDs da base sintética |
| --- | --- |
| Criar e renomear categoria | `finance_create_category` com nome e chave permanente, `finance_get_category` com o ID devolvido, `finance_rename_category` com ID, nome atual em `expected_name`, novo nome e uma chave permanente. O histórico expõe o cliente real e o novo nome. |
| Organizar subcategorias | Resolva `category_id` no catálogo, use `finance_create_subcategory` e confira o ID e a categoria pai em `finance_get_classification_catalog`. Este fluxo cobre listagem e criação. |
| Encontrar padrões pendentes | `finance_list_imported_movements` com período e `classification_state: "PENDING"`. Confira moeda, direção e descrição sanitizada. Use `search`, `nature`, `ticker` ou `rule` para restringir outras consultas. |
| Criar revisão de regra | `finance_save_classification_rule` com revisão 0, definição, chave permanente e escopo de conexão explícito. Edições usam o ID e a última revisão do catálogo. Uma simulação histórica usa `finance_preview_classification_rule_history` e retorna `digest` e `financial_digest`. |
| Classificar ou reverter | Em `finance_preview_classification_batch`, envie até 100 itens com identidade e `event` atual e a decisão proposta. Use um item para classificação individual. Se a tela exibir `identity.resource`, envie ao schema somente `connection_id`, `account_id` e `transaction_id`. Para impacto ajustado, acrescente `projection` com `start` e `end`. Confirme com os mesmos argumentos, `confirmed: true`, token e digest(s). Reversões usam a dupla de ferramentas de undo e o ID retornado. |
| Registrar receita e parcelas | `finance_create_revenue` pede descrição, centavos, categoria, datas de competência e previsão e chave. `finance_create_installment_series` pede total em centavos, número de parcelas, data de compra e forma de pagamento. Confira as parcelas e o arredondamento no detalhe da série. |
| Alterar recorrências | Abra a série de despesas com as ferramentas legadas e confira suas ocorrências e a data de efeito. As alterações legadas mantêm os contratos anteriores. A candidata acrescenta criação e consulta para recorrência de receita. |
| Registrar pagamentos e recebimentos | Descubra o ID do lançamento. Use `finance_preview_record_expense_payment`, `finance_preview_record_revenue_receipt` ou `finance_preview_record_invoice_payment`. Confira valores anteriores, valor e destino propostos. Reenvie a proposta original à confirmação com token, digest, `confirmed: true` e chave permanente. Estornos usam a dupla de ferramentas correspondente, com o ID do pagamento ou recebimento. |
| Conciliar e reverter | Resolva a referência importada e consulte `finance_find_reconciliation_candidates`. Envie proposta explícita com tipo, referências, moeda, valor e evidência a `finance_preview_reconciliation`. Confirme somente uma proposta válida com os argumentos originais. Leia o ID e a revisão para simular uma reversão. |

A confirmação expira em dez minutos e se vincula ao cliente, à operação, aos parâmetros e ao digest ou revisão. Mudanças de estado relevantes invalidam uma prévia. A confirmação de lotes usa o digest do domínio. Registros de liquidação validam o snapshot na transação de escrita. Repetições com a mesma chave usam o mesmo resultado quando disponíveis, incluindo após expirar a retenção da resposta nas operações de domínio com identidade permanente. Lotes separados têm transações independentes.

## Atualização do conector ChatGPT

1. Em um servidor de homologação autorizado pelo proprietário, instale a candidata no mesmo endpoint MCP reservado para o teste e confirme a versão em `initialize`. Consulte `tools/list` com um cliente legado e outro com os novos escopos.
2. Em **Plugins**, abra a conexão Finance V2 e use **Refresh**. Em um workspace administrado com catálogo congelado, abra **Admin Console → Plugins → Manage Legacy Apps → Tool control**, use **Refresh** e revise as ações antes de habilitá-las. A localização pode variar por plano e política do workspace. [Conectar e testar um plugin](https://developers.openai.com/plugins/deploy/connect-chatgpt) · [Conectar um servidor MCP ao ChatGPT](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt)
3. Se a concessão atual só tem os escopos legados, solicite nova autorização OAuth com os escopos de gestão que serão utilizados. Renove ou reconecte na configuração do plugin se o fluxo de atualização não oferecer nova autorização. Verifique o consentimento no servidor e os escopos efetivos em `finance_get_management_context`. Uma renovação por refresh token conserva ou reduz os escopos anteriores.
4. Abra uma conversa nova, selecione Finance V2 e valide primeiro `start` e `end` em `finance_list_expenses` e `month` em `finance_get_summary`. Depois valide descoberta, contexto, uma leitura ajustada, a prévia de uma classificação sintética e uma negação por escopo. Anote a versão, o resultado e se o cliente enviou os argumentos anunciados. A ocorrência anterior no conector é compatível com metadados armazenados, mas a causa da instalação do proprietário ainda depende desse teste.

## Atualização e rollback

A publicação é uma pré-release para validação isolada. Para uma instalação futura autorizada pelo proprietário, faça uma cópia consistente do banco inteiro antes de executar o binário candidato. Guarde também a versão do pacote anterior e as configurações e chaves já existentes em seus canais de backup. A migração 19 adiciona quatro colunas OAuth com default vazio, preservando hashes 1–18. Verifique `/api/v2/health`, versão 19, histórico de migrações, integridade e FKs na cópia. Verifique uma concessão antiga antes de autorizar a nova.

Para restaurar a versão anterior, pare o candidato, restaure a cópia de schema 18 correspondente ao pacote `0.1.45-open-finance.1` e inicie o pacote anterior. A guarda de schema rejeita a combinação da versão antiga com um banco 19. A cópia anterior não contém as alterações realizadas após o upgrade. Preserve separadamente a cópia candidata antes do rollback caso precise investigar essas alterações.
