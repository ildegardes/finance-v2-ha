# Finance V17 — Relatório técnico da Fase 2

3 de dezembro de 2026

## Resumo executivo

O Finance V17 passou a oferecer uma projeção ajustada versionada para conciliar movimentos importados, eventos do diário oficial e faturas. A projeção calcula os fatos e os indicadores sob demanda a partir de um único snapshot SQLite. A persistência nova guarda evidências e revisões de conciliação. Os lançamentos, classificações, saldos observados, contratos públicos e indicadores anteriores conservam seu armazenamento e suas operações.

Nos quatro cenários obrigatórios, a projeção reconciliou o fluxo mensal, retirou a distorção de automáticos no anual, substituiu o residual pelos itens confirmados sem aumentar o total da fatura e contabilizou uma única vez a despesa manual conciliada. A prévia financeira usa a mesma projeção, com as decisões propostas aplicadas à cópia em memória do snapshot.

| Referência | Estado |
| --- | --- |
| Repositório | `ildegardes/finance-v2-ha` |
| Checkout da Fase 2 | `G:\Codex\FinanceV17-Fase2`, branch local `codex/finance-v17-fase-2` |
| Commit original | `6a23a1e5fa3de8740a2df30d76e12be786a3e903` |
| Fase 1 preservada | `e9f1141a0fb1b19db5326033f52306fb183151b4`, `25f93255d4c2a6a381e0d6de19734e856ece9e18`, `3d1aa6f27b04e3afbc0daf5bd53f15afcf6bed00` |
| Implementação | `d5fa1d3d187d3c761c694a48625a5dccee2906ed` |
| Referência de versão e schema | 0.1.43-open-finance.1, schema de origem 17, schema candidato 18 |
| Verificação inicial | Árvores isoladas limpas, conectividade Git verificada e nenhum `AGENTS.md` aplicável encontrado |

O checkout original em `G:\Codex\Finance_V2` e a branch da Fase 1 foram preservados. A validação usou dados sintéticos em Windows e em contêiner Linux ARM64 sem rede. Os commits são locais.

## Arquitetura e contrato do fato

`open_finance_adjusted_sources.py` captura as observações Open Finance de conta, fatura e transação, os vínculos de origem, a classificação v2, os eventos oficiais e as conciliações vigentes. `open_finance_reconciliation.py` valida a evidência e a capacidade disponível de cada fonte. `open_finance_adjusted_facts.py` apropria valores e resolve exclusões e duplicidades. `open_finance_adjusted.py` filtra e agrega os fatos prontos e serve a consulta e a prévia.

A escolha por cálculo sob demanda evita uma segunda cópia do diário e uma estratégia de invalidação entre classificação, coleta, conciliação e faturas. A captura usa uma transação somente leitura. Na confirmação de vínculos e classificações, os digests são conferidos dentro da transação de escrita. Enquanto uma leitura está aberta, uma coleta posterior não muda os fatos do snapshot. O teste de concorrência abriu a leitura, gravou outra observação em sessão separada e confirmou que o resultado antigo permaneceu em R$ 25 até uma nova consulta incluir R$ 10.

| Informação | Contrato `FINANCE-ADJUSTED/1` |
| --- | --- |
| Identidade | ID derivado das referências estáveis e da operação que gerou o fato. Um pagamento fracionado pode originar vários fatos. Cada parte conciliada referencia os dois registros e o ID do vínculo |
| Fontes | Identidades de transação e fatura importadas, recebimento, pagamento, parcela oficial ou fatura oficial. Componentes derivados de fatura têm identificador próprio e apontam para a fatura que os sustenta |
| Calendário | `source_date` para origem, `appropriation_date` para a análise, data da fatura e identificação da parcela quando disponíveis |
| Escopo | Instituição, conector, conexão, conta e cartão. Em conciliação manual/importada, a alocação usa a conta e a data efetivada da fonte importada e a categoria oficial |
| Valor | Texto decimal com sinal. Débitos/créditos brutos usam magnitude por direção da fonte. Estornos provados podem produzir consumo líquido negativo. Cada moeda tem sua própria agregação |
| Classificação | Natureza e classificação v2, categoria e subcategoria com IDs, ticker opcional, decisão manual ou automática, regra, evidência e revisão da observação quando disponíveis |
| Disposição | `included`, `excluded` ou `suppressed`. Qualidade é um inventário separado com contagens, motivos, amostra de itens e vínculos que perderam evidência |
| Cobertura | Checkpoints observados e estado de completude. O sucesso na coleta de um recurso, por si só, mantém a completude do recorte como não provada |

## Elegibilidade, classificação e exclusão

1. A projeção lê `eligible_event`, `state`, `nature`, `legacy_nature`, `participation`, `included`, motivo e metadados da classificação v2. Uma autorização pendente, uma moeda ausente ou um evento sem data, direção ou valor apropriável aparece em qualidade. Valores desconhecidos permanecem nulos. `INCLUDE` confirma a participação de um fato elegível e não contorna esses critérios.
2. Natureza inconclusiva com valor, data e direção elegíveis entra em entradas ou saídas a classificar. Pendências não alimentam salário, proventos, consumo ou aportes. Resgates voluntários e devoluções de capital são ingressos de investimento, distintos de receita efetiva. Dividendos, rendimentos e JCP entram em receita efetiva. Ticker opcional permanece disponível.
3. A exclusão por decisão ou política é calculada uma vez e precede as agregações. Aplicações e resgates automáticos seguem a classificação v2. Transferência própria comprovada é excluída mesmo com filtro de conta única. O lado ausente de uma transferência indicada manualmente fica em qualidade. A projeção não gera contrapartida artificial.
4. Supressão representa sobreposição comprovada, como a parte já representada de um pagamento de fatura ou a fonte redundante de uma conciliação manual. Ao conciliar uma transação excluída a um registro oficial, a parte oficial correspondente também é suprimida. A parte independente de cada fonte continua auditável. Saldo, valor e payload de origem permanecem no extrato.
5. Os filtros analíticos são aplicados depois da conciliação, inclusive para categoria, conta, cartão e período. O bruto bancário usa a data de origem, enquanto os indicadores ajustados usam a data apropriada. Nas consultas filtradas, os totais bancários brutos continuam se referindo às linhas bancárias do escopo.

## Conciliação e governança

A migration cria um histórico append-only de vínculos, com identidade estável, estado, revisão, ator, data, evidência, moeda e alocação explícita. A guarda distingue observação atual de identidade da conexão e revalida se a fonte ainda é compatível. Eventos originais ficam nas tabelas do provedor e do diário. O histórico não autoriza reusar vínculo com uma conexão trocada. Metadados internos de vinculação são removidos do HTTP pelo filtro de privacidade.

| Tipo | Efeito |
| --- | --- |
| `OWN_TRANSFER` | Titularidade comprovada em duas pontas válidas, de contas diferentes, sentidos opostos e mesma moeda. O vínculo integral exige evidência explícita. Valor e proximidade sozinhos podem orientar investigação |
| `MANUAL_IMPORT` | Parcela explícita de uma movimentação importada e um pagamento, recebimento ou compra de cartão oficial efetivado. Usa a data importada, ou o vencimento comprovado para cartão, e conserva a categoria manual. A diferença fica disponível nos dois lados que ainda tenham valor elegível |
| `BILL_PAYMENT` | Vínculo de uma saída bancária com uma fatura de cartão. Múltiplos pagamentos podem ocupar parcelas do mesmo total. A supressão limita-se ao menor entre alocação confirmada, valor da saída e orçamento representado da fatura |
| `BILL_BASIS` | Composição explicitamente confirmada da fatura, vinculada à observação de total e à conexão. Se o total mudar, a evidência anterior fica em revisão. O residual exige esta prova na fatura importada |

A seleção de candidatos usa direção, moeda, tipo do produto, proximidade temporal e informa a diferença de valor. Ela não confirma correspondências. O preview valida fontes, moeda, capacidade, evidência e revisão. Confirmar exige digest e confirmação explícita, roda em transação de escrita e rejeita alocação excedente ou incompatível. O replay retorna o vínculo existente. A reversão grava nova revisão para aquele vínculo. Outras decisões posteriores ficam intactas. Fonte removida, estornada ou reduzida reabre a pendência e a projeção expõe o vínculo sem evidência vigente.

Para o diário oficial são elegíveis pagamentos efetivados de despesas, recebimentos efetivados, parcelas registradas em faturas fechadas ou pagas e liquidações oficiais identificáveis. Lançamentos previstos, recorrências sem evento de pagamento e faturas abertas não são tratados como realizados. Estornos oficiais registram seu efeito no dia efetivo do estorno. O documento oficial não sofre alteração de estado, data, valor ou categoria quando um vínculo é confirmado.

## Cartões, encargos e residual

Uma compra de cartão é apropriada pelo `dueDate` da fatura correspondente. Para dados importados, a fatura deve estar observada e o vínculo compra–fatura precisa coincidir com o `billId` presente na transação e com o mesmo cartão. Para o diário oficial, vale a relação compra/fatura e o vencimento registrado. O contrato de parcelamento não autoriza a geração de novas parcelas. Só entram na projeção os itens efetivamente observados ou registrados de forma elegível e cujo vencimento já chegou à data de referência. Compras sem fatura, vencimento ou moeda comprovados aparecem em qualidade. Uma liquidação da própria visão do cartão fica como observação, e o pagamento bancário é avaliado separadamente.

A fatura com detalhes suficientes pode representar pagamentos confirmados até a cobertura dos itens. Para calcular residual de fatura importada, o proprietário confirma o total observado, o saldo anterior, o principal refinanciado já representado, os novos encargos e os créditos. Assim, o total bruto do provedor nunca é assumido automaticamente como consumo novo:

- **Total líquido elegível** = total observado − saldo anterior − principal refinanciado já representado.
- **Total representado antes do residual** = itens detalhados líquidos + encargos novos confirmados ainda não detalhados − créditos confirmados ainda não detalhados.
- **Residual** = total líquido elegível − total representado antes do residual. Uma divergência negativa é registrada em qualidade e o sistema conserva os itens observados. Uma compra detalhada rejeitada na classificação ainda ocupa seu lugar na composição da fatura, para evitar que o residual a reintroduza.

Encargos novos, juros, IOF e tarifas comprovados são despesas. Créditos e estornos de compra confirmados reduzem o consumo no vencimento do ciclo. Crédito sem natureza de estorno comprovada fica em revisão. Principal refinanciado já apropriado conserva evidência e aparece como suprimido quando comprovado. O motor não resolve cashback, chargeback, rotativo ou cancelamento pela descrição isolada. Um cancelamento observado torna o item inelegível e conserva a evidência de origem.

**Contingência bancária.** Um pagamento sem valor representado permanece como saída provisória a classificar. Se uma fatura com composição atestada na mesma moeda ainda tiver saldo não alocado, o pagamento bancário sem vínculo fica no inventário de qualidade como `PAYMENT_RESIDUAL_LINK_UNPROVEN`. É preciso comprovar sua relação antes de somá-lo ao residual potencialmente concorrente. Essa contenção evita agregar as duas fontes como despesa definitiva e pode adiar um pagamento não relacionado se a evidência de conta/fatura ainda faltar. Quando só parte de um pagamento confirmado for representada, o excedente permanece provisório na data bancária. Pagamentos antecipados, parciais e em atraso conservam suas datas efetivas no extrato.

## Indicadores, filtros, cards e Sankey

| Indicador | Regra |
| --- | --- |
| Receitas efetivas | Salários + demais receitas confirmadas + proventos, com reversões oficiais assinadas |
| Consumo líquido | Despesas de consumo, encargos financeiros elegíveis e residual elegível − créditos/estornos comprovados |
| Aportes brutos, retiradas e devoluções | Grupos separados. Aporte líquido = aporte bruto − resgates/vendas − devoluções de capital. Proventos permanecem nas receitas |
| Entradas e saídas ajustadas | Soma assinada dos fatos incluídos na direção correspondente, incluindo suas pendências elegíveis e ajustes |
| Resultado disponível | Entradas ajustadas − saídas ajustadas |
| Capacidade de poupança | Receitas efetivas − despesas de consumo líquidas |
| Taxas de investimento, consumo e poupança | Cada numerador dividido pelas receitas efetivas. Denominador ausente, zero ou negativo torna a taxa `NOT_APPLICABLE`. Os valores retornados são razões decimais, sem conversão de moeda |
| Exclusões, supressões e qualidade | Totais e contagens por disposição, valores bancários brutos e ignorados por direção, vínculos em revisão e limitações da coleta |

`start` e `end` são datas civis inclusivas ISO. O relógio configurado do aplicativo fornece a data de referência. Para observações que incluem horário, vale o dia civil declarado pela origem. A projeção não desloca datas de fatura para outro fuso. Compras apropriadas em outro mês conservam a data original. Fatos com data futura conhecida não entram na visão realizada antes da data de referência. A projeção inclui períodos mensais, anuais ou personalizados, agrupamento opcional, instituição/conexão, conta/cartão, categoria/subcategoria pelos IDs ou rótulos, ticker, natureza e moeda. `currency=all` retorna moedas separadas. Uma conta/cartão importado exige o escopo de conexão para evitar colisão de IDs. A categoria ausente pode ser filtrada com `__missing__`.

Os futuros cards podem consultar `currencies`, `by_group` e `hierarchy`. A hierarquia entrega totais de categoria e subcategoria, denominador explícito e parâmetros de drill-down. O Sankey terá como fonte as mesmas parcelas assinadas, a distinção entre aporte e consumo e o resultado disponível. Déficit, superávit, receita ausente e consumos negativos ficam explicitamente representáveis. Um recurso de balanceamento visual continuará identificado como tal na futura interface. Os limites de apresentação de hierarquia e amostras informam truncamento/contagem, sem reduzir os totais.

## API e prévia financeira

| Endpoint sob `/api/v2/open-finance/` | Comportamento |
| --- | --- |
| `GET adjusted` | Consulta a projeção `FINANCE-ADJUSTED/1` com datas, filtros, totais por moeda, meses, hierarquia, fatos paginados e qualidade |
| `GET reconciliation/links` | Pagina as revisões confirmadas e revertidas, cursor `before` |
| `POST reconciliation/candidates` | Sugestões informativas por fonte, com candidatos e distância temporal |
| `POST reconciliation/preview` | Valida a proposta e devolve digest sem gravar |
| `POST reconciliation/confirm` | Confirma proposta e digest com `confirmed: true`, sob transação. Responde com revisão e estado |
| `POST reconciliation/reverse` | Reverte uma revisão existente, com confirmação e motivo |
| `POST classification/financial-preview` | Retorna impacto direto da Fase 1 e resultados ajustados antes/depois no mesmo snapshot. Aceita escopo de projeção adicional. O `financial_digest` valida a evidência usada na simulação |
| `POST classification/apply` | Mantém o contrato anterior e admite `financial_digest` e o mesmo escopo de projeção para reverificar a prévia ajustada. Alteração financeira no snapshot invalida o digest |

As operações de conciliação exigem sessão do proprietário e a proteção CSRF para escrita. A consulta ajustada usa o acesso de proprietário vigente em Open Finance. Os endpoints de classificação preservam precedência manual e replay. A futura exposição ao ChatGPT pode ser feita por contrato aditivo de leitura. As ferramentas MCP, `finance_get_summary`, OAuth, escopos, extrato, indicadores legados e as projeções existentes mantêm suas semânticas.

## Cenários e provas sintéticas

| Cenário | Resultado verificado |
| --- | --- |
| A — Fluxo mensal | Bruto R$ 111.000 de entradas e R$ 107.000 de saídas. Ignorados R$ 85.000 de cada lado e R$ 6.000 de liquidação bancária suprimida. Receita R$ 26.000, consumo R$ 14.000, aportes R$ 8.000, saídas ajustadas R$ 22.000, resultado R$ 4.000 e capacidade de poupança R$ 12.000. Taxas de investimento 30,77%, consumo 53,85%, poupança 46,15% |
| B — Anual | Bruto R$ 1.860.000 de entradas e R$ 1.800.000 de saídas. A projeção apurou R$ 240.000 de receitas, R$ 180.000 de consumo e R$ 60.000 de resultado. Em outubro a exclusão foi de R$ 1.620.000 só nas entradas, e em novembro só nas saídas. O efeito assimétrico alterou o resultado ajustado em relação ao bruto de cada mês, sem contrapartida fabricada. Payloads e saldos de origem comparados antes/depois |
| C — Fatura incompleta | Para total elegível de R$ 5.000, os resíduos foram R$ 5.000, R$ 1.500, R$ 500 e zero, sempre com R$ 5.000 apropriados. Pagamentos antecipado, parcial e em atraso permaneceram em seus meses. Com saldo anterior, refinanciamento, encargos e crédito, somente R$ 3.500 foram elegíveis no cenário adicional. Um residual negativo provocou alerta de qualidade |
| D — Registro manual | R$ 4.000 antes da confirmação, R$ 2.000 conciliados como um fato com categoria manual, R$ 4.000 após a reversão. Os dois registros e o evento do diário foram preservados. Alocação parcial respeitou o limite disponível, dois previews concorrentes produziram um sucesso e um conflito, e um registro apenas previsto ficou fora do realizado |

A matriz automatizada cobre também doze parcelas nos respectivos vencimentos, pagamento acima do valor alocado, cancelamento, IOF, principal refinanciado, reação a uma conta única, exclusão sem reaparecer pelo diário, qualidade, múltiplas moedas, receitas negativas, aportes líquidos, reconhecimento por data do cartão, revisão concorrente e invariantes da prévia. Os testes `test_open_finance_adjusted.py` contêm dados e asserts reproduzíveis.

## Desempenho e validação

O benchmark gera três contas, dois cartões, faturas parcialmente detalhadas, classificação histórica, automáticos recorrentes, residual e conciliação previamente confirmada. As medições foram feitas em Windows, com Python 3.10 e SQLite local. O pico de RSS é do processo, cumulativo ao longo das três execuções e inclui as fixtures. O número de comandos do SQLite inclui o snapshot e a leitura de evidências.

| Volume | Recursos | Decisões | Consulta | Prévia | Comandos SQLite consulta / prévia | Pico RSS |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Um mês | 1.002 | 584 | 0,120 s | 0,143 s | 19 / 31 | 41,5 MiB |
| Doze meses | 12.024 | 7.008 | 1,449 s | 1,746 s | 19 / 31 | 102,5 MiB |
| Trinta e seis meses | 36.072 | 21.024 | 4,587 s | 6,379 s | 19 / 31 | 227,4 MiB |

O ensaio inicial excedeu o orçamento legado de 3 s na consulta de 36 meses. A prévia inicial também atingiu o limite de candidatos por ler a conexão inteira. A projeção passou a ter orçamento próprio de 10 s e a prévia aplica filtros SQL equivalentes de conta, produto, moeda e direção conhecida antes do matcher. A contagem constante de comandos nos volumes medidos demonstra que a leitura não executa uma consulta por movimento. A chave existente de recursos por conexão, tipo e conta sustenta a captura, e a migration adiciona índices de origem/destino aos vínculos. O custo de CPU e memória ainda cresce com o escopo capturado. As projeções carregam evidência cruzada mesmo fora da página ou do mês para preservar a conciliação. O limite explícito de 60 mil linhas por leitura de fonte e o orçamento de consulta produzem erro auditável quando excedidos.

Esses números não caracterizam um Raspberry Pi 4. Antes de tornar a projeção o padrão visual em hardware semelhante ao de produção, medir picos de latência e memória com a distribuição de contas, períodos e faturas autorizada. Reproduzir a medição com `python tests/benchmark_open_finance_adjusted.py` em ambiente isolado.

| Verificação | Resultado |
| --- | --- |
| Referência da Fase 1 | 382 casos Python no Windows, 378 aprovados e 4 omitidos. Subconjunto Linux de 12 aprovados. Oito scripts de navegador, 100 iterações de estresse e seis verificações MCP aprovados |
| Fase 2, Windows | **402 testes em 39 módulos, 398 aprovados e quatro omitidos por requisito de keyring POSIX**. Inclui 20 testes novos em `test_open_finance_adjusted.py`. A suíte foi repetida sobre o commit candidato |
| Fase 2, Linux ARM64 isolado | **32 aprovados**. São os 20 testes da projeção, oito do contrato de classificação e migração e quatro de keyring. Subconjunto executado no runtime 0.1.43 com fonte e migrations em volumes de leitura e sem rede |
| Navegador | **Oito scripts de regressão aprovados**. Os testes integrados Python com navegador também estão incluídos na suíte de 402 casos |
| Concorrência e MCP | **100/100 iterações C6R aprovadas** e **6/6 verificações MCP aprovadas**. O teste adicional de confirmação concorrente, incluído nos 20 novos, preservou a capacidade de alocação |
| Migração e compatibilidade | Schema 17 restaurado com código da Fase 1 e runtime ARM64. A mesma fonte rejeitou o schema 18, como esperado. Verificações de configuração/empacotamento passaram na suíte existente. Nenhuma imagem de distribuição nova foi construída |
| Falhas intermediárias corrigidas | Os primeiros testes identificaram a falta do ID de evidência no residual e a divergência entre tuplas Python e arrays do contrato JSON. A conferência do commit também identificou diferença de finais de linha no SQL novo e um ensaio Linux leu a cópia enquanto o hash era corrigido. A migration normalizada no commit foi revalidada no Windows e no Linux |
| Limitações ambientais | Não houve execução integral da suíte no Linux. Os ensaios ARM64 usaram emulação. Não houve execução no Raspberry Pi 4 ou homologação com históricos de produção |

Os módulos da suíte Python são executados em processos separados. O audit hook da suíte de coleta automática limita o SQLite à sua própria pasta de fixtures e, se carregado no mesmo processo das demais suítes, interferiria no isolamento. A referência de schema 10 do Gate B é o commit `62fb50e`, conforme o workflow do repositório.

## Migração, integridade e recuperação

A migration `018_finance_projection_links.sql` acrescenta o histórico, uma view da revisão vigente e índices de origem/destino. Os hashes 001–017 permanecem iguais. O SHA-256 dos bytes no commit para a migration 018 é `57d6b39e3be61ba7c8d4fd8a55077ac70243eb99de662f3742b2ac14dc3b2202`. A referência de versão do add-on e seus manifests permanecem os mesmos.

As fixtures verificaram instalação vazia, upgrade 17→18, upgrade 16→17→18, caminhos históricos e repetição idempotente. Também verificaram `integrity_check` e `foreign_key_check`, os eventos financeiros, a identidade das observações, os payloads e as categorias. Uma execução isolada do runtime ARM64 com a fonte efetiva da Fase 1 aceitou o SQLite sintético em schema 17 e rejeitou o schema 18. Portanto, para rollback, restaurar o par **fonte/artefato anterior compatível + backup SQLite do schema 17**. Validar antes o backup quiescente ou online, histórico de migrations, integridade, saldos observados e contagem de eventos. Por operação individual, reverter o vínculo pelo histórico preserva as demais revisões. A recuperação que perde eventos após o corte exige conciliar essas alterações antes de restaurar.

## Limitações e decisão

- Os dados do provedor disponibilizam vencimento, total e alguns encargos/pagamentos. Não comprovam sozinhos saldo anterior, principal refinanciado ou todos os créditos. A composição e a liquidação não são inferidas por valor. A projeção mantém o inventário de qualidade, a cobertura parcial e a contingência descrita neste relatório.
- Correspondência automática, links cross-currency por conversão, reclassificação em fornecedor de custódia, semântica automática de cashback/chargeback e disponibilidade do histórico real dependem de evidência e aprovação. Reversões oficiais e estornos confirmados já têm representação.
- Para a Fase 3, permanece a troca coordenada dos indicadores, as ações rápidas de classificação, a criação de regra a partir de seleção, um editor avançado, terminologia mais simples, a distinção visual entre impacto direto e ajustado e a navegação dos cards para a Central. A proteção manual por snapshot completo permanece vigente. A eventual proteção por atributo exige decisão posterior.
- **GO para revisão e desenvolvimento isolado da Fase 3 após autorização explícita.** As limitações de origem não impedem integrar a interface sobre o contrato, mas impedem homologar a projeção como visão padrão em produção sem amostra autorizada dos casos de fatura, calibração de fallback e medições no hardware alvo.

## Inventário

- `finance-v17/migrations/018_finance_projection_links.sql`
- `finance-v17/src/finance_v2/migrations.py`
- `finance-v17/src/finance_v2/open_finance_adjusted.py`
- `finance-v17/src/finance_v2/open_finance_adjusted_facts.py`
- `finance-v17/src/finance_v2/open_finance_adjusted_sources.py`
- `finance-v17/src/finance_v2/open_finance_classification_admin.py`
- `finance-v17/src/finance_v2/open_finance_http.py`
- `finance-v17/src/finance_v2/open_finance_query.py`
- `finance-v17/src/finance_v2/open_finance_reconciliation.py`
- `finance-v17/src/finance_v2/open_finance_recovery_checks.py`
- `tests/auto_sync/test_sqlite_validation.py`
- `tests/benchmark_open_finance_adjusted.py`
- `tests/test_full_coverage.py`
- `tests/test_gate_b.py`
- `tests/test_gate_c1.py`
- `tests/test_open_finance_adjusted.py`
- `tests/test_open_finance_classification_contract.py`
- `tests/test_santander_binding_recovery.py`
- `tests/test_snaptrade_036.py`
- `docs/FINANCE_V17_FASE_2_RELATORIO.md`.
