# Transcrições centralizadas — 06/10/2026

## Pedido e limites

Criar canal privado de transcrições no servidor principal e dispensar um canal
arquivado por atendimento encerrado. Excluir somente o canal vinculado ao ticket
finalizado, depois de confirmar o arquivo no destino privado. Não apagar canais
históricos em massa nem publicar o backlog de outras funcionalidades neste corte.

## Riscos e aceitação

- Transcrição minimizada mantém redação de segredos; coleta todas as mensagens.
- Falha de envio/leitura, destino público, arquivo divergente ou recibo não gravado:
  preservar o canal original e informar pendência; nunca anunciar exclusão concluída.
- Recibo durável por ciclo de fechamento e trava por ticket permitem retry sem
  repetir envio já confirmado. Reabrir não reutiliza transcrição de ciclo antigo.
- Retomar encerramentos pendentes apenas se o canal original ainda existir;
  canal ausente sem comprovante permanece pendente, sem inventar recuperação.
- ACL do destino: @everyone negado; administração/comando e bot somente.
- Backup de código antes do hotfix; banco mantido, sem migration destrutiva.

## Progresso

- [x] Diagnóstico: categoria antiga cheia (50), envio antes de movimentação,
  ausência de retry e canais recentes já inexistentes.
- [x] Implementação e testes focados: 34 passaram; recibos indexados, histórico
  de 1005 mensagens, envio/leitura SHA, falhas, retry, ACL, concorrência/reabertura.
  Após ajuste final do recibo/mensagem, 17 testes novos novamente aprovados.
- [x] Revisão independente de integridade e privacidade; Ruff e SECRET_SCAN_OK.
- [x] Canal privado `1557082183309594704`, nome no padrão do servidor:
  `📑・ᴛʀᴀɴꜱᴄʀɪᴄᴏᴇꜱ-ᴛɪᴄᴋᴇᴛꜱ`. ACL canônica conferida, 16 cargos
  administrativos/comando, bot; cargo comum/@everyone sem visualização.
- [x] Somente três arquivos publicados, com hashes de preimagem conferidos.
  Commit funcional `a33ee5b` em Desenvolvimento enviado ao GitHub. O backlog
  completo/PR46 não foi promovido por este hotfix; não confundir deploy com merge.
- [x] Ensaio isolado sobre backup fresco: CHECK_OK, migration98, integrityok,
  fk0, cogs26, sem Gateway adicional. Backup DB
  `data/security_backups/choque_bgr-20261006T172751Z.db`, SHA256
  `2215741839b4179961baa2bdcf5a76d86a95f717540754953bc4915d89b50474`.
- [x] Backup código `data/security_backups/ticket-code-20261006.zip`, SHA256
  `bd936bcedc1dd3736c9c0d8e44777fbb58a5e5bf018639864b72078367a960d1`.
- [x] Produção reiniciada em 06/10 17:29:09UTC: Online, health200. Dois
  heartbeats frescos (3.9s/3.3s), banco íntegro e hashes instalados iguais ao ensaio.
- [x] Teste operacional de upload e download real no destino privado, arquivo sem
  dados de atendimento e mensagem `1557082535480000662`; SHA confirmou conteúdo.
  Nenhum candidato/ticket/decisão administrativa artificial foi criado.

Destino anterior `1146622066817253458` e categoria antiga permanecem intactos.
Modo TRANSCRIPT_ONLY habilitado apenas na guild `1146622062895579186`; outros
servidores mantêm fluxo legado. Histórico minimizado segue redigindo segredos e
contabilizando anexos como antes. Não é backup dos arquivos binários anexados.
Tickets extraordinariamente grandes podem exigir fragmentação futura; upload
recusado preserva a sala. Canais históricos já ausentes e sem recibo não têm seu
conteúdo reconstruído por hashes e não são marcados como entrega confirmada.

## Recuperação

Reverter somente os arquivos do hotfix com preimagem validada. Nunca restaurar
banco integral depois de novas escritas. Transcrição confirmada permanece no
canal central; exclusão de canal não permite restaurar seu histórico interativo.
