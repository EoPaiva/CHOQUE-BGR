# P0 — identidade Discord comprovada no recrutamento

## Contrato RED

- O formulário público não recebe ID ou username Discord editáveis.
- O Server Action inicia a candidatura somente com a identidade da sessão OAuth.
- A API rejeita rotas de candidato sem prova específica de posse da conta.
- A persistência distingue posse da conta de membership na guild.
- Candidato autenticado pode estar fora da guild; membership falsa não recebe timestamp.
- Candidaturas antigas só podem receber a marca de posse quando guild e Discord ID comprovado
  coincidirem.

## Evidência esperada antes do GREEN

Executar os testes focados Web e Python. As falhas devem apontar para o formulário autodeclarado, a
ausência da prova OAuth na API e o contrato/persistência ainda sem
`account_ownership_verified_at`. Nenhuma produção ou segredo faz parte deste ensaio.
