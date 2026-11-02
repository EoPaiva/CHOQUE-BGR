# CMD-G e DEV — correção publicada em 02/11/2026

## Resultado

- Comandante-Geral: `[CMD-G] Nome [ID]`, incluindo o cadastro canônico rank 28,
  cargo 1146622063004635306 no servidor principal.
- Cargo 1165150967608660008: `[DEV] Nome`, sem ID visível; prevalece sobre patente
  e Companheiro de Farda. ID cadastrado, patente e permissões não são alterados.
- Ausente/Reserva continuam com a precedência operacional existente em produção.
- A remoção de DEV restaura o prefixo normal e o ID visível.
- O cargo DEV existe e Paiva já o possui. O Discord identifica Paiva como dono do
  servidor e impede o bot de editar seu apelido: ele deve definir `[DEV] Paiva`
  manualmente. A consulta REST ainda mostrou `[CMD-G] Paiva [95]`; não afirmar
  que esse apelido foi alterado automaticamente.

## Execução e evidência

1. Diagnóstico por código e consulta restrita de configuração: código e cadastro
   usavam `[CMDG]`. Proprietário confirmou o hífen e DEV sem ID visível.
2. Testes de regressão, revisão independente e simulação no provedor.
3. Delta de somente duas fontes: `cogs/config_ui.py` e `choque/rank_sync.py`.
   Outros 247 arquivos protegidos conferidos por SHA-256.
4. Backup consistente no provedor, overlay com preimagens, reparo transacional de
   um único prefixo com auditoria, restart Discloud autorizado e API200.
5. Verificação pós-restart: schema103 preservado, dois heartbeats novos,
   hashes das fontes e dos arquivos protegidos iguais ao manifesto.

Gate final direcionado: 79 testes aprovados; Ruff aprovado. A revisão independente
aprovou autorização, integridade e preservação de regras anteriores. O ensaio no
provedor validou os formatos CMD-G/DEV e Ausente/Reserva sem sessão Gateway.
Não foram atribuídos cargos, alteradas permissões ou publicadas mensagens.

## Preservação de drift

O catálogo real usa `[S-CMD]`; o checkout usa `[SCMD]`. O overlay conserva o valor
real e troca somente o literal de Comandante-Geral. Duas preimagens conhecidas são
aceitas; um catálogo desconhecido é rejeitado. A produção também possui regras
de status temporário e cargos Ausente/Reserva no RankSync. Esses trechos foram
preservados na substituição dos métodos; hashes revisados estão em
`scripts/release_fixtures/nickname_runtime_preimages_20261102.json`.

Nunca substituir o runtime pelo checkout completo. A preparação recusou diferenças
não reconhecidas antes de qualquer alteração; as diferenças foram inspecionadas,
preservadas e então ensaiadas novamente. As guardas não foram desativadas.

A recuperação para Git é limitada aos métodos necessários. Os chamadores locais
de `_nickname_prefix_for_roles` ainda omitem `status`; outros deltas de status do
runtime não foram portados neste reparo. Os chamadores reais ficaram intactos no
overlay. O ensaio de Ausente/Reserva verifica o método com status explícito, não
representa teste humano dessa integração. Não usar este commit como prova de
equivalência integral entre checkout e runtime.

## Recuperação

Stage interno: `/home/user_discloud/_commander_prefix_release_20261102_v2`.
Backup consistente: `data/security_backups/choque_bgr-20261102T205328Z.db`.
O stage contém `state.json`, `code-before.zip` e candidatos. Tudo permanece no
provedor; não transferir banco, backup, token ou dados reais para Git.

`scripts/commander_prefix_release.py` implementa build/prepare/apply/repair/verify/
rollback. Reparação exige o mesmo banco protegido pelo backup e confere servidor,
patente, cargo, nome, estado ativo e prefixo anterior. Não executa migrações.
Rollback restaura somente as fontes guardadas; não restaurar o banco em uso.
O formato corrigido no cadastro é válido e não exige reversão automática.

## Continuidade

Commit/push desta correção somente no privado/Desenvolvimento. Main e remoto público
preservados. Ciclo de horas/102 continua local, separado e não publicado, assim como
`.serena`. Retomada desse lote exige ler `docs/SHIFT_HOUR_CYCLE_EXECPLAN.md`.
