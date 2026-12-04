# Finance V17 · Operação da Fase 3.5

## Integridade e acesso

Consulte `GET /api/v2/health` e confira se o banco está íntegro, o schema esperado e aplicado são 22 e as migrações estão em dia. Confira a versão em `finance_get_management_context` e consulte `tools/list` com a credencial autorizada. A lista varia conforme os escopos do cliente. No navegador, abra **Open Finance → Movimentações → Classificação financeira**. Em **Visão geral**, registre o período, as moedas, os totais ajustados, as pendências, a cobertura e os vínculos existentes antes da homologação.

## Conciliação em massa

1. Selecione o período e abra **Conciliar em massa**. Declare as contas e os cartões de mesma titularidade e revise a tolerância em dias. Os candidatos podem ocupar várias páginas.
2. Selecione os vínculos comprovados e simule o lote. Revise a modalidade, a origem, a contrapartida, as rejeições, as exclusões e o impacto por moeda. A lista da prévia é paginada e o resumo representa toda a seleção.
3. Marque a confirmação explícita e guarde o ID apresentado. Abra **Consultar auditoria** para revisar os eventos. No MCP, procure pelo ID ou pela chave da operação se a resposta da confirmação se perder.
4. Consulte novamente a projeção com o escopo da prévia. Se o snapshot tiver mudado antes da confirmação, gere outra prévia e revise os itens.
5. Para reverter, selecione os vínculos a partir da auditoria, informe o motivo e simule. Compare a projeção resultante antes da confirmação.

Para faturas pagas por outra instituição, a sugestão exige titularidade declarada, débito bancário, crédito no cartão e vínculo observável do crédito com a fatura. Pagamentos excedentes ficam pendentes na parte sem cobertura. Um PIX recebido seguido de aplicação automática pode aparecer com evidência contextual e permanece sem contrapartida formal.

## Regras, remessas e rendimentos

Em **Cadastrar regras em massa**, informe as definições do contrato MCP com a revisão esperada, simule e revise sobreposições e contagens POSTED e PENDING. A confirmação vale para importações subsequentes. A reversão cria revisões sucessoras. Para revisar grupos históricos, use **Classificação em massa** e mantenha os registros protegidos.

Para uma remessa, informe a movimentação bancária, a atividade de caixa da corretora, os valores e moedas originais e a evidência bilateral. A taxa efetiva divide a origem pelo destino. A apropriação considera a remessa confirmada como aporte externo. A negociação subsequente continua no histórico da carteira.

Em **Informar contrapartidas e evidências**, use o contrato de propostas para uma remessa, uma atribuição composta de estorno ou uma transferência de saldo externo. Para o saldo externo, a indicação de cobertura parcial registra apenas a perna bancária e preserva a classificação anterior. O saldo do intermediário, a despesa realizada e o lucro continuam indeterminados até a revisão de um extrato ou comprovante correspondente.

Em **Patrimônio → Proventos internacionais**, revise os dividendos observados, retenções identificadas, ajustes, taxas e movimentos ainda indeterminados. A taxa de câmbio e a data de apresentação são independentes dos montantes originais. A coincidência percentual, por si só, não identifica imposto.

## Categorias

Use **Organizar categorias** para simular nome, ativação e ordem ou reverter o último evento compatível. Revise as referências da prévia e guarde o número do evento. A criação de subcategorias permanece disponível na Central. A classificação histórica conserva o identificador e a decisão armazenada.

## Projeção e denominadores

As receitas efetivas somam salários, outras receitas e proventos incluídos. Consumo líquido corresponde ao consumo bruto menos créditos atribuídos ao consumo por evidência. Resultado disponível corresponde ao total de entradas ajustadas menos o total de saídas ajustadas. Capacidade de poupança corresponde às receitas efetivas menos o consumo líquido. Aportes líquidos subtraem resgates e restituições de capital dos aportes brutos. As taxas de investimento, consumo e poupança dividem o numerador correspondente pelas receitas efetivas quando positivas. Cada moeda é calculada separadamente.
