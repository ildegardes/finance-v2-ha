# Finance V17 · Diagnóstico da Fase 3.6

## Causas confirmadas no código e em dados sintéticos

- **Estorno e fatura paga.** A parcela do pagamento suprimida no caixa depende da cobertura dos componentes da fatura. Um crédito novo na própria fatura reduzia essa cobertura e reintroduzia R$ 464,39 em saídas pendentes no cenário de referência. A prévia agora simula o efeito, identifica o pagamento já conciliado, discrimina o valor por vínculo e bloqueia a confirmação quando a redução fica sem explicação. A leitura expõe `BILL_PAYMENT_COVERAGE_GAP` se um vínculo confirmado perder cobertura por outro caminho.
- **Cartão externo.** Sem compras observáveis, faltava uma forma de distinguir pagamento identificado de despesa detalhada. A confirmação explícita aceita pagamento de cartão classificado e estimativa residual. Na simulação de R$ 1.000, R$ 600 de compras cobertas deixam R$ 400 de estimativa. Com R$ 1.000 de compras cobertas, a estimativa zera.
- **Vários créditos parciais.** A simulação isola o estado `UNKNOWN` da compra original. Classificar o original e revisar os candidatos permite manter vínculos individuais, inclusive mais de um para a mesma compra, com teto acumulado.
- **Ocorrência recorrente.** A posição lógica da ocorrência e a data da compra estavam acopladas. Em novembro, a alteração de 30/11 para 10/11 pode trocar a fatura. A operação exige o valor persistido de R$ 55,90 no cenário sintético e rejeita a expectativa de R$ 59,90. A série, as posições anteriores e o marcador de exclusão permanecem identificáveis.
- **Paridade manual/importada.** A busca de candidatos de R$ 22,45 pode comparar a data de competência ao dia da compra. Agora usa a data da compra na comparação e apresenta ambas as datas. A apropriação permanece na competência aplicável.
- **Identidade SnapTrade.** O identificador de instrumento era insuficiente para distinguir vários fatos econômicos sobre o mesmo papel. A referência de atividade é independente e estável, sem publicar o identificador bruto. Descrições do provedor são dados não confiáveis para fins de interpretação.
- **Cobertura de classificações.** A ausência de merchant e de evidência específica, os históricos conflitantes e o contexto produto/conta/direção limitam sugestão. Alias confirmados e a normalização contextual das parcelas ampliam a evidência. Intermediadores genéricos e pessoas com finalidades diferentes continuam sujeitos a revisão.

## Evidência externa e hipóteses em aberto

- A operação real de 19 regras foi relatada com prévia elegível e posterior `NOT_RECORDED`. Esse retorno comprova a ausência do registro daquele replay. A causa exata da recusa do cliente permanece sem reprodução autorizada. O Finance mantém seu fluxo administrativo autenticado.
- A devolução parcial, o atraso de detalhes de cartões, as coberturas por instituição e as sugestões para os estabelecimentos específicos precisam ser conferidos na instalação autorizada. Os testes desta fase empregam valores e entidades sintéticos.
- A associação de imposto a dividendos precisa de atividade observável e identidade contextual. A cobertura do provedor varia por conexão e produto. [Pluggy · Transaction retrieval](https://docs.pluggy.ai/en/reference/transaction/transactions-retrieve) · [Pluggy · Open Finance e conexão direta](https://v2.docs.pluggy.ai/en/docs/connections/open-finance-vs-direct-fields) · [SnapTrade · Account transactions](https://docs.snaptrade.com/reference/Account%20Information/AccountInformation_getAccountTransactions)

## Critério para poker

Enquanto houver apenas PIX, preserve `ADJUSTMENT` e o efeito em caixa. Um futuro contrato pode receber `session_id`, moeda, identidade da partida, instante e referência da evidência. Registre cacife, compra adicional e devolução de principal como movimentos de principal. Vincule transferências entre jogadores à liquidação comprovada. Registre ganho ou perda realizados somente com a liquidação e o principal reconciliados. A soma líquida de PIX é insuficiente para inferir o resultado de uma partida.

