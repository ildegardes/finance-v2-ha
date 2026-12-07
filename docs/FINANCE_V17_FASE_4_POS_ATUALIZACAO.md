# Validação após atualizar o Finance V17 Fase 4

A versão `0.1.53-open-finance.1` mantém o schema 22, o slug `finance_v17`, a porta 8766 e os volumes, opções e credenciais do add-on regular. As 103 definições MCP anteriores foram preservadas. A ferramenta `finance_get_financial_sankey` é somente leitura. A etapa operacional permanece pendente até a verificação do Raspberry Pi 4 e o aceite do titular.

## Atualização e backup

1. Na interface do Home Assistant, crie um backup que inclua os dados e a configuração do Finance V17 instalado em `0.1.52-open-finance.1`. Guarde o identificador do backup, a chave de recuperação se aplicável e uma cópia em local privado. Use uma janela sem sincronização ativa.
2. Recarregue a loja do Supervisor e confira que `8327184f_finance_v17` oferece `0.1.53-open-finance.1` a partir do repositório regular. Atualize manualmente. O manifesto inclui essa versão em `breaking_versions` para impedir a instalação por atualização automática.
3. Confira que o serviço volta a responder na porta 8766 e que as conexões autorizadas, o histórico, as classificações e a conciliação continuam disponíveis. Abra as seis vistas com o mesmo recorte utilizado na auditoria privada.

## Diagnóstico no host

Use a console física do Raspberry Pi ou uma sessão administrativa do **host HAOS** que já tenha acesso ao Docker. O add-on Terminal & SSH pode existir sem esse acesso. O procedimento usa somente `docker inspect`, `docker stats`, logs e comandos de leitura no contêiner regular já iniciado. [Console administrativa do HAOS](https://contributors.home-assistant.io/os/operating-system/debugging/)

A partir de uma cópia dos scripts oficiais do repositório, execute:

```sh
# No host HAOS, com acesso administrativo já autorizado
sh tools/finance_v17_diagnostico_regular.sh addon_8327184f_finance_v17 20

# Repita na janela em que uma sincronização previamente autorizada já estiver ativa
sh tools/finance_v17_diagnostico_regular.sh addon_8327184f_finance_v17 20
```

Registre a arquitetura física, a versão, o schema, os dois PRAGMAs, journal, processos do serviço e do scheduler, leases, CPU, RAM, erros e p50/p95/máximo para 30, 365 e 1.095 dias. Durante a janela autorizada, compare a leitura em repouso e a leitura sob coleta. Confirme pelos leases e pelo log de execução que houve sobreposição com as amostras. Não inicie uma sincronização somente para obter a amostra.

## Paridade e vistas com dados reais

Em uma estação autorizada, configure `FINANCE_AUDIT_REST_TOKEN` e `FINANCE_AUDIT_MCP_TOKEN` no ambiente local com credenciais existentes. Use o endereço HTTPS autorizado ou HTTP de loopback. Não inclua os tokens, os relatórios brutos ou os dados da base em artefatos públicos.

```sh
python tools/finance_v17_projection_audit.py --rest-base "$FINANCE_URL" --mcp-base "$MCP_URL" \
  --start "$INICIO" --end "$FIM" --page-size 100
```

Nos recortes de 1, 12 e 36 meses, registre também a latência do próprio Sankey econômico no endpoint autenticado, com o mesmo filtro na comparação com cards. Use 20 amostras por recorte em repouso e identifique as amostras que realmente se sobrepuseram à sincronização. Repita a auditoria de paridade nos recortes mensal, anual e personalizado. O auditor verifica IDs únicos entre todas as páginas, totais, invariantes e o snapshot comum entre REST e MCP. Se houver HTTP 409 ou mudança de snapshot, descarte a coleta afetada e repita o recorte inteiro. Compare as seis vistas REST `/api/v2/open-finance/sankey` com `finance_get_financial_sankey`, com a mesma moeda, filtros e `expected_snapshot`. Compare totais com os cards canônicos, conservação dos nós intermediários, total do drill-down com o nó, escala comum da comparação e diagnóstico. No relatório compartilhável, registre apenas estados, contagens e métricas operacionais.

A cobertura `PARTIAL_OR_UNPROVEN` continua explícita mesmo se os invariantes estiverem balanceados. Marque como pendente cada teste que não tiver evidência operacional comparável.

## Rollback pelo Supervisor

Se houver falha persistente de inicialização, integridade, autorização ou conservação, preserve em privado os dados posteriores e anote as operações ocorridas desde o backup. No Supervisor, restaure o backup pré-atualização do Finance V17, incluindo dados e configuração. Confirme que o app volta a `0.1.52-open-finance.1`. Depois, valide health, schema 22, SQLite, keyring, registro, opções e projeções. Não reaplique automaticamente operações já refletidas no backup. [Backup e restauração do Home Assistant](https://www.home-assistant.io/common-tasks/general/backups/)
