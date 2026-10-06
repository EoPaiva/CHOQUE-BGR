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
- [ ] Implementação e testes focados de envio/exclusão/retry/permissões/reabertura.
- [ ] Revisão independente de integridade e privacidade.
- [ ] Criar/configurar canal privado e verificar ACL no Discord real.
- [ ] Publicar somente delta deste fluxo e validar bot/API e código instalado.

## Recuperação

Reverter somente os arquivos do hotfix com preimagem validada. Nunca restaurar
banco integral depois de novas escritas. Transcrição confirmada permanece no
canal central; exclusão de canal não permite restaurar seu histórico interativo.
