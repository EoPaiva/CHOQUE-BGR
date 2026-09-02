# Reset de cadastro para nova inscrição — 2026-09-02

## Pedido confirmado

Excluir/zerar apenas a ficha da Portaria para novo preenchimento. Não apagar o membro
canônico nem horas, cursos, promoções, punições, blacklist, auditoria ou inscrições.
Manter cargos e situação funcional; desligado/blacklist não é reativado por reset.
Identidade antiga fica no vínculo histórico até aprovação humana dos dados novos.

## Riscos e projeto

Uma simples reabertura seria desfeita por reconcile_identity ou pela importação de
candidatura REC2 antiga. Acrescentar marcador durável do reset na ficha (migration 85),
mantido na nova revisão; REGISTERED encerra o ciclo, mas a data fica para reconhecer
importações REC históricas. Limpar campos da ficha, guardar seu
snapshot na auditoria, invalidar claims de entrega e exigir versão/ID da ficha no modal.
Rejeitar reset com entrega em voo para evitar uma aprovação antiga durante a operação.
Botão restrito a registration.directory.manage, no servidor da ficha, com motivo e
literal ZERAR. Nenhum endpoint de reset nem alteração de produção neste corte.
Decisões existentes Web/API/Discord precisam transportar a versão da ficha exibida;
uma modal/página anterior ao reset não pode decidir a nova identidade.

## Plano

- [x] Migration aditiva; reset transacional em registration_gate.py com CAS/auditoria.
- [x] Preservar reset na reconciliação/importação e impedir sync/cobrança destrutiva.
- [x] Nova submissão e aprovação reutilizam member_id; mudança de identidade só na
  decisão humana e com unicidade/blacklist verificados, sem mudar patente/histórico.
- [x] Botão/modal explicativo em personnel_commands.py; formulário já é vazio.
- [x] Testes de reset/repetição/concorrência, servidor errado, blacklist/desligado,
  entrega pendente, restart/REC2, histórico intacto, nova identidade e colisão.
- [x] Testes de UI/permissões, revisão independente, Ruff/compile/check, suíte relacionada
  e geral após implementação. Atualizar handoffs; não publicar automaticamente.

## Arquivos previstos

choque/database.py, registration_gate.py, recruitment.py, web_outbox.py;
cogs/personnel_commands.py, registration_gate_system.py;
tests/test_registration_reset.py, test_config_ui.py e testes existentes afetados.
Integração necessária: command_center/app.py; web/src/app/(command)/actions.ts,
registration/page.tsx; web/src/components/inbox-workspace.tsx e testes correspondentes.

## Evidências e achados tratados

- Reset sem vínculo também exige revisão humana, sem recuperar automaticamente o
  nick de uma candidatura REC anterior. Reset vinculado nunca duplica o membro.
- Resultado/sync atrasado não altera ficha limpa; claims de decisão só são concedidos
  para cadastros efetivamente decididos. Blacklist/desligamento posteriores prevalecem.
- 74 testes de reset/recrutamento passaram. API: seis cenários de aprovação, vínculo,
  negativa, correção e inbox validam versão ausente/antiga (409), atual (200) e RBAC (403).
- 121 testes Web passaram (31 arquivos); payloads e formulários incluem versão exibida.
- Ruff, compileall e secret scan restrito aos arquivos da tarefa passaram.
- Check isolado, sem .env/Discord/banco real: migration 85, 22 cogs, 46 comandos, 37 views.
- Revisão independente final sem novos defeitos. Web: lint/typecheck/build aprovados.
- Cobertura geral Python: 887 cenários aprovados em dois lotes. A rodada geral teve
  683 pass antes de encontrar um mock legado sem reset_preserves_member_access;
  corrigido apenas o mock, o lote retomado desde essa falha teve 204 pass/683 deselected
  (176,67s). Não houve alteração de runtime entre esses lotes. Rodada inicial também
  identificou isolamento faltante do rate limiter das fixtures de API (429 artificial);
  fixture corrigida, sem remover limites reais, e esses cenários passaram na geral.
- Gate Hardness: PASS_WITH_NOTES. Todos os cenários foram cobertos; validação geral
  concluída em lotes, não uma única execução ininterrupta. Jornada real Discord e
  publicação não executadas nem autorizadas neste corte.
- Nenhum commit/push/merge/deploy ou reset real executado. Mensagens antigas permanecem
  no Discord como histórico; ações antigas não conseguem decidir o novo ciclo.

## Recuperação

Nenhum DELETE de membros/históricos. Snapshot anterior em audit_logs. Migration aditiva;
rollback não remove coluna nem histórico. Código anterior desconhece reset, portanto
nunca fazer downgrade operacional com reset aberto sem revalidar a fila.

## Validação operacional quando houver autorização de publicação

1. Backup verificável e gates do conjunto local, incluindo migrations 84/85. Não
   publicar somente o frontend: a API anterior recusa expected_version no corpo.
2. Publicar API/bot compatíveis, depois frontend. Não usar o reset real durante a
   janela em que o site ainda está na versão anterior. Validar health e runtime SHA.
3. Na ficha de um alvo expressamente autorizado, conferir identidade, servidor e
   versão; confirmar ZERAR e motivo. Conferir Nick/ID vazios e mesmo vínculo interno.
4. Solicitar novo preenchimento. Conferir fila e versão; uma aba/modal antiga deve
   ser recusada sem gravação. Aprovar a ficha atual e conferir mesmo member_id,
   histórico/patente mantidos e apenas identidade/apelido atualizados na sincronização.
5. Validar rejoin/reconcile e ausência de dívida de 72h causada pelo reset. Não usar
   membros reais em blacklist/desligados para simulação: esses casos já são recusados
   por testes isolados. Publicação e qualquer alvo real exigem autorização própria.
