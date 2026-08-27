# Instruções do repositório CHOQUE-BGR

Estas regras se aplicam a todo o repositório e complementam as instruções globais do agente.

## Fluxo Git obrigatório

- A branch única de desenvolvimento é `Desenvolvimento`.
- Todos os futuros commits de código, testes e documentação devem ser feitos em
  `Desenvolvimento`; todo push de desenvolvimento deve atualizar a branch remota homônima.
- Não criar branches auxiliares, temporárias ou com nomes por tarefa sem autorização explícita do
  proprietário para a exceção.
- A branch `main` é protegida para promoção. Não commitar, fazer push ou merge diretamente nela.
- Promover `Desenvolvimento` para `main` somente depois dos gates aplicáveis e de autorização
  explícita do proprietário.
- Antes de sincronizar, verificar `git status`, branch e remotos. Preservar qualquer trabalho local
  desconhecido e usar apenas avanço `--ff-only`; nunca usar reset, clean ou force para reconciliar.
- A fonte canônica é `https://github.com/EoPaiva/CHOQUE-BGR.git`; o nome local do remoto pode variar.

## Limite operacional

- Commit ou push em `Desenvolvimento` não autoriza deploy, migration, restart, alteração no Discord
  real nem qualquer outra promoção para produção.
- Segredos, arquivos `.env`, bancos, backups, cookies, tokens e logs reais não podem ser lidos,
  impressos ou versionados.
