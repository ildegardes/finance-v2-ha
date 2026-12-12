# Finance V17 Fase 4.9 — Matriz de verificação

| Requisito | Evidência sintética | Verificação operacional |
| --- | --- | --- |
| FIN-04.01 | Consumo único por par conciliado, restituição na reversão e preservação dos eventos na migração 23. | Comparar fatos e vínculos com o snapshot pré-atualização. |
| FIN-04.02 | Nó de déficit e conservação sem entrada bancária fictícia. | Conferir competência, resultado e memória de cálculo. |
| FIN-04.03 | Caixa líquido conserva entradas e saídas observadas. | Conferir valores negativos e grupos usados na fórmula. |
| FIN-04.04 | Drill-down, navegação por teclado, cálculo e origem em teste de navegador. | Percorrer seis vistas com a mesma competência. |
| FIN-04.05 | Diagnósticos, candidatos e vínculos testados sob o mesmo snapshot. | Conferir cobertura e revisão de ambiguidades. |
| FIN-04.06 | Compras, créditos, ciclos e fatura sem supressão duplicada. | Conferir cartão, parcela e fatura na origem. |
| FIN-04.07 | Duas ordens de chegada e mudança de PENDING para POSTED. | Conferir recálculo durante coleta já autorizada. |
| FIN-04.08 | Investimento, contraparte, taxa indicada e data de liquidação separados. | Ampliar evidências com extratos quando disponíveis. |
| FIN-04.09 | Transferência de fronteira bilaterada no recorte integral e unilateral no parcial. | Conferir as duas pernas e o motivo da exclusão. |
| FIN-04.10 | Hierarquia dinâmica, inclusive categoria textual sem ID. | Comparar receitas em econômico, caixa e comparação. |
| FIN-04.11 | Ocorrência variável mantém diferença, conta e previsão da série. | Revisar comprovante e competência. |
| FIN-04.12 | Visão Geral mostra a fórmula local e dá acesso à projeção canônica. | Conferir manual, previsto e realizado. |
| FIN-04.13 | Associação, conflito de vigência, idempotência em paralelo, revogação e paridade. | Atestar instrumentos somente em ação autorizada. |
| FIN-04.14 | Diferença de um dia preserva as datas oficiais e os escopos de totais. | Conferir calendário e datas dos dois ciclos. |
| FIN-04.15 | Baixa local identificada pelo tipo de pagamento; vinculação bancária tem evidência independente. | Confirmar extrato quando disponível. |
| FIN-04.16 | Categoria e aliases de vínculo anterior sugerem ocorrência variável para revisão. | Conferir compatibilidade de beneficiário e evidência. |
| FIN-04.17 | Capacidade por fonte, alocação parcial, residual, moeda e cronologia. | Conferir pagamentos excedentes e próximos ciclos. |
| FIN-04.18 | Estrutura possível, evidência insuficiente e confirmação tratadas separadamente. | Verificar proposta contra o comprovante original. |
| FIN-04.19 | Contrato e autorização verificados em teste de servidor. | **BLOCKED para reexecutar a confirmação histórica**. Ferramenta e escopo anunciados na leitura atual. A tentativa histórica não foi registrada. Uma confirmação real exige nova autorização. |
| FIN-04.20 | Datas, valores e flags de escopo de cada perna no vínculo. | Conferir recortes integral e parcial. |
| FIN-04.21 | Eventos, motivos, alternativas e impacto não alocado têm contagens próprias. | Verificar repetição e cobertura de fontes. |
| FIN-04.22 | Operações internas da corretora separadas da necessidade de contraparte bancária externa. | Confirmar ajustes desconhecidos com documentação. |
| FIN-04.23 | Prévia individual e lote, rejeição por termos faltantes e conservação em moeda original. | Conferir extratos das duas pernas e custos documentados. |
| FIN-04.24 | Evidência patrimonial com posição reportada e trilha por moeda também na projeção diagnóstica. | Conferir qualidade, posição e cobertura internacional. |
| FIN-04.25 | Bloqueio de estorno isolado, recomposição em lote e reversão coordenada. | Preservar o bloqueio quando os componentes não estiverem comprovados. |
| FIN-04.26 | Mesmo evento de provedor com IDs distintos fica em revisão e compra igual legítima permanece. | Conferir reimportações e casos sem identificador. |
| FIN-04.27 | Fatura local, total oficial e compras itemizadas separados; diferença sem efeito automático. | Conferir residual documentado. |
| FIN-04.28 | Três pernas de portabilidade, ausência de origem e salários repetidos testados. | Confirmar titularidade, natureza e extrato. |
| FIN-04.29 | Operação, liquidação, preço, quantidade e taxa registrados quando observados. | Classificar principal, provento e tributo com comprovante. |

Testes de referência em `test_finance_phase49`, `test_finance_reconciliation_audit`, `test_finance_phase35_batch`, `test_finance_phase36_integrity`, `test_finance_sankey`, `test_finance_sankey_ui` e `test_gate_c6r`. Os cenários são sintéticos. As evidências de runtime, concorrência e desempenho por arquitetura ficam nos artefatos da CI.

O gate de desempenho compara, com a mesma arquitetura e fixture, p95 da candidata e da base em consultas repetidas e concorrentes. A tolerância admite o maior valor entre 50% e 35 ms acima da base para acomodar a variabilidade dos runners. Os perfis registram p50, p95, p99, RSS, I/O quando disponível e erros. A avaliação no Raspberry Pi e com dados reais permanece pendente da instalação manual e da autorização do titular.

[Procedimentos, contratos e rollback](FINANCE_V17_FASE_4_9.md)
