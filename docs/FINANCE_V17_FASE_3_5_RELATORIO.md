# Finance V17 · Fase 3.5

## Diagnóstico e plano

A referência é a release 0.1.49-open-finance.1, schema 21, 83 ferramentas MCP. A branch master contém duas alterações de publicação após a tag, com a mesma árvore do add-on. A versão 0.1.50-open-finance.1 estava disponível na inspeção remota. A implementação usa um worktree dedicado e fixtures sintéticas.

A conciliação atual autoriza e grava um vínculo por vez. O motor de alocações e a projeção já compartilham o diário append-only. A próxima operação deve validar todos os vínculos no mesmo snapshot e gravar o lote e o diário na mesma transação. A busca de pagamentos usa a conexão no índice de créditos. O saldo da fatura e a cobertura representada são controles diferentes. Em investimentos, INVESTMENT_SETTLEMENT confirmada cai no grupo pendente porque a natureza não tem mapeamento no agrupamento ajustado.

Para benefícios operacionais, a ordem de trabalho é consolidar conciliação, cobertura e regras no P0, exercitar a ocorrência recorrente e depois ampliar regras de evidência, estornos, patrimônio, tributação e taxonomia. A qualificação compara a 0.1.49 com a candidata, mede ARM64 emulado e valida os pacotes nativos. Publicação depende do GO para ambos os níveis do escopo.

Enquanto as verificações obrigatórias estiverem abertas, o parecer é **NO-GO para publicação**.
