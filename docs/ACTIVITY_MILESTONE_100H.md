# Marco de 100 horas de atividade

> Correção02/11: reconhecimento identifica o membro somente por sua menção, inclui
> o cargo configurado member_role_id no content com allowed_mentions restrito e
> adiciona clapping custom disponível ou👏. DELIVERED somente após reação; retry
> reutiliza o cartão. Falta de cargo/permissão de mencionar suspende o envio para
> reconciliação. Cartão200h existente corrigido e aviso único com cargo+link enviado.

> Extensão publicada em02/11/2026: marcos cumulativos200,300,400,500,600,700,800,
> 900 e1000h. Cada faixa tem cargo próprio `🏅 Medalha • N horas de bate-ponto`,
> chave HOURS_N e receipt independente.100h mantém nome/cargo/chave existentes.
> Não depende do ciclo de eventos. Entregas em fila serial com intervalo2s,
> permissões/hierarquia revalidadas por REST antes de cada concessão. Apenas a
> guilda que possui o canal de reconhecimento recebe estes cargos.
> Evidência: `ACTIVITY_MILESTONES_1000H_EXECPLAN.md`.

## Regra

Ao atingir **100 horas válidas de bate-ponto**, o membro elegível recebe a
**🏅 Medalha de Constância Operacional**. O total é calculado pelo registro
canônico de turnos (`ShiftService.total_for_member`); segmentos inválidos,
cancelados ou de membros pendentes não contam.

O marco é único por guilda e membro (`HOURS_100`). A elegibilidade é persistida
antes dos efeitos no Discord para que reinícios, callbacks repetidos e o
backfill de membros já elegíveis sejam idempotentes.

## Reconhecimento no Discord

- Cargo: `🏅 Medalha • Constância Operacional`.
- Cor: dourado institucional; sem permissões administrativas.
- Canal padrão: configuração `activity_milestone_channel_id`.
- Cada membro recebe uma mensagem de reconhecimento com o total registrado,
  a base do mérito e a natureza simbólica da honraria.
- A mensagem é deduplicada pela medalha, membro e canal.

O reconhecimento não altera patente, nome, acesso ou qualquer outro cargo. Se o
bot estiver sem permissão para gerenciar o cargo ou publicar no canal, o award
fica pendente/falho para nova reconciliação, sem apagar o histórico de horas.

## Operação

O fluxo é acionado ao fechar um turno, no `on_ready` e em um ciclo periódico de
reconciliação. Esse backfill permite reconhecer membros que já haviam alcançado
100 horas antes da publicação do recurso, desde que o serviço esteja conectado
à base de produção e autorizado a executar o deploy.
