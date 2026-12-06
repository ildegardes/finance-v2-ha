# Finance V17 0.1.51 · Atualização e rollback

O canal regular usa o mesmo repositório e o app `finance_v17`. O Supervisor obtém a imagem de `ghcr.io/ildegardes/finance-v2-ha` com a versão instalada como tag. O manifesto marca a passagem para `0.1.51-open-finance.1` como exigindo ação manual, inclusive quando o app está configurado para atualização automática. O schema continua em 22. A homologação física do Gate 5 está pendente. [Supervisor · Instalação e atualização de apps](https://contributors.home-assistant.io/apps/how-apps-work/)

## Antes da atualização

1. Confirme a versão atual `0.1.50-open-finance.1`, saúde, schema 22 e o repositório já presente no Supervisor. Registre os dados de diagnóstico e a versão instalada em local privado.
2. Crie um backup selecionado do Finance V17 no Supervisor em janela autorizada, com a aplicação parada se for necessário garantir um ponto frio consistente. Inclua todo o volume `/data`, options, registro e keyring correspondente. Preserve o kit de emergência, quando aplicável, e uma cópia protegida fora do equipamento. Evite copiar isoladamente o arquivo SQLite de uma instância ativa, porque o WAL pode conter alterações ainda não consolidadas.
3. Registre o identificador do backup e confirme que é restaurável. A release e as imagens de `0.1.50-open-finance.1` permanecem disponíveis. [Release anterior](https://github.com/ildegardes/finance-v2-ha/releases/tag/v0.1.50-open-finance.1)

## Instalação manual pelo titular

1. Em **Configurações → Apps → Loja de apps**, recarregue o repositório regular se a atualização ainda não aparecer. Em versões anteriores da interface, a seção se chama **Add-ons**. Abra o Finance V17 já instalado e confirme a atualização para `0.1.51-open-finance.1`.
2. Selecione **Atualizar** apenas quando a janela e o backup estiverem confirmados. O Supervisor conserva a identidade do add-on e o volume `/data`. A imagem ARM64 é escolhida automaticamente pelo índice multi-arquitetura.
3. Confirme a versão em execução, saúde HTTP, schema 22, integridade SQLite, regras, categorias, classificações e conciliações protegidas. O pacote tem 103 definições MCP. O catálogo visível pelo cliente depende de seus escopos. Compare projeções REST/MCP e avance com os testes físicos e dados reais no roteiro de homologação, sem confirmar operações mutáveis até obter autorização específica. [Homologação isolada e recuperação](FINANCE_V17_FASE_3_6_HOMOLOGACAO.md) · [Contratos MCP](FINANCE_V17_FASE_3_6_MCP.md)

## Rollback

1. Se a atualização falhar, pare o Finance V17 e preserve uma cópia privada do estado posterior e dos logs. Registre as alterações confirmadas após o ponto de backup.
2. No Supervisor, restaure o backup pré-atualização limitado ao Finance V17, com a sua versão `0.1.50-open-finance.1`. Verifique a imagem antiga, a restauração do SQLite, options, registro e keyring como conjunto e a permissão da chave. Em uma configuração de recuperação alternativa, use o pacote antigo preservado na release, sempre junto ao banco compatível do backup.
3. Compare saúde, schema, integridade, classificações, vínculos e projeções antes de retomar a operação. Mesmo com schema 22 em comum, a semântica nova de `EXTERNAL_STATEMENT` pede revisão antes de reaplicar eventos posteriores à atualização.
