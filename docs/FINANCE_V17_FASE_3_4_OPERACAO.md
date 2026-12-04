# Finance V17 · Operação da Fase 3.4

## Classificação em massa

Na Central de Classificação, abra **Classificação em massa**. Use datas e filtros institucionais, consulte as regras e abra os grupos para conferir as descrições originais. Selecione grupos e exclua movimentos específicos. Confira os valores por moeda e a projeção ajustada antes e depois. Confirme a operação para gerar o ID do lote e a trilha individual. Use **Auditoria e reversão** para consultar e reverter decisões elegíveis.

Os grupos usam a descrição normalizada, conexão, produto, direção, moeda e evidência. Sufixos geográficos reconhecidos e marcadores explícitos de parcelas podem ser removidos da chave. A descrição original permanece disponível. A ordenação por valor agrupa por moeda.

| Confiança | Evidência |
| --- | --- |
| Alta | Regra vigente de maior prioridade com resultado inequívoco, padrão nativo confirmado em instituição verificada ou três ou mais decisões consistentes no mesmo contexto. |
| Média | Uma ou duas decisões históricas consistentes ou padrão cujo resultado já exige revisão. |
| Baixa | Descrição genérica, conflito, ativo não identificado ou ausência de evidência. Grupos sem sugestão exigem categoria e natureza explícitas. |

A cobertura avalia as regras customizadas vigentes no intervalo e mostra correspondências históricas, sobreposições e resultados prospectivos observados. A aplicação histórica é deliberada e registra decisões individuais. A política prospectiva segue as revisões ativas e a fronteira de importação. Movimentos protegidos continuam protegidos. O status bancário PENDING aparece na revisão e fica fora da efetivação em massa.

## API e MCP

A API do proprietário usa `POST /api/v2/open-finance/classification/bulk/{ação}` com CSRF. As ações são `groups`, `coverage`, `preview`, `apply`, `result`, `undo-preview` e `undo-confirm`. O OpenAPI descreve os campos.

| Ferramenta MCP | Escopo | Uso |
| --- | --- | --- |
| `finance_get_bulk_classification_groups` | `finance:openfinance:read` | Contagem e grupos. Informe `group` para paginar somente seus movimentos. |
| `finance_get_bulk_classification_coverage` | `finance:openfinance:read` | Cobertura e regras sem correspondência. |
| `finance_preview_bulk_classification` | `finance:classification:write` | Prévias de vários grupos e decisões. |
| `finance_confirm_bulk_classification` | `finance:classification:write` | Solicitação original em `request`, dois digests, token e `confirmed: true`. |
| `finance_get_bulk_classification_result` | `finance:openfinance:read` | Resultado e eventos por ID do lote. |
| `finance_get_reconciliation_suggestions` | `finance:openfinance:read` | Candidatos a transferências próprias, pagamentos de fatura e estornos. |
| `finance_preview_occurrence_due_date` | `finance:management:write` | Correção em `new_due_date` ou reversão em `reverse_event`. |
| `finance_confirm_occurrence_due_date` | `finance:management:write` | Correção ou reversão com digest, token, consentimento e chave idempotente. |

Use `finance_preview_classification_undo` e `finance_confirm_classification_undo` para reverter pelo MCP. Os tokens vinculam identidade, operação, proposta, evidência e prazo. O contrato `FINANCE-MCP-MANAGEMENT/1` preserva os 17 contratos legados.

Na prévia, `groups: []` seleciona alta confiança por padrão. Para revisar decisões, envie IDs em `groups`, com `decision` opcional, ou informe filtros `confidence`, `category` e `nature` para a seleção automática. `scope` aceita datas, conexão, conta, produto, direção, moeda e status bancário. `exclude` recebe identidades exatas. O limite padrão é 1.500 movimentos, configurável até 2.000 em `max_items`. Cada página retorna até 50 resultados e cada consulta analisa até 30 mil observações. Restrinja datas ou conta se ultrapassar o teto. O intervalo ajustado inclui os vencimentos e pagamentos afetados. A confirmação revalida a leitura antes de gravar lote e eventos juntos. Se a evidência, uma classificação ou a projeção mudar, solicite nova prévia. Repetir a confirmação idêntica recupera o ID original.

## Conciliação e recorrências

- Informe `own_accounts` com as contas bancárias de mesma titularidade. O Finance utiliza a declaração porque o contrato sanitizado exclui os documentos pessoais. A busca exige direções opostas, contas distintas, mesma moeda e valor, evidência de transferência própria e unicidade mútua. A tolerância padrão é dois dias, em ambas as direções. Salários, portabilidades e classificações incompatíveis ficam protegidos.
- Na revisão de faturas, um crédito POSTED observado no cartão e uma fatura comprovada podem gerar proposta. Créditos PENDING ficam disponíveis para revisão. A consulta lê as observações mais recentes. A projeção preserva valores sem cobertura e saldos residuais mesmo quando a natureza é CARD_PAYMENT. Use a prévia e confirmação de conciliação para estabelecer o vínculo.
- O Finance sugere a compra de origem de um estorno pelo contexto de conta, direção, moeda, período, descrição e valor. A associação fica para revisão. A classificação como estorno evita tratá-lo como receita comum.
- Na ocorrência, escolha **Corrigir vencimento desta ocorrência**. Para cartão, selecione a data de uma fatura existente, única e sem pagamento ativo do mesmo cartão. A prévia mostra os totais de origem e destino. A série, a competência, o valor, a categoria e o cartão são preservados. Se a ocorrência e as faturas ainda estiverem elegíveis, use **Reverter a última correção**.

## Atualização e rollback pelo Supervisor

1. Crie um backup recuperável do add-on. Inclua banco, configuração e chaves da mesma geração. Preserve a versão 0.1.48 e o backup fora do volume ativo.
2. No Home Assistant, abra **Configurações → Apps → Loja de apps**. Atualize a lista do repositório se a versão ainda não estiver visível. Abra o Finance V17 existente, confira a versão oferecida e use **Atualizar**.
3. Confira versão 0.1.49-open-finance.1, schema 21, health e integridade. Verifique as integrações Open Finance e SnapTrade e os totais de referência. A migração aditiva 021 grava a fronteira de importação para os novos padrões.
4. Atualize o catálogo MCP e confira as ferramentas. As permissões existentes continuam válidas. Reautorize a conexão somente se faltar um escopo necessário. Clientes legados seguem com o catálogo legado.
5. Para retornar, preserve uma cópia da base atual, pare o complemento e restaure a versão 0.1.48 com o backup de schema 20 e o material de configuração e chaves correspondente. Confira a integridade, health e integrações. A versão anterior exige schema 20. Revise à parte as operações posteriores ao backup.

## Roteiro de homologação posterior

1. Valide inicialização, versão, schema, integridade, health, Open Finance e SnapTrade.
2. Confira catálogo e escopos do MCP. Registre pendências por status, cobertura das regras e grupos de alta confiança.
3. Simule um lote multicategoria pequeno e revise as exclusões, os totais por moeda e o efeito ajustado.
4. Confirme um lote piloto mediante autorização do titular. Valide auditoria, contagem e reversão. Confira os totais após a reversão.
5. Amplie gradualmente. Revise casos ambíguos, transferências, faturas com cobertura parcial e transições de status. Registre o parecer operacional.
