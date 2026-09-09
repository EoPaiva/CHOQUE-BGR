# ADR 011 — Identidade no recrutamento público

## Decisão atual

Uma nova candidatura pública não exige login, vínculo, ID manual ou OAuth Discord. Ao iniciar a
ficha sem sessão, o servidor cria uma identidade técnica aleatória em cookie `httpOnly`, assinado
por HMAC, com expiração de 30 dias. Essa identidade serve exclusivamente para autoria e retomada
da candidatura; ela não representa uma conta Discord nem concede acesso administrativo.

O registro permanece explicitamente anônimo (`anonymous_entry=1`) quanto à autenticação, sem
marcação de conta ou presença verificadas. O candidato informa manualmente seu ID Discord e pode
concluir Identificação, Requisitos, Avaliação, Revisão e Envio sem OAuth. A fila e o dossiê
administrativos aceitam a ficha normalmente. Um responsável autorizado pode aprovar usando o ID
declarado; notas, avaliações e sinais de integridade são evidências para sua decisão, não travas
automáticas. Conflitos de identidade e blacklist ativa continuam bloqueando mutações inseguras.

OAuth/Auth.js continua sendo a autoridade das áreas administrativas e permanece opcional no
recrutamento. Quando já existe sessão Discord, a candidatura mantém o vínculo comprovado e o
comportamento histórico.

## Motivos

- Cumpre o fluxo público sem criar barreira externa antes do envio.
- Impede que ID ou nome digitados sejam tratados como prova de identidade.
- Mantém a posse da ficha vinculada a um token não forjável, sem expô-lo ao JavaScript.
- Evita projetar o identificador técnico anônimo como membro real do Discord.
- Preserva candidaturas antigas e integrações legítimas do bot, dos cargos e do painel.
- Mantém a decisão final com um único responsável autorizado, sem exigir OAuth ou nota mínima.

## Regressão e prevenção

O commit `3da71a5` (`fix: require Discord OAuth for new recruitment applications`) substituiu
intencionalmente a criação da identidade guest por um redirecionamento obrigatório ao login e
reintroduziu o bloco visual de OAuth. Não foi causado por migration, cache, feature flag ou
fallback de ambiente.

A prevenção é comportamental: testes da Server Action exigem criação/reuso do cookie guest sem
redirecionar ao OAuth; testes da landing exigem o formulário público sem sessão e o ID Discord
manual; e teste de domínio garante envio, visibilidade e aprovação administrativa sem OAuth.

## Compatibilidade e reversão

Os campos e índices atuais são preservados. O `discord_id` técnico continua sendo uma chave interna
de propriedade para evitar uma migration destrutiva; `anonymous_entry=1` e os campos de verificação
nulos distinguem inequivocamente esse valor de uma conta Discord. Candidaturas antigas com conta
associada continuam válidas. Reverter a interface não apaga candidaturas, cookies ou histórico.
