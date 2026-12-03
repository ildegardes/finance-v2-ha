# Cobertura funcional e critérios de aceite

A [matriz inicial e posterior](../../FINANCE_V17_FASE_3_3_RELATORIO.md) registra as lacunas por domínio. Os contratos exatos e os serviços de cada ferramenta estão no [catálogo MCP](catalogo-mcp.json) e na [matriz de ferramentas e escopos](matriz-de-ferramentas.md). O [contrato REST](contratos-api.json) inclui caminhos, parâmetros e schemas de resposta canônicos.

| Bloco | Critério verificável | Cobertura |
| --- | --- | --- |
| A. Inventário, arquitetura e autorização | Descoberta legada idêntica, ferramentas novas filtradas e escopo adicional aplicado à chamada direta | Inventário de 17 ferramentas, 135 rotas anteriores e 53 módulos. A candidata acrescenta registro explícito e sete escopos de gestão. |
| B. Open Finance e indicadores | A mesma projeção para REST e MCP e navegação com snapshot | Projeção, cards, diagnóstico, cobertura e fatos. Movimentações normalizadas com classificação v2 e filtros do analytics existente. |
| C. Regras, lotes e conciliação | Prévia vinculada ao cliente e à transação, quando aplicável | Criação e revisão de regra personalizada, prévia direta e ajustada, lotes, histórico, reversões e quatro tipos canônicos de conciliação. O motor continua aplicando a proteção dos eventos manuais. |
| D. Cadastros | Referências e rastreabilidade nas operações novas de domínio | Renomeação de categoria pelo MCP e API regular. Consulta de contagens e auditoria. Criação de subcategoria pelo caminho canônico. Lê cadastros ativos e inativos, tags e calendários. |
| E. Lançamentos, recorrências, parcelas e faturas | Consultas canônicas, criação e liquidação com replay | Criação de receita, recorrência de receita e parcelamento; listagens e detalhes de fatura, despesa e receita; registros e estornos de pagamento e recebimento. |
| F. Investimentos, coleta e segurança | Expor posições e estados com campos necessários | SnapTrade e Pluggy via projeção canônica, histórico e preferências de sincronização para consulta. Confirmação para liquidações e ações abrangentes implementadas. |
| G. Qualificação e publicação | Verificar arquivos, schema e contratos da candidata isolada | Use as evidências no pacote da pré-release, o roteiro e os status no relatório. |

## Matriz de escopos

Os escopos adicionais abaixo exigem `finance:read`. Classificação e conciliação exigem também `finance:openfinance:read`. Um cliente legado mantém o mesmo catálogo da versão anterior, inclusive as anotações e os argumentos anteriormente anunciados. A chamada direta mantém as verificações legadas.

| Escopo | Permissões adicionais |
| --- | --- |
| `finance:read` | Leitura das ferramentas legadas |
| `finance:write` | Escritas legadas com `finance:read` |
| `finance:management:read` | Consultar catálogos manuais, despesas, receitas, recorrências de receita, parcelas e faturas |
| `finance:management:write` | Criar receitas, séries de receita e parcelamentos |
| `finance:catalog:write` | Renomear categoria, criar subcategoria e criar versão de calendário |
| `finance:openfinance:read` | Consultar movimentos, indicadores, classificação, vínculos, posições e estado de sincronização |
| `finance:classification:write` | Administrar regra personalizada, simular e confirmar lotes, aplicar e reverter classificações |
| `finance:reconciliation:write` | Simular, confirmar e reverter vínculos |
| `finance:settlement:write` | Registrar e estornar pagamentos e recebimentos no livro financeiro local |

## Risco, replay e reversão

- Consultas não alteram o banco. A autorização REST da interface e suas verificações CSRF continuam no transporte web. O MCP usa a identidade externa autenticada em cada mecanismo canônico.
- As criações e a renomeação identificam retries por chave permanente, ou pela chave natural de subcategoria. Renomear preserva a identidade e exige o nome conhecido pelo cliente. Uma nova renomeação pode restaurar o rótulo mediante nova revisão verificada.
- Liquidações e estornos usam token de confirmação, snapshot e chave permanente. A comparação do snapshot ocorre dentro da transação do efeito, junto com as proteções de estado, valor, conta e pagamento ativo. O identificador de correlação do efeito é determinístico por cliente, operação e chave.
- Lotes e conciliações preservam digest de domínio, ator e referência ao evento. A confirmação MCP expira em 600 s e é vinculada por HMAC ao cliente e aos parâmetros. Conferência financeira de lote usa o `financial_digest` quando foi solicitada na prévia. Retroatividade e undo usam os mecanismos canônicos de armazenamento e reversão.
- O projeto ainda tem contratos legados com autorização ampla de escrita e sem prévia MCP. Essa compatibilidade é documentada e testada. A matriz de ferramentas detalha quais operações novas exigem prévia.
- As consultas Open Finance retornam campos selecionados, aplicam a projeção de privacidade do servidor e minimizam texto livre. IDs usados para vinculação permanecem identificadores externos opacos, quando disponíveis. Números que se parecem com documentos são mascarados ou omitidos. A descrição normalizada continua sendo texto não confiável.
