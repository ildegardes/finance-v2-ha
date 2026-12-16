# Finance V17 Fase 4.10 — Matriz de verificação

PASS indica evidência técnica no escopo descrito. PARTIAL indica verificação operacional incompleta. BLOCKED identifica dependência de política externa. A homologação no HAOS permanece com o titular.

| Requisito | Estado | Evidência técnica | Verificação operacional |
| --- | --- | --- | --- |
| FIN-04.01 | PASS | Consumo único por par conciliado, restituição na reversão e preservação dos eventos na migração 23. | Comparar fatos e vínculos com o snapshot pré-atualização. |
| FIN-04.02 | PASS | Nó de déficit e conservação sem entrada bancária fictícia. | Conferir competência, resultado e memória de cálculo. |
| FIN-04.03 | PASS | Caixa líquido conserva entradas e saídas observadas. | Conferir valores negativos e grupos usados na fórmula. |
| FIN-04.04 | PASS | Drill-down, navegação por teclado, cálculo e origem em teste de navegador. | Percorrer seis vistas com a mesma competência. |
| FIN-04.05 | PASS | Diagnósticos, candidatos e vínculos testados sob o mesmo snapshot. | Conferir cobertura e revisão de ambiguidades. |
| FIN-04.06 | PASS | Compras, créditos, ciclos e fatura sem supressão duplicada. | Conferir cartão, parcela e fatura na origem. |
| FIN-04.07 | PASS | Duas ordens de chegada e mudança de PENDING para POSTED. | Conferir recálculo durante coleta já autorizada. |
| FIN-04.08 | PASS | Investimento, contraparte, taxa indicada e data de liquidação separados. | Ampliar evidências com extratos quando disponíveis. |
| FIN-04.09 | PASS | Transferência de fronteira bilaterada no recorte integral e unilateral no parcial. | Conferir as duas pernas e o motivo da exclusão. |
| FIN-04.10 | PASS | Hierarquia dinâmica, inclusive categoria textual sem ID. | Comparar receitas em econômico, caixa e comparação. |
| FIN-04.11 | PASS | Ocorrência variável mantém diferença, conta e previsão da série. | Revisar comprovante e competência. |
| FIN-04.12 | PASS | Visão Geral mostra a fórmula local e dá acesso à projeção canônica. | Conferir manual, previsto e realizado. |
| FIN-04.13 | PASS | Associação, conflito de vigência, idempotência em paralelo, revogação e paridade. | Atestar instrumentos somente em ação autorizada. |
| FIN-04.14 | PASS | Diferença de um dia preserva as datas oficiais e os escopos de totais. | Conferir calendário e datas dos dois ciclos. |
| FIN-04.15 | PASS | Baixa local identificada pelo tipo de pagamento; vinculação bancária tem evidência independente. | Confirmar extrato quando disponível. |
| FIN-04.16 | PASS | Categoria e aliases de vínculo anterior sugerem ocorrência variável para revisão. | Conferir compatibilidade de beneficiário e evidência. |
| FIN-04.17 | PASS | Capacidade por fonte, alocação parcial, residual, moeda e cronologia. | Conferir pagamentos excedentes e próximos ciclos. |
| FIN-04.18 | PASS | Estrutura possível, evidência insuficiente e confirmação tratadas separadamente. | Verificar proposta contra o comprovante original. |
| FIN-04.19 | BLOCKED | Contrato e autorização verificados em teste de servidor. | **BLOCKED para reexecutar a confirmação histórica**. Ferramenta e escopo anunciados na leitura atual. A tentativa histórica não foi registrada. Uma confirmação real exige nova autorização. |
| FIN-04.20 | PASS | Datas, valores e flags de escopo de cada perna no vínculo. | Conferir recortes integral e parcial. |
| FIN-04.21 | PASS | Eventos, motivos, alternativas e impacto não alocado têm contagens próprias. | Verificar repetição e cobertura de fontes. |
| FIN-04.22 | PASS | Operações internas da corretora separadas da necessidade de contraparte bancária externa. | Confirmar ajustes desconhecidos com documentação. |
| FIN-04.23 | PASS | Prévia individual e lote, rejeição por termos faltantes e conservação em moeda original. | Conferir extratos das duas pernas e custos documentados. |
| FIN-04.24 | PASS | Evidência patrimonial com posição reportada e trilha por moeda também na projeção diagnóstica. | Conferir qualidade, posição e cobertura internacional. |
| FIN-04.25 | PASS | Bloqueio de estorno isolado, recomposição em lote e reversão coordenada. | Preservar o bloqueio quando os componentes não estiverem comprovados. |
| FIN-04.26 | PASS | Mesmo evento de provedor com IDs distintos fica em revisão e compra igual legítima permanece. | Conferir reimportações e casos sem identificador. |
| FIN-04.27 | PASS | Fatura local, total oficial e compras itemizadas separados; diferença sem efeito automático. | Conferir residual documentado. |
| FIN-04.28 | PASS | Três pernas de portabilidade, ausência de origem e salários repetidos testados. | Confirmar titularidade, natureza e extrato. |
| FIN-04.29 | PASS | Operação, liquidação, preço, quantidade e taxa registrados quando observados. | Classificar principal, provento e tributo com comprovante. |
| FIN-04.30 | PASS | Mesmo nome, cartão e valor com categorias originais distintas. Precedência por evidência, finalidade provisória, proteção manual e marco de importação. | Verificar disponibilidade dos sinais nas conexões reais. |
| FIN-04.31 | PASS | Auditoria com 2.050 movimentos, busca, paginação estável, paridade REST/MCP e rejeição de snapshot vencido. Patch separado de categoria. | Conferir após a atualização manual. |
| FIN-04.32 | PARTIAL | Descoberta, escopos, prévia, confirmação, recibo, idempotência e reversão testados em sandbox. 110 definições anteriores e três extensões. | Confirmação efetiva depende da autorização e da política do conector. |
| FIN-04.33 | BLOCKED | Contrato e registro de confirmação verificados. A rejeição histórica do conector é externa ao backend. | Resolução depende de nova confirmação oficial autorizada e registrada. |
| FIN-04.34 | PARTIAL | Duas remessas bilaterais sintéticas, distinção de ativo e caixa, moedas originais e reversão em lote. | Confirmação produtiva depende do conector e autorização específica. |
| FIN-04.35 | PARTIAL | MANUAL_IMPORT pendente exige associação válida, impede confirmação após revogação e preserva consumo, receitas e aportes. | Validar candidatos reais e executar apenas após autorização específica. |
| FIN-04.36 | PARTIAL | Estorno isolado bloqueado, recomposição por componentes e reversão coordenada. | Somente base de fatura comprovada pode permitir recomposição. |
| FIN-04.37 | PARTIAL | Seis faturas sintéticas vinculadas com residual explicado e sem alocação adicional. | Conferir as seis ocorrências privadas após a atualização. |
| FIN-04.38 | PARTIAL | Seis vistas, Visão Geral, paridade, concorrência e comparação de p95 no workflow. | Medir 1, 12 e 36 meses, memória, I/O e estabilidade em ARM64 físico. |
| FIN-04.39 | PARTIAL | Schema 23 preservado. CI qualifica AMD64/ARM64 nativos e a pipeline de release verifica a versão empacotada. | Homologação real e verificação de rollback seguem após instalação manual. |

Os testes reutilizam os perfis da Fase 4.9. A comparação de p95 usa consultas e fixtures iguais em 1, 12 e 36 meses. O orçamento admite o maior valor entre 50% e 35 ms acima da base. Os artefatos da CI registram p50, p95, p99, RSS, I/O quando disponível e falhas de concorrência.

[Procedimento, contratos e rollback](FINANCE_V17_FASE_4_10.md)
