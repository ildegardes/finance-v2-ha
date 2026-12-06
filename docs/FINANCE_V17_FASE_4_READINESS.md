# Finance V17 · Preparação para a Fase 4

**NO-GO até a homologação operacional autorizada da Fase 3.6.**

A futura camada de visualização deve consumir os fatos e os mesmos totais canônicos de `FINANCE-ADJUSTED/1` que alimentam REST e MCP. Identifique competência e moeda no recorte. Preserve o método de atribuição e a cobertura em cada agregado, inclusive saldos pendentes, cobertura parcial e outros estados de incerteza.

| Condição | Estado |
| --- | --- |
| Integridade de estorno, fatura, crédito parcial, recorrência e invariantes | Validada em base sintética. A reprodução com dados reais depende de janela e autorização. |
| Fonte canônica e paridade REST/MCP | Definidas. Compare as projeções reais por período e moeda antes de iniciar a próxima fase. |
| Visibilidade da incerteza | Cobertura de faturas, estimativas residuais, achados financeiros, ajustes e finalidade provisória estão representados. |
| Risco de duplicidade | Casos sintéticos de fatura, estorno e despesa manual/importada aprovados. A amostra operacional fica a cargo da homologação autorizada. |
| Pendências P2 | Melhorias de fila, cobertura agregada e eventual contrato de poker estão documentadas. |
| Homologação operacional física | Pendente. |

A conclusão requer ausência de divergência financeira inexplicada e risco relevante de duplicidade, além da aprovação operacional. Finalidades pendentes e lacunas de cobertura podem continuar visíveis. O percentual da fila classificada, por si só, é insuficiente como critério.

