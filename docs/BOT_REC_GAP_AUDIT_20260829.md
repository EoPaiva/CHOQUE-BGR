# Auditoria de lacunas do bot e do REC — 2026-08-29

## Escopo

Auditoria read-only da pendência de bot/REC descrita em
`docs/MASTER_COMPLETION_EXECPLAN_20260828.md`. O fluxo de desligamento automático não faz parte
deste corte e não foi alterado.

## Evidência verificada

- `choque/source_cutover.py` exige flag explícita, origem e destino distintos, vínculo bidirecional
  e mantém `identity_source_guild_id` separado do cutover formal.
- `command_center/security.py` aceita a fila de recrutamento vinculada durante a migração, mas
  nega rotas cross-guild sem vínculo autorizado.
- `tests/test_dc2_source_cutover.py` cobre defaults desativados, pré-flight com pendência,
  vínculo bidirecional, fila REC antes do cutover, bloqueio de escrita na origem e lock de
  manutenção. Reexecução em 2026-08-29: **24 testes aprovados** neste arquivo.
- `tests/test_activity.py` cobre o ledger e o fluxo de desligamento automático. Reexecução em
  2026-08-29 junto com o teste de cutover: **28 testes aprovados** no total; nenhuma alteração foi
  feita em `choque/activity.py` ou no job de desligamento durante esta auditoria.

## Lacunas que não podem ser fechadas por inferência

1. **Registro no Servidor 2:** o resultado de transferência ainda é envio direto no fluxo de
   decisão. Para torná-lo reprocessável é necessário definir o guild/channel de destino, o contrato
   de status pendente, retenção do ID da mensagem e política para entrega ambígua. Não criar esses
   valores a partir de nomes de canais ou IDs locais.
2. **Cargos organizacionais:** existem mapeamentos de patente, função e acesso, mas não há catálogo
   aprovado que diferencie cargos globais de condicionais nem a precedência em conflitos. Não
   atribuir cargos por texto visual ou ampliar `RankSyncService` sem esse contrato.
3. **Cutover formal:** o pré-flight deve ser executado contra a cópia/ambiente operacional com
   contagens agregadas e backup verificável. Enquanto houver trabalho ativo na origem ou ausência
   de autorização específica, manter o vínculo REC compatível e a flag de cutover desligada.

## Decisão de continuidade

Nenhuma implementação adicional é segura neste checkout sem as decisões acima ou sem um banco
sintético que represente os dois servidores. A próxima ação operacional é obter esses parâmetros
na máquina principal, executar o pré-flight sem mutação e só então planejar uma migration/outbox
aditiva. O sistema de desligamento automático permanece inalterado.
