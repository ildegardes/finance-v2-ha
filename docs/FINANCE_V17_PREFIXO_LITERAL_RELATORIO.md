# Finance V17 · Prefixo literal na classificação

## Comportamento

A versão `0.1.48-open-finance.1` acrescenta `literal_prefix` às regras personalizadas. O domínio usa a mesma normalização de acentos, caixa, espaços e pontuação aplicada a `prefix`. A diferença está no limite após o trecho comparado. O modo por palavra termina em espaço ou fim da descrição. O literal aceita também texto concatenado. Nenhuma regra existente muda de modo na atualização.

| Descrição | `prefix` | `literal_prefix` |
| --- | --- | --- |
| `ARMAZEM CAMBOINHAS` | Sim | Sim |
| `ARMAZEM CAMBOINHAS NITEROI BRA` | Sim | Sim |
| `ARMAZEM CAMBOINHASNITEROIBRA` | Não | Sim |

A causa está no limite por palavra do código da 0.1.47. A evidência de produção foi de 109 movimentações no inventário e 100 na prévia, com diferença de nove itens e R$ 551,10. Esses números foram fornecidos pelo proprietário. Os testes reproduzem as três formas com dados sintéticos.

`literal_prefix` pode ampliar demais uma regra. Por exemplo, o prefixo literal `ARMAZEM CAMBOINHAS` alcança também `ARMAZEM CAMBOINHASMERCEARIA`. Um trecho como `ARMAZ` pode alcançar vários estabelecimentos. Para usar o modo literal, delimite o trecho pelo nome mais específico que serve ao caso, restrinja a conexão, conta, produto ou direção quando pertinente e confira a prévia por período. Para corresponder somente até uma palavra completa, use **Prefixo por palavra**. Quando o texto normalizado inteiro é a chave desejada, use `exact`.

Os modos `prefix`, `contains`, `terms`, `suffix`, `exact` e `original` mantêm sua semântica. A proteção existente para padrões específicos de renda fixa vale também diante de regras genéricas em `literal_prefix`. As decisões manuais continuam prioritárias. Empates de prioridade entre regras personalizadas com resultados divergentes continuam produzindo conflito. Salvar uma revisão prospectiva só a torna elegível nas próximas importações. Alterações históricas seguem o ciclo de prévia, confirmação e auditoria existente.

## REST, MCP e editor

No editor da Central de Classificação, selecione **Prefixo literal** em **Correspondência**. As opções antigas continuam disponíveis, incluindo **Prefixo por palavra**. No REST, `POST /api/v2/open-finance/classification/rule` recebe `rule.conditions.match = "literal_prefix"`. O OpenAPI agora anuncia o corpo próprio do cadastro de regra. No MCP, `finance_save_classification_rule` inclui o novo valor no enum de `rule.conditions.match`. Os escopos OAuth e a quantidade de ferramentas permanecem iguais. Se o conector ainda anunciar o enum antigo, atualize o catálogo. [Contrato REST](open-finance/fase-3-3/contratos-api.json) · [Catálogo MCP](open-finance/fase-3-3/catalogo-mcp.json)

Para avaliar a regra em movimentações anteriores, use a prévia financeira e confira as contagens, decisões manuais protegidas, conflitos e a diferença na projeção ajustada. Confirme a seleção e o impacto somente após autorização. O ID do lote permite conferir a auditoria e solicitar a prévia de reversão.

## Qualificação

| Ambiente ou fluxo | Resultado |
| --- | --- |
| Windows | 445 testes enumerados, 441 aprovados e quatro saltos POSIX. Inclui navegador, REST, MCP, modos legados, regras prospectivas, idempotência, auditoria e reversão. |
| Linux ARM64 | 55 de 57 testes aprovados na imagem final, incluindo os seis novos. Os dois testes de carga atingiram respectivamente o limite da fila de escrita SQLite e o orçamento da consulta, inclusive na reexecução isolada. A comparação reproduziu ambos na imagem 0.1.47. Os limites de execução permanecem iguais. |
| Linux AMD64 | Seis testes dirigidos aprovados na imagem final. Dependências verificadas nas duas arquiteturas. |
| Upgrade e rollback ARM64 | A imagem 0.1.47 iniciou a base sintética em schema 20. A 0.1.48 iniciou duas vezes no mesmo volume, sem migrações. As 79 tabelas comparadas, o histórico, a integridade, a configuração e os resultados legados foram preservados. Restaurar o backup anterior em outro volume reproduziu os resultados da 0.1.47. |
| Prévia e confirmação | Um teste sintético demonstrou que o modo por palavra encontrou duas descrições e o literal as três. A aplicação histórica preservou a decisão manual, registrou dois movimentos e aumentou o consumo ajustado em R$ 40,00, exatamente como na prévia. O replay preservou o lote e o undo restaurou o indicador. |

O pacote de evidências inclui os logs de regressão e a comparação do upgrade e rollback. A primeira rodada comparativa de limite deixou que os testes carregassem o checkout montado ao iniciar o Python. Os arquivos `arm64-comparative-*` desse pacote inicial estão substituídos, como evidência comparativa, pelos retestes abaixo. Cada reteste carregou e verificou o pacote instalado na imagem antes dos imports dos testes. Os dois limites se repetiram nas duas imagens, com a mesma exceção de fila SQLite e o mesmo código de orçamento. A qualificação da versão e o ensaio de atualização continuam associados às respectivas imagens empacotadas. [Reteste ARM64 da 0.1.47](open-finance/fase-3-3-prefixo-evidencias/arm64-packaged-0.1.47.txt) · [Reteste ARM64 da 0.1.48](open-finance/fase-3-3-prefixo-evidencias/arm64-packaged-0.1.48.txt)

## Atualização e rollback

1. Na instalação `8327184f_finance_v17`, confira a versão `0.1.47-open-finance.1` e o schema 20. Pare o Finance V17 e faça um backup consistente do volume do app, com banco, opções, configuração OAuth, credenciais e chaveiro. Preserve os artefatos da versão anterior.
2. Recarregue o catálogo do Supervisor e escolha **Atualizar** na instalação existente quando aparecer `0.1.48-open-finance.1`. O mesmo app mantém o slug `finance_v17`, a porta 8766 e o volume `/data`. Confira o health com schema 20 após iniciar. Nenhuma migração nova é esperada.
3. Comece com consultas no conector. Confira as descrições no período e as regras já cadastradas. Ao escolher o modo novo para uma regra, use a prévia histórica para validar o alcance antes de confirmar qualquer classificação.
4. Para voltar à 0.1.47, guarde separadamente o volume posterior para análise e restaure o app anterior com o backup feito antes desta atualização. Ambas as versões usam schema 20, mas a 0.1.47 desconhece `literal_prefix` e pode interpretar esse valor pelo fallback antigo de termos. Use o par imagem 0.1.47 e volume anterior ao upgrade.

## Distribuição

O commit funcional é `dfe631b8a8d8f3fa5bbbf14a77061215503ebe50`. A tag `v0.1.48-open-finance.1` e o manifesto da release identificam o commit de distribuição, que também inclui este relatório. O Supervisor consome `master`. A release reúne fonte, imagem ARM64, base sintética, evidências e checksums. [Release 0.1.48](https://github.com/ildegardes/finance-v2-ha/releases/tag/v0.1.48-open-finance.1) · [Release anterior](https://github.com/ildegardes/finance-v2-ha/releases/tag/v0.1.47-open-finance.1)

`PRODUCTION_MODIFIED=false` e `DEPLOYMENT_EXECUTED=false`. A instalação física e a homologação dos dados reais ficam com o proprietário. A Fase 4 permanece no backlog.
