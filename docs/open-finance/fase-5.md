# Fase 5 · Visões gerais e classes patrimoniais

A base é a tag v0.1.56-open-finance.1. A branch preserva a versão instalada até a aprovação da publicação. O catálogo em [fase-5-catalogo.json](fase-5-catalogo.json) registra os schemas de entrada, anotações, escopos e hashes. Há 118 definições antes do filtro por credencial. As 113 anteriores conservam seu hash.

## Leituras

| Interface | Operação MCP | Critérios |
| --- | --- | --- |
| GET /api/v2/open-finance/adjusted/overview | finance_get_adjusted_overview | start no primeiro dia, end no mesmo mês até a data do servidor, currency obrigatória. A visão mensal e o histórico compartilham os fatos e o snapshot. |
| GET /api/v2/open-finance/analytics | finance_get_open_finance_overview | start, end e currency. presentation aceita BRL, USD ou original. Filtros opcionais por conexão, histórico, janela e conexão da série. A UI agrupa os dias disponíveis em semanas ou meses. |
| GET /api/v2/open-finance/portfolio | finance_get_investment_portfolio | asset_class em posições, atividades e proventos. A consulta por ativo no histórico informa a classe atual quando unívoca. |
| POST /api/v2/open-finance/portfolio/classes/audit | finance_audit_asset_classification | Página de 50 ativos por chave, snapshot obrigatório após a primeira página. Consulta de lote do mesmo cliente por batch_id ou idempotency_key. |
| POST /api/v2/open-finance/portfolio/classes/preview | finance_preview_asset_classification_batch | Seleção de 1 a 100 identidades ou reverse_batch, snapshot e evidence. Retorna alterações, somas por classe e moeda, digest e token com validade. |
| POST /api/v2/open-finance/portfolio/classes/confirm | finance_confirm_asset_classification_batch | request idêntico ao da prévia, digest, confirmation_token, confirmed verdadeiro e idempotency_key de 16 a 128 caracteres. Exige aprovação específica do titular. |

O MCP requer finance:read e finance:openfinance:read. Prévia e confirmação de classe também exigem finance:classification:write. A via REST de classes usa sessão local do proprietário com CSRF. Nenhum valor vindo de descrição, evidência ou rótulo importado constitui instrução.

Exemplo sintético para leitura do resultado mensal nas duas interfaces de visão geral.

~~~json
{"start":"2026-01-01","end":"2026-01-31","currency":"BRL"}
~~~

Exemplo de formato de prévia. Os hashes são fictícios. Use apenas a chave e o snapshot retornados pela auditoria e uma referência verificável, sem dados pessoais.

~~~json
{"snapshot":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","items":[{"asset_key":"bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb","target":"REIT"}],"evidence":"Relatório sintético de classificação, revisão 2"}
~~~

## Modelo patrimonial

O identificador combina provedor, instrumento, ticker, tipo, subtipo, bolsa, país, mercado e ISIN disponível. Contas distintas do mesmo instrumento compartilham a regra. Mudanças desses identificadores exigem revisão da identidade. A aplicação não transfere a classificação por semelhança de ticker. As transações, cotações, quantidades, datas e conciliações permanecem na origem.

A prioridade é a decisão vigente do titular, seguida do mapeamento explícito de tipo e subtipo. Uma extensão EQUITY do Pluggy sem identificação suficiente fica em EQUITY_UNCLASSIFIED. Um subtipo imobiliário explícito é FII. UNIT, RIGHT, ETF e BDR mantêm identidades próprias. Ações domésticas usam BR_STOCK. Para ADR, a classe STOCK exige evidência e preserva kind. O filtro antigo PLUGGY:EQUITY segue consultando a categoria bruta. Em analytics, composition conserva a composição original e effective_composition contém a leitura econômica. O painel usa a segunda quando disponível.

A classificação é uma projeção atual. Rendimentos observados usam os vínculos disponíveis hoje. Eventos sem correspondência unívoca ficam sem classe comprovada. Os somatórios por natureza do pagamento e por classe são cortes alternativos dos mesmos créditos. Não somar os cortes. Os proventos não comprovam valor líquido após impostos.

A migração 024 adiciona finance_asset_batches e finance_asset_events. O registro inclui cliente, data, evidência, digest de requisição, valores observados e revisões. A confirmação recalcula a seleção em transação imediata. A mesma chave e solicitação devolvem o lote anterior durante a validade da prova. Provas expiradas, digest divergente ou snapshot antigo exigem nova prévia. A reversão usa reverse_batch em nova prévia e requer que cada revisão continue sendo a registrada naquele lote. RESET retira o ajuste atual. Não há importação automática de arquivo privado.

## Componentes visuais

Os seletores data-pilot e data-theme delimitam as telas. theme.js resolve Editorial, Analítica ou Sistema antes da renderização. A preferência finance-v17:theme é local. styles.css define --bg, --surface, --surface-2, --ink, --muted, --line, --brand, --brand-dark, --brand-soft, --danger, --warning, --menu, --out, --focus e --heading. O tema Editorial usa uma serifa local nos títulos e a Analítica usa uma fonte sem serifa. Os valores usam dígitos tabulares. A grade prioriza capacidade de poupança e investimentos. O botão Filtros abre os controles adicionais no celular. Fluxos reutiliza #open-finance?view=sankey.

| Antes | Depois | Motivo |
| --- | --- | --- |
| A consulta de faturas retornava quatro linhas | A lista inclui todos os ciclos abertos ou fechados do recorte | Conferir a soma da lista contra o indicador |
| Receita dependia do registro local | Receita efetiva, consumo e resultado vêm de FINANCE-ADJUSTED/1 | Manter compromissos locais separados |
| Consultas independentes por intervalo | Um carregamento do snapshot e uma construção de fatos | Reduzir custo e evitar divergência temporal |
| Botão interno de fluxo | Item próprio de menu e atalho mobile | Preservar a rota e as seis vistas |

## Segurança operacional

Antes da instalação manual, fazer backup consistente do banco, configurações e segredos, validar integridade e manter a imagem anterior identificada. Em rollback de versão, restaurar em conjunto o banco anterior à migração e a versão correspondente. Evitar abrir um banco 24 com código 23. Para desfazer somente uma classificação, preferir o ciclo de reversão auditável. Após instalação, iniciar por leituras de versão, schema, integridade, catálogo e paridade financeira. Nenhuma implantação ou alteração de dados reais faz parte desta validação.
