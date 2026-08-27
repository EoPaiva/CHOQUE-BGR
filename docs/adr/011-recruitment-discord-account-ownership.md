# ADR 011 — Posse da conta Discord no recrutamento

Status: aceito em 2026-08-27.

## Contexto

O início público do recrutamento aceitava ID e username Discord digitados pelo visitante, criava um
cookie assinado para esses valores e depois usava esse cookie como identidade do candidato. A
assinatura provava apenas que o próprio BFF havia emitido o cookie; não provava que o visitante
controlava a conta informada. O mesmo fluxo também registrava membership na guild mesmo quando a
consulta ao Discord não a havia confirmado.

## Decisão

- Auth.js com o provider Discord já existente é a única fonte de prova de posse da conta para o
  candidato. ID, username, nome global e avatar vêm da sessão OAuth e são read-only no recrutamento.
- O cookie guest antigo deixa de ser autoridade. Sua presença não concede acesso, não seleciona uma
  candidatura e não pode substituir o Discord ID retornado pelo OAuth.
- O BFF emite uma prova HMAC específica de posse da conta, vinculada a guild, Discord ID e emissão da
  sessão. A API exige essa prova em toda rota de candidato, além da assinatura interna, TTL e nonce já
  existentes.
- `account_ownership_verified_at` e `guild_membership_verified_at` são fatos distintos. Posse da
  conta é obrigatória; membership pode permanecer nula para candidatos externos à guild.
- Candidaturas ativas anteriores são preservadas. Após OAuth, somente a candidatura da mesma guild e
  do mesmo Discord ID comprovado recebe a marca de posse; cookie incompatível não altera nem apaga
  qualquer histórico.
- Autenticação de candidato não concede acesso administrativo. RBAC, vínculo ativo e presença na
  guild continuam revalidados separadamente para o Centro de Comando.

## Compatibilidade e rollout

1. publicar primeiro o BFF que remove a identidade digitada e passa a emitir a prova OAuth;
2. validar início, retomada, sessão expirada, troca de conta e candidato externo sem membership;
3. somente depois de backup e migration em cópia, publicar a API que persiste e exige a prova;
4. manter `main` e produção intactas até autorização explícita do proprietário.

A migration é aditiva e não atribui posse retroativamente. Registros antigos permanecem nulos até o
mesmo Discord ID concluir OAuth. Se o backend precisar ser revertido, a coluna extra pode permanecer;
o BFF não deve reativar o cookie guest como autoridade durante rollback.

## Consequências

Todo candidato precisa autenticar pelo Discord, inclusive quem ainda não entrou na guild. Uma falha
temporária ao consultar guilds registra membership como não verificada, mas não invalida a prova da
conta. O corte elimina impersonação por formulário e mantém candidaturas existentes sem associação
automática ou perda de histórico.
