# ADR 011 — Identidade Discord no recrutamento público

## Decisão

Novas candidaturas públicas exigem Discord OAuth pelo Auth.js. O ID e o nome retornados pela
conta autenticada são a única identidade usada para iniciar, retomar e enviar a candidatura;
campos editáveis não podem substituir essa prova. Membership na guild permanece fato separado:
OAuth prova posse da conta, enquanto o backend só marca presença quando há evidência Discord.

Candidaturas legadas anônimas continuam consultáveis e podem concluir o vínculo pelo fluxo
existente de protocolo, código de uso único e conferência do ID declarado. Esse caminho é
compatibilidade, não autoridade para novas fichas.

## Motivos

- Impede impersonação por ID/username digitados ou cookie guest.
- Reutiliza OAuth já configurado para candidatos e administradores, com sessão curta.
- Mantém posse da conta separada de membership na guild.
- Preserva auditoria e permite concluir candidaturas antigas sem apagar histórico.

## Compatibilidade e reversão

Os campos declarados e o nonce de confirmação são aditivos. Candidaturas legadas continuam
consultáveis; novas ações usam sessão OAuth. Cookie guest incompatível não é autoridade e não
apaga candidatura ou histórico. Se o OAuth estiver indisponível, o portal bloqueia o início e
orienta o login; não cria identidade técnica nova.
