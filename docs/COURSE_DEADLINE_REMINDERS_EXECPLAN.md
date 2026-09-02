# Convocações e avisos pré-curso — 2026-09-02

## Objetivo e limites

Resposta de instrutor/auxiliar em no máximo 30 minutos, nunca além do início da turma.
Encerrar convites antigos vencidos e não avançar filas após início/cancelamento.
Canal no Discord principal para avisos a 60/30/5 minutos do início, mencionando somente
Membro CHOQUE. Reutilizar filas/worker/configuração existentes, sem mudar cargos ou desligamentos.
Pedido autoriza criar/configurar o canal; publicação de código depende dos gates e da autorização
operacional aplicável. Preservar uv.lock e diretórios locais alheios. Não publicar mensagens de teste.

## Evidência inicial

O worker de um minuto expira convites por expires_at e imediatamente avança a fila. Nem a criação
nem a aceitação consideram scheduled_at; o padrão anterior é 120 minutos. Um curso do dia 1 às
19h gerou convocação às 22h51. O horário canônico é epoch em milissegundos.

## Plano

- [x] Testar e corrigir limite de 30 minutos/início em criação, expiração, aceite e entrega.
- [x] Avisos duráveis 60/30/5, sem duplicação em restart e sem aviso obsoleto/cancelado.
- [x] Canal principal idempotente e menção restrita ao cargo configurado.
- [x] Testes focados, relacionados, completos, lint/compilação/check e revisão independente.
- [x] Backup, configuração/publicação autorizada, evidência operacional e handoffs.

## Riscos e aceitação

Races entre clique/worker, envio após I/O lento, filas antigas, configuração 120 persistida,
cancelamento/reagendamento, reinício após envio e permissão negada no Discord. Expiração não apaga
turmas nem histórico. Lembretes recuperados não devem disparar todos os horários atrasados juntos.
Falha de lembrete não pode parar o worker de convocações; retry limitado e revalidação do horário.
Rollback de código preserva estado durável; backup deve ser verificado antes de alteração remota.

## Implementação e evidências

- Prazo efetivo: mínimo entre expires_at, created_at+30min e scheduled_at. Mesmo registros antigos
  com 120 minutos obedecem ao teto. Aceite/criação releem o relógio depois de esperar o lock.
- Migration 81 aditiva: course_start_reminders. Identidade é turma+scheduled_at+janela, não version;
  trocar instrutor não duplica lembrete. Lease de 2min, até 5 tentativas por janela.
- Ao reiniciar, só a janela atual é elegível. Histórico de 100 mensagens recupera envio interrompido;
  se a recuperação for ambígua, FAILED impede ping duplicado. Requisição já em voo no Discord
  pode concluir após o horário; não se inicia outra e a projeção é encerrada assim que possível.
- Flag na origem: course_start_reminders_enabled (padrão false). Destino resolvido pelo vínculo
  identity_source_guild_id; course_start_reminder_channel_id e member_role_id pertencem ao principal.
  Canal avisos-de-cursos é privado para membros, somente bot envia; menção explícita do cargo apenas.
- Configuração confirmada: origem 1541908574463070311, principal 1146622062895579186,
  cargo Membro CHOQUE 1146622062924943461. Não habilitar outras guilds automaticamente.
- 30 testes de convocação passaram; após expansão, 14 testes de prazos/lock/worker passaram.
  Lembretes: 21 testes. Revisão independente reproduziu e confirmou correção do aceite após lock.
- Check isolado: migration81, 21 cogs, 46 comandos, 37 views. Ruff/compilação/secret scan passaram.
- Backup remoto pré-publicação: choque_bgr-20260902T034250Z.db, migration80, integridade ok, FK0,
  SHA256 42dfe464e47ccd5e9caddba5f9f4c1d6afa186d4d9db5a55dd8d7c8fbc3546c7a.
- Suíte completa: 734 testes Python no CI e 731 na execução local iniciada antes dos três casos
  finais de lock; 106 testes Web. Security gate, CodeQL, build e revisão independente aprovados.
- Publicado a partir de `4e94519`, promovido na PR #29 para o merge `697fdec`. Produção em
  migration81, timeout30 e lembretes habilitados. Canal `avisos-de-cursos` criado no principal com
  ID `1544556877004939354`, sem enviar mensagem fictícia.
- Auditoria: zero convites pendentes, zero convites pendentes de turma passada, 20 turmas futuras e
  nenhuma em janela no momento; tabela de lembretes vazia era esperada. Discloud Online, health200.
