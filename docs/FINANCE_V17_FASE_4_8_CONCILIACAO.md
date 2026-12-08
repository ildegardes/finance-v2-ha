# Finance V17 Fase 4.8

A versão `0.1.54-open-finance.1` mantém o schema 22, o add-on regular, a porta 8766 e as 104 definições MCP anteriores. Acrescenta três ferramentas MCP. A atualização exige confirmação manual no Supervisor.

## Auditoria e confirmação

O contrato `FINANCE-RECONCILIATION-AUDIT/1` está disponível no REST em `GET /api/v2/open-finance/reconciliation/audit` e no MCP em `finance_audit_reconciliation`, com escopo `open_finance:read`. A qualidade do Sankey mostra um resumo. A central de conciliação permite navegar pelos candidatos e encaminhar seleções elegíveis para a prévia.

Informe `start` e `end` pela competência financeira. É possível filtrar por moeda, instituição, conta, cartão, categoria, natureza, origem, tipo, situação e confiança. A janela de correspondência entre pagamentos e observações varia de zero a sete dias, com padrão três. Nas compras de cartão, a janela usa a data original e a verificação de ciclo usa o vencimento registrado. A opção `history` inclui fontes históricas disponíveis. Use `page_size` de 25, 50 ou 100 e envie o `snapshot` recebido nas demais páginas. HTTP 409 invalida a coleta inteira. `projection_snapshot` identifica a projeção canônica utilizada para calcular os fatos. Nenhuma coleta de provedor é iniciada pela auditoria.

As sugestões refletem o snapshot atual de ambas as origens. Uma observação pendente pode aparecer para revisão e se tornar elegível quando efetivada. É possível consultar a fila após baixa manual, chegada de uma importação ou nova sincronização. A geração ocorre na leitura com índices em memória e prazo de execução. A trilha persistente começa na confirmação. Cada grupo de alternativas pode exibir até 12 contrapartes, sujeito a limites mais restritos nos agrupadores operacionais. Quando o conjunto é truncado, a auditoria não determina um valor de supressão para ele.

`PREVIEWABLE` permite abrir uma prévia pública ao titular. A confirmação ainda exige autorização e evidência da mesma ocorrência. `REVIEW` e `AMBIGUOUS` preservam as opções e contraindícios. `LINKED` identifica confirmação ativa. `INELIGIBLE` aponta indisponibilidade ou reversão. `hypothetical_net` estima a mudança de entradas menos saídas nos pares exatos não sobrepostos e inteiramente dentro do recorte. Para outros casos consulte o impacto calculado na prévia. `PARTIAL_OR_UNPROVEN` indica cobertura de fontes e de períodos ainda sujeita a verificação. A integridade dos IDs da projeção pode estar balanceada com cobertura parcial.

Use `finance_preview_bulk_reconciliation` para propostas exatas. Para valor ou conta divergente, use `finance_preview_reconciliation_evidence`, com `MANUAL_IMPORT`, as referências importada e manual, o valor importado integral e `manual_evidence` contendo `recorded_amount`, `statement_reference` e `account_verified:true`. A referência do comprovante deve ser opaca e obtida localmente. A conferência precisa comprovar a titularidade da conta, a mesma ocorrência e os valores nas duas origens. Em cartão, confira o cartão, a parcela e o vencimento de ambas as faturas. Encaminhe lotes separados por modalidade.

A prévia mostra fontes, valor registrado, valor observado, contas, diferença e impacto por moeda e categoria. A confirmação usa `finance_confirm_bulk_reconciliation` ou `finance_confirm_reconciliation_evidence` com o pedido original, os dois digests, o token temporário, `confirmed:true` e uma chave de idempotência. As duas origens ficam rastreáveis. A versão conserva as baixas locais e a previsão da série. Para desfazer, use `finance_preview_bulk_reconciliation_undo` seguido de `finance_confirm_bulk_reconciliation_undo`, com a autorização de reversão e os IDs dos vínculos.

O relatório de transferências próprias indica pares completos e pernas isoladas pelo período ou pelos filtros. Confira contrapartes em contas autorizadas, data, moeda, titularidade e componentes. As operações SnapTrade observadas aparecem separadas da projeção de caixa, com data de liquidação e taxa quando informadas pelo provedor. O vínculo multimoeda continua exigindo evidência de ambos os montantes e das taxas comprovadas. Ocorrências recorrentes mostram previsão, baixa local, conta e competência. No caso de cartão, use o ciclo e a baixa da fatura como evidência separada da previsão.

## Validação operacional após a atualização manual

1. Crie um backup do Finance V17 instalado e anote o ID, a versão anterior e o estado das sincronizações. Guarde o backup e a chave de recuperação em local privado. Recarregue a loja do Supervisor, confirme a versão oferecida para `8327184f_finance_v17` e atualize manualmente.
2. Verifique health, schema 22, `PRAGMA integrity_check` e `PRAGMA foreign_key_check`. Compare as 104 definições anteriores e as três novas ferramentas. Registre memória, estabilidade e latência de 30, 365 e 1.095 dias, em repouso e durante uma sincronização que o titular já tenha autorizado. Use o [procedimento de diagnóstico físico da Fase 4](FINANCE_V17_FASE_4_POS_ATUALIZACAO.md).
3. Em uma estação autorizada, carregue os dois tokens existentes em variáveis de ambiente por meio de prompt sem eco do seu terminal ou gerenciador de segredos. Configure as URLs antes de executar o bloco abaixo. O REST requer autorização do titular. O MCP requer acesso de leitura ao Open Finance. Use HTTPS ou HTTP de loopback. Guarde somente as contagens e os estados sanitizados.
4. Compare as seis vistas com o recorte privado e confira as origens dos pares exatos, a divergência de valor e conta, a proteção de candidatos concorrentes e a projeção de receitas. Faça prévias somente quando houver evidência suficiente. Confirmação retroativa e exercício de restauração dos dados reais exigem autorização específica.
5. Em caso de falha persistente de SQLite, autorização, conservação ou inicialização, preserve em privado as operações posteriores ao backup e restaure pelo Supervisor o backup pré-atualização, incluindo dados e configuração do add-on. Confirme o retorno à versão anotada, health, schema, SQLite, opções, keyring e projeções.

```sh
# Estação autorizada com Python 3 e uma cópia do repositório oficial
INICIO=2025-10-15
FIM=$(date +%F)
python tools/finance_v17_projection_audit.py --rest-base "$FINANCE_URL" --mcp-base "$MCP_URL" \
  --start "$INICIO" --end "$FIM" --page-size 100 --sanitized
python tools/finance_v17_projection_audit.py --rest-base "$FINANCE_URL" --mcp-base "$MCP_URL" \
  --start "$INICIO" --end "$FIM" --page-size 100 --reconciliation
```

Considere a homologação operacional pendente até validar o Raspberry Pi, conciliar a evidência do snapshot com os recortes privados e conferir o backup e o procedimento de rollback.
