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

## Evidência GREEN

- Web: formulário sem identidade editável, OAuth obrigatório inclusive fora de `production` e
  identidade confirmada somente read-only.
- API: prova ausente, adulterada ou vinculada a outra conta/sessão recebe 401; request assinado não
  pode ser repetido com o mesmo nonce.
- Domínio: candidato fora da guild grava posse sem gravar membership; indicação direta não presume
  nenhum dos dois fatos.
- Migration: upgrade real 54→55 preserva a evidência anterior e deixa posse nula.
- Compatibilidade: reconciliação exige guild + Discord ID exatos e não duplica histórico.
- Gates: Vitest, typecheck, lint, build, auditoria npm, pytest, Ruff, compileall e revisão
  independente. OAuth humano real permanece gate externo anterior à promoção.
