# Finance V17 · Migração e rollback da Fase 3.5

## Migração do schema 21 para o 22

A migração SQL 022 preserva as linhas, revisões, IDs, índices e cursores do diário de conciliação. Acrescenta tipos de vínculo, o diário de lotes e a ordenação opcional da taxonomia. O mecanismo aplica a migração em transação, verifica as chaves estrangeiras e grava o checksum na trilha do schema. A aplicação repetida é idempotente. A classificação histórica e os saldos de origem usam os dados existentes.

## Preparação da atualização

1. Confira o número de versão e o status GO no relatório e no manifesto da release.
2. Registre a versão atual do app, a versão do schema e o estado da projeção. Faça um backup completo do app com o Supervisor e registre como localizar a imagem anterior. Preserve também os arquivos de chave e as opções do app por meio do mecanismo de backup suportado pela instalação.
3. Verifique a restauração em um ambiente separado. Confirme que a cópia de segurança cobre banco, arquivos de chave, opções e preferências.
4. No Home Assistant, consulte **Configurações → Apps → Finance V17** e confira se a versão candidata está disponível no repositório regular. Execute a atualização manual quando houver GO técnico. Valide health, versão, schema e leitura dos dados antes de confirmar qualquer operação nova.

## Recuperação

Em falha de atualização, interrompa o app e preserve uma cópia do estado com schema 22 e dos logs redigidos. A imagem anterior espera schema 21. Restaure o backup compatível em conjunto com a versão anterior e confira o estado do app antes de voltar a operar. Se a migração falhar durante a transação SQL, inspecione a versão e a integridade antes de decidir entre tentar novamente ou restaurar.

Operações confirmadas depois da atualização permanecem no banco preservado com schema 22. Consulte a auditoria em uma cópia isolada com a versão compatível e faça a reconciliação explícita desses efeitos após a recuperação. A reversão funcional gera novos eventos. A restauração do backup recupera o ponto no tempo do backup. O mecanismo do projeto rejeita abrir schema 22 com o migrador do schema 21.
