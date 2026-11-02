# ExecPlan — candidatura, aprovação e escala com fotos

## Resultado e limites

Enviar candidaturas de Invasões para o canal administrativo privado existente.
Após aprovação humana, alocar uma vaga MEMBER livre, sem promover liderança,
substituir pessoas ou exceder capacidade. Sem vaga: aprovado aguardando vaga.
Publicar todas as equipes/posições e as fotos reais no briefing
1557086496157077617 do servidor 1146622062895579186.
Não inventar coordenadas individuais, mudar ACLs, abrir canais, migrar schema
ou promover backlog/main. Este checkpoint prepara a implementação em Desenvolvimento;
a publicação em produção não foi executada.
Preservar o hotfix de view=None e scripts/full_release.py (trabalho alheio).

## Contratos e riscos

- Domínio: aprovação e assignment sob uma transação BEGIN IMMEDIATE; CAS e identidade
  canônica preservados. Preferência, menor ocupação e ordenação determinística.
- Adaptador: fresh member, module guard e DENY/RBAC a cada decisão; canal privado
  revalidado antes de cards e de decisões. Botões persistentes com versão capturada.
- Discord: receipts em panels, marcador estável e fingerprint. Reservar receipt
  antes de send; entrega incerta recuperada por histórico, nunca reenviada cegamente.
  Falha de Discord não desfaz aprovação válida; reconciliador de 30s recupera estado.
  Histórico é paginado integralmente. Após cinco minutos, ausência comprovada no
  intervalo completo permite um retry protegido por CAS. VIEW_CHANNEL e
  READ_MESSAGE_HISTORY são verificados com canal, membro e cargos REST atuais,
  antes da leitura e novamente antes do retry; falha ou histórico inacessível bloqueia envio.
- Briefing público: somente nome de jogo, equipe, frequência, posição e situação.
  Sem motivos administrativos, identidade Discord, preferências ou evidências privadas.
- Fotos: catálogo existente, associação por equipe, gerais separadas; ausência
  explicitada. Limites de embed/arquivo e menções desativadas.

## Execução

- [x] Inspecionar branch, handoff, instruções e domínio existente. Graph antigo:
  cobertura not_tracked; evidência obtida de fontes atuais.
- [x] Wrapper atômico e regressões de capacidade/CAS/rollback/concorrência.
- [x] Cards persistentes, reconciliador de escala/fotos e integração nas duas aprovações.
- [x] Testes focados de publicação, reinício/entrega incerta, permissões e SDK.
- [x] Testes relacionados, Ruff, revisão independente e gate Hardness.
- [x] Atualizar handoff com evidência e estado real.

## Evidência final — 07/10/2026

103 testes distintos relacionados passaram: domínio/runtime/autoassignment (42),
publicação/UX/Webhook (61). A última execução incremental passou com 61 testes,
após os reparos de publicação. Ruff e git diff --check passaram.
Avisos são de depreciação do SDK em Python atual; não houve falha.

As fontes passaram por revisão independente. Foram corrigidos colisão entre
recibos de operações 1/10 (GLOB com separador literal), recuperação limitada a
100 mensagens e leitura vazia quando READ_MESSAGE_HISTORY está revogado.
O teste de autorização usa Guild/Role/TextChannel reais com cache antigo e cargos
REST revogados. O carregamento de Bot/Cog e os botões persistentes também foram
exercitados com SDK real, sem conectar Gateway. Fotos e banco nos testes são sintéticos.

Não se afirma teste humano no Discord de produção. O reconciliador atualiza
automaticamente alterações de escala em até 30s; submissão e decisão também
disparam atualização imediata. Sem vagas, o responsável recebe mensagem explícita
e o card informa "aprovado · aguardando vaga"; alocação manual existente continua disponível.

Gate Hardness: PASS_WITH_NOTES. Requisitos de código e regressões atendidos;
execução no Discord real e publicação de produção permanecem fora deste checkpoint.

Fontes principais: choque/invasion_operations.py, cogs/invasion_commands.py,
cogs/invasion_ui.py e novo cogs/invasion_publication.py. Sem dependências novas.
SDK de botões persistentes: https://discordpy.readthedocs.io/en/stable/interactions/api.html#discord.ui.DynamicItem
