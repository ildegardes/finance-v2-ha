# Finance V17 · Matriz de requisitos da Fase 3.6

Referência `0.1.50-open-finance.1` no commit `2ba77fe15ccfe1fe47a38ce17f83e76bd1a4788c`. A implementação e as evidências usam base sintética. A validação com a instalação física depende do titular.

| Requisito | Resultado técnico isolado | Evidência ou condição restante |
| --- | --- | --- |
| FIN-03.11 · P0 | GO | Crédito na mesma fatura explica e bloqueia R$ 464,39 de ressurgimento em pendências. Fatura posterior e composição confirmada permitem atribuição segura. |
| FIN-03.10 · P0 | GO | Vínculo explícito, estimativa residual após detalhamento, reversão auditada e proibição de reutilizar a mesma perna. Fatura externa sem identidade importada exige revisão explícita ao vincular novo detalhe. |
| FIN-07.3 · P0 | GO | Grupo de créditos sugere candidato contextual e exige classificação da compra original. A alocação existente limita o acumulado ao valor original e conserva cada vínculo. |
| FIN-01.2 · P0 | GO para edição e exclusão funcional | Compra, posição recorrente e ciclo da fatura têm papéis distintos. Excluídos ficam fora do fluxo e o marcador `DELETED` preserva identidade e impede regeneração. Expurgo físico de registro auditado permanece fora do contrato. |
| FIN-14.1 · P0 | GO | Reconciliação dos fatos por moeda, resultado e ponte de caixa. Assinatura manual/importada aparece uma vez após conciliar e retoma o estado anterior após reversão. |
| FIN-02.1 · P1 | GO isolado | A titularidade é explícita. Ausência de contraparte significa ausência observada nas contas conectadas. |
| FIN-02.2 · P1 | GO isolado | Salário, transferência e ajuste têm atribuições distintas. Regressões cobrem a preservação de receita e resultado. |
| FIN-03.8 e 03.9 · P1 | GO isolado | Cobertura declarada, resíduos e componentes de fatura mantêm explicação por moeda. A diferença continua pendente quando faltam bases confiáveis para atribuí-la. |
| FIN-07.1 e 07.2 · P1 | GO isolado | Motivos de tarifa/compra e critérios de elegibilidade preservados. Originais incertos ficam na revisão. |
| FIN-07.4 · P1 | GO isolado | Critério de microcrédito limitado por moeda e teto. Divergência compatível com arredondamento é evidência de revisão. |
| FIN-04.2.1 · P1 | GO isolado | A atividade SnapTrade tem identidade opaca estável separada do ativo. |
| FIN-04.3.1 · P1 | GO isolado | Retenção e ajuste usam conta, ativo, data e moeda. Sinais incertos ficam em revisão e a taxa depende do valor observado. |
| FIN-06.1 · P1 | GO servidor isolado | Aprovação, escopos, conflito, replay, reversão e caminho administrativo pelo Finance. A recusa do cliente ChatGPT consta como evidência externa a esse fluxo. |
| FIN-06.2 · P1 | GO parcial | Evidência de regras, alias exato contextualizado, parcelas e MCC quando disponível. Descrição truncada, intermediador genérico e finalidade ambígua exigem confirmação. A cobertura dos grupos reais aguarda homologação operacional. |
| FIN-12.2 · P1 | GO isolado | Taxonomia atômica com reuso e referências temporárias. Reversão arquiva apenas novas entradas sem referências. |
| FIN-12.3 · P1 | GO isolado | Patch por referência e revisão preserva a natureza, participação, fonte, regra, proveniência e notas. Abrange até 2.000 movimentos. |
| FIN-12.4 · P1 | GO isolado | Revisão paginada de finalidades provisórias, prováveis e legadas genéricas sem atualização automática. |
| FIN-12.5 · P1 | Proposta | Veja a proposta abaixo. A criação depende de revisão do titular. |
| FIN-13.1 · P2 | Especificado | A integração de partidas e o cálculo de ganho realizado ficam fora da entrega. |
| FIN-13.2 · P2 | GO parcial | Materialidade por item, grupo e total nas saídas elegíveis em uma moeda. Entradas e prováveis transferências seguem em revisão. |
| FIN-13.3 · P2 | GO parcial | Parcelas contextualizadas e aliases confirmados preservam o detalhamento. Equivalência automática por truncamento ou adquirente segue pendente. |
| FIN-13.4 e FIN-15.1 · P2 | Parcial, com pendências | Relatórios e filas existentes trazem valores, cobertura, estado de finalidade e achados. Priorização multiatributo e uma única visão de qualidade com histórico de latência ficam pendentes. |
| FIN-10.1 | GO isolado | Confirmação exige token, revisão, idempotência e escopo. A regressão cobre atomicidade, replay, rejeição e desfazimento. |
| FIN-11.1 | Gate de performance separado | Consulte o relatório comparativo e a homologação para o estado de liberação. |

## Proposta de taxonomia

| Finalidade | Proposta revisável | Efeito esperado |
| --- | --- | --- |
| Equipamentos empresariais | Trabalho / Equipamentos | Separar aquisição ligada à atividade e preservar natureza e participação atuais. |
| Serviços domésticos | Moradia / Serviços domésticos | Visibilidade de serviços recorrentes contratados para a residência. |
| Manutenção de veículos | Transporte / Manutenção | Separar manutenção, combustível e aquisição. |
| Bagagem e acessórios de viagem | Viagens / Bagagem e acessórios | Evidenciar a finalidade da compra quando conhecida. |
| Hospedagem de lazer | Viagens / Hospedagem de lazer | Separar finalidades de lazer e trabalho. |
| Diárias e indenizações | Ajustes / Diárias e indenizações, após conferir natureza | Mostrar a origem do ajuste e preservar as regras de receita efetiva. |
| Despesas não identificadas | Revisão / Despesa sem finalidade confirmada | Finalidade provisória com retorno à fila de revisão. |

As propostas não foram aplicadas. Quantifique a cobertura por moeda e confira exemplos antes da criação. Use patch histórico com revisão explícita para as transações já classificadas que forem selecionadas.

