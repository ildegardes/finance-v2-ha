# Matriz de ferramentas MCP Management

As ferramentas de gestão exigem `finance:read` e os escopos adicionais da linha. Os 17 contratos legados constam no inventário base.

| Ferramenta | Domínio | Escopos adicionais | Risco e controle | Operação canônica |
| --- | --- | --- | --- | --- |
| `finance_get_management_context` | context | Qualquer escopo de gestão para contexto | Consulta | Registro MCP |
| `finance_get_aggregates` | manual | `finance:management:read` | Consulta | `aggregates` |
| `finance_get_catalog` | catalog | `finance:management:read` | Consulta | `catalogs` |
| `finance_get_category` | catalog | `finance:management:read` | Consulta | `categories + lifecycle_events` |
| `finance_rename_category` | catalog | `finance:catalog:write` | Escrita idempotente | `category_rename` |
| `finance_get_card` | catalog | `finance:management:read` | Consulta | `card_detail` |
| `finance_create_card_calendar` | catalog | `finance:catalog:write` | Escrita idempotente | `card_calendar_create` |
| `finance_search_expenses` | expense | `finance:management:read` | Consulta | `expense_list` |
| `finance_get_expense` | expense | `finance:management:read` | Consulta | `expense_detail` |
| `finance_get_expense_audit` | expense | `finance:management:read` | Consulta | `expense_audit` |
| `finance_list_revenues` | revenue | `finance:management:read` | Consulta | `revenue_list` |
| `finance_get_revenue` | revenue | `finance:management:read` | Consulta | `revenue_detail` |
| `finance_get_revenue_audit` | revenue | `finance:management:read` | Consulta | `revenue_audit` |
| `finance_create_revenue` | revenue | `finance:management:write` | Escrita idempotente | `revenue_create` |
| `finance_list_revenue_series` | recurrence | `finance:management:read` | Consulta | `revenue_series_list` |
| `finance_get_revenue_series` | recurrence | `finance:management:read` | Consulta | `revenue_series_detail` |
| `finance_create_revenue_series` | recurrence | `finance:management:write` | Escrita idempotente | `revenue_series_create` |
| `finance_list_installments` | installment | `finance:management:read` | Consulta | `installments_list` |
| `finance_get_installment_series` | installment | `finance:management:read` | Consulta | `installments_detail` |
| `finance_create_installment_series` | installment | `finance:management:write` | Escrita idempotente | `installments_create` |
| `finance_list_invoices` | invoice | `finance:management:read` | Consulta | `invoice_list` |
| `finance_get_invoice` | invoice | `finance:management:read` | Consulta | `invoice_detail` |
| `finance_get_invoice_audit` | invoice | `finance:management:read` | Consulta | `invoice_audit` |
| `finance_list_imported_movements` | openfinance | `finance:openfinance:read` | Consulta | `open_finance_analytics` |
| `finance_get_adjusted_projection` | adjusted | `finance:openfinance:read` | Consulta | `open_finance_adjusted` |
| `finance_get_investment_portfolio` | investment | `finance:openfinance:read` | Consulta | `open_finance_portfolio` |
| `finance_list_open_finance_connections` | sync | `finance:openfinance:read` | Consulta | `open_finance_connections` |
| `finance_list_open_finance_runs` | sync | `finance:openfinance:read` | Consulta | `open_finance_runs` |
| `finance_get_open_finance_coverage` | sync | `finance:openfinance:read` | Consulta | `open_finance_coverage` |
| `finance_get_open_finance_sync_preferences` | sync | `finance:openfinance:read` | Consulta | `open_finance_sync_preferences` |
| `finance_get_classification_catalog` | classification | `finance:openfinance:read` | Consulta | `open_finance_classification_catalog` |
| `finance_get_classification_audit` | classification | `finance:openfinance:read` | Consulta | `open_finance_classification_audit` |
| `finance_create_subcategory` | classification | `finance:catalog:write` | Escrita idempotente | `open_finance_classification_subcategory` |
| `finance_save_classification_rule` | classification | `finance:classification:write`, `finance:openfinance:read` | Escrita idempotente | `open_finance_classification_rule` |
| `finance_preview_classification_batch` | classification | `finance:classification:write`, `finance:openfinance:read` | Prévia sem efeito | `open_finance_classification_batch_preview` |
| `finance_confirm_classification_batch` | classification | `finance:classification:write`, `finance:openfinance:read` | Confirmação vinculada | `open_finance_classification_batch_apply` |
| `finance_preview_classification_rule_history` | classification | `finance:classification:write`, `finance:openfinance:read` | Prévia sem efeito | `open_finance_classification_financial_preview` |
| `finance_confirm_classification_rule_history` | classification | `finance:classification:write`, `finance:openfinance:read` | Confirmação vinculada | `open_finance_classification_apply` |
| `finance_preview_classification_undo` | classification | `finance:classification:write`, `finance:openfinance:read` | Prévia sem efeito | `ClassificationAdmin.preview_undo` |
| `finance_confirm_classification_undo` | classification | `finance:classification:write`, `finance:openfinance:read` | Confirmação vinculada | `open_finance_classification_undo` |
| `finance_list_reconciliation_links` | reconciliation | `finance:openfinance:read` | Consulta | `open_finance_reconciliation_links` |
| `finance_find_reconciliation_candidates` | reconciliation | `finance:openfinance:read` | Consulta | `open_finance_reconciliation_candidates` |
| `finance_preview_reconciliation` | reconciliation | `finance:openfinance:read`, `finance:reconciliation:write` | Prévia sem efeito | `open_finance_reconciliation_preview` |
| `finance_confirm_reconciliation` | reconciliation | `finance:openfinance:read`, `finance:reconciliation:write` | Confirmação vinculada | `open_finance_reconciliation_confirm` |
| `finance_preview_reconciliation_reversal` | reconciliation | `finance:openfinance:read`, `finance:reconciliation:write` | Prévia sem efeito | `finance_projection_link_events` |
| `finance_confirm_reconciliation_reversal` | reconciliation | `finance:openfinance:read`, `finance:reconciliation:write` | Confirmação vinculada | `open_finance_reconciliation_reverse` |
| `finance_preview_record_expense_payment` | settlement | `finance:settlement:write` | Prévia sem efeito | `pay_expense` |
| `finance_confirm_record_expense_payment` | settlement | `finance:settlement:write` | Confirmação vinculada | `pay_expense` |
| `finance_preview_record_revenue_receipt` | settlement | `finance:settlement:write` | Prévia sem efeito | `receive_revenue_idempotent` |
| `finance_confirm_record_revenue_receipt` | settlement | `finance:settlement:write` | Confirmação vinculada | `receive_revenue_idempotent` |
| `finance_preview_record_invoice_payment` | settlement | `finance:settlement:write` | Prévia sem efeito | `pay_invoice_idempotent` |
| `finance_confirm_record_invoice_payment` | settlement | `finance:settlement:write` | Confirmação vinculada | `pay_invoice_idempotent` |
| `finance_preview_reverse_expense_payment` | settlement | `finance:settlement:write` | Prévia sem efeito | `reverse_expense_payment` |
| `finance_confirm_reverse_expense_payment` | settlement | `finance:settlement:write` | Confirmação vinculada | `reverse_expense_payment` |
| `finance_preview_reverse_revenue_receipt` | settlement | `finance:settlement:write` | Prévia sem efeito | `reverse_revenue_receipt_idempotent` |
| `finance_confirm_reverse_revenue_receipt` | settlement | `finance:settlement:write` | Confirmação vinculada | `reverse_revenue_receipt_idempotent` |
| `finance_preview_reverse_invoice_payment` | settlement | `finance:settlement:write` | Prévia sem efeito | `reverse_invoice_payment_idempotent` |
| `finance_confirm_reverse_invoice_payment` | settlement | `finance:settlement:write` | Confirmação vinculada | `reverse_invoice_payment_idempotent` |
