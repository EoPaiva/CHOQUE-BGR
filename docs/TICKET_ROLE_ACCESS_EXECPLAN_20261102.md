# Tickets restritos à equipe — implantação concluída — 02/11/2026

## Resultado autorizado

Pedido: criar cargo de tickets e restringir a equipe por ele. Proprietário confirmou
que o autor continua vendo o próprio ticket. Aplicado ao atendimento aberto; retenção
de encerrados/transcrições preservada, sem recriar canais históricos apagados.
Publicação e commit dos blocos prontos foram autorizados nesta sessão.

Cargo **🎫 Equipe de Tickets**, ID **1566877379215757563**, criado com permissões
globais zero, sem atribuição automática. Proprietário ainda não indicou atendentes.
Perfil TICKET_AGENT concede somente permissões de tickets e admin.inbox.view; mapping
ACCESS canônico e settings ticket_responsible_role_id/ticket_role_exclusive ativos.
Não conceder perfil global ou usar patente como indicação implícita da equipe.

Dono/Administrador Discord ignoram overwrites dos canais por regra da plataforma.
Essa exceção foi explicada e não foram removidos privilégios administrativos.
Aplicação Discord/API verifica o cargo inclusive antes de seu próprio bypass técnico.

## Implementação e preservação

- Salas novas/reabertas usam ACL explícita: @everyone sem visão, autor do ticket
  aberto, cargo dedicado e bot. Modo exclusivo ignora cargos adicionais de suporte,
  cargos de comando e grants individuais de participantes.
- Sem exclusividade, configurações de suporte anteriores continuam funcionando.
- Helpers reais do runtime foram recuperados: revalidação REST de membros e DENY,
  além de recuperação idempotente do fechamento via ConflictError.
- Seletores, fila, detalhes, decisões e modais legados de service_tickets também
  verificam o cargo mesmo quando usam recruitment.review; bypass foi testado e fechado.
- API/inbox/dashboard filtram tickets por projeção canônica do cargo, sem IDs de
  cargo fornecidos pelo navegador. Não expõem payloads/erros brutos.
- Participantes extras não recebem liberação individual no modo exclusivo. Transcrição
  aceita o cargo dedicado e permanece privada; nenhum aviso/DM novo foi enviado.

## Configuração real verificada

- [x] Cargo criado sem permissões globais e sem atribuição a membros.
- [x] Perfil mínimo, mapping e IDs/flag persistidos no banco.
- [x] Inventário de 314 registros históricos; somente cinco canais de salas ainda existem.
- [x] Cinco salas e dois recursos privados, sete alvos, tiveram ACLs completas conferidas.
- [x] 116 ACLs de canais fora do alvo permaneceram iguais antes/depois da execução.
- [x] Categorias com filhos não relacionados preservadas por opção explícita;
  os tickets reais continuam com overwrites próprios, sem depender de herança.
- [x] Painel compartilhado não privatiza outro fluxo. Renderer retorna apenas entrada
  genérica sem contagens e callbacks protegidos. Registro antigo aponta a canal
  ausente confirmado por GET próprio404/10003 e listagem da guild. Não houve mensagem
  efetivamente sanitizada nesse canal, pois ele já não existe; nenhuma foi recriada.
- [x] Rollout real e execução posterior independente de --verify aprovados.
- [x] Bot Online/API200/schema 103 e 235 hashes de fontes protegidas confirmados.
- [ ] Proprietário escolher e atribuir o cargo aos atendentes.
- [ ] Teste humano com autor, atendente com cargo e membro comum sem cargo.

Não usar dono/Administrador no teste de bloqueio de canal, devido à exceção do Discord.
O estado real não exige outro deploy/restart; somente atribuição da equipe e smoke humano.

## Gates

217 testes amplos e 116 finais isolados passaram. Gates focais de acesso, UI, API/RBAC,
instalador e rollout passaram; última revisão independente aprovou 12 testes de rollout.
Suíte integral: 1.603 passed, 1 skipped e uma falha histórica do fingerprint do instalador
Security em choque/bot.py, não alterada/relaxada neste lote. Ruff e staged secret scan
aprovados. Conexão real query_only confirmou 13 fontes Pendências/oito fluxos Entregas.

O instalador aceita só preimagens conhecidas, preserva omissão histórica 93 e acrescenta
103 sem 102. Cinco preimagens reais de tickets foram conferidas no Python 3.14 remoto;
fixture versionada em scripts/release_fixtures. Python 3.12 tem outro formato AST; não
ignorar hash divergente. Ensaio interno preservou todas as linhas de tabelas antigas.

## Publicação e artefatos

Código: ec7f44da309d796f36665f745eee2dcd7979d77d no privado/Desenvolvimento.
Ajustes operacionais finais e handoffs estão no checkpoint posterior deste lote.
Restart: 02/11/2026 15:06:25 BRT (18:06:25.602955812Z).
Delta: 14 fontes; 235 arquivos protegidos iguais; schema 101 para 103.
Stage: /home/user_discloud/_admin_centers_release_20261102_v1.
Backup: data/security_backups/choque_bgr-20261102T180425Z.db.
Snapshot ACL: data/security_backups/ticket-role-acl-20261102.json.
Manifesto instalado SHA256:
913fb7c465dad08f9fb0c93b0974b4de52fff3140b12454daaecc952036b0cd6.
Script final de rollout SHA256 (texto LF):
93903aee9157615da606d85bee324190a09d14cb192f76e150b266f06c8051b6.

Backups e snapshot ficam no provedor e nunca entram no Git. O snapshot contém as
ACLs/configuração anteriores e a identidade do cargo criado por este rollout.
Main e repositório público não foram alterados. Runtime preserva outros deltas;
não substituir pelo checkout completo. Ciclo local/102/.serena fora deste lote.

## Operação e recuperação

Scripts versionados: scripts/admin_centers_release.py e scripts/ticket_role_access_rollout.py.
O segundo é preview por padrão, usa REST serial com 1s entre escritas e retry 429;
sem Gateway ou atribuição de cargos. Preserva compartilhamentos apenas nas opções
--preserve-shared-launcher e --preserve-shared-categories, usadas nesta implantação.
Somente 404/10008 na mensagem e 404/10003 na rota própria do canal podem significar
objeto ausente; 403 e destinos existentes fora da guild continuam interrompendo.

Não repetir --apply rotineiramente. Se necessário verificar, usar --verify com as
mesmas opções de preservação. Em falha parcial, não reabrir acessos automaticamente;
inventariar estado e retomar apenas o necessário. Reversão de código preserva banco
aditivo/histórico. Reversão de ACLs por snapshot alarga acesso e exige avaliação própria.
Nunca restaurar banco vivo para desfazer esta configuração.

## Retomada exata

Sincronizar privado/Desenvolvimento por ff-only, preservando trabalho local. Ler
SESSION_HANDOFF e ADMIN_CENTERS_EXECPLAN_20261102.md. Não repetir publicação já concluída.
Proprietário escolhe atendentes, atribui o cargo e executa o teste humano. A fila Web,
item 5 escala por cobertura e ciclo de horas permanecem separados. Segredos/ambiente
local devem vir do mecanismo seguro existente no outro computador, nunca do Git.
