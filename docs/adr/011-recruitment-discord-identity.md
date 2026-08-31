# ADR 011 — Identidade Discord no recrutamento público

## Decisão

O formulário público coleta o ID numérico e o nome do Discord, mas não exige OAuth para abrir ou concluir a candidatura. A ficha é criada com uma identidade técnica anônima e guarda os dados declarados separadamente.

Depois do envio das respostas, o candidato deve entrar no servidor oficial (`https://discord.gg/KxjZ5agWak`) e usar o botão **Confirmar Discord** do painel de recrutamento. O bot confere protocolo, código de uso único e se o ID da conta que clicou corresponde ao ID declarado. Só então a identidade real é vinculada, a presença no servidor é registrada e a candidatura fica elegível para aprovação.

## Motivos

- Remove a barreira de login OAuth no início do alistamento.
- Evita confiar em um ID digitado ou em cookie web como prova de posse da conta.
- Mantém a prova de pertencimento ao servidor dentro do próprio bot, que vê o membro real.
- Preserva auditoria e permite correção administrativa explícita para casos excepcionais.

## Compatibilidade e reversão

Os campos declarados e o nonce de confirmação são aditivos. Candidaturas legadas continuam consultáveis; as novas não podem ser aprovadas enquanto `anonymous_entry=1`. Se o painel de confirmação estiver indisponível, o Comando pode vincular manualmente pelo dossiê, com trilha de auditoria.
