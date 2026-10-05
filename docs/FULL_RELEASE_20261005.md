# Publicação completa — 05/10/2026

## Autoridade e escopo

Pedido atual: "publica tudo, e verifique se nao esta com nenhum erro". Publicar as
alterações locais de Invasões e o conjunto de Desenvolvimento através de PR protegido
para main. Esta autorização substitui a restrição anterior de deixar a UX somente local.
Não criar branch auxiliar, apagar histórico/dados ou alterar o outro checkout.

## Riscos e gates

- Produção contém código anteriormente não versionado: inventariar e comparar antes de
  substituir. Não reverter alterações remotas novas sem reconciliar sua origem.
- SECURITY.md mantém FAIL operacional; solicitar exceção expressa deste corte antes de
  deploy, mantendo pendências transparentes. GitHub e validação podem avançar.
  Proprietário respondeu em 05/10: **"Sim, autorizo esta publicação por exceção"**.
- Gerar backups consistentes de banco/código e ensaiar migrations antes de produção.
- Uma aplicação combinada API/bot e um Gateway. Nunca iniciar um bot local concorrente.
- Canal administrativo privado, participação separada, ACL verificada e provisionamento
  idempotente; fotos factuais e CoringasCDD50, sem inventar posições.
- Restaurar a conta MateusNotazz ao concluir, sem modificar configurações do Claude.

## Sequência e evidências

- [x] Auditados branch, remote, status e refs atuais: Desenvolvimento sincronizada;
  origin/main...HEAD = 4/52. Sem alterações no outro checkout.
- [x] Produção consultada: Online, startedAt 2026-10-04T22:37:32.632350789Z;
  quick_check=ok e foreign_key_check sem erros.
- [ ] Backend integrado, lint, secret/dependency scan, bootstrap e migrations.
- [ ] Web typecheck, lint, testes, build e dependency audit.
- [ ] Revisão independente das alterações sensíveis.
- [ ] Commit em Desenvolvimento, integração de main se necessária, push e PR protegido.
- [ ] CI/security gates aprovados e main promovida.
- [ ] Backup fresco, comparação de drift, ensaio e autorização operacional satisfeitos.
- [ ] Publicação backend/Web, configuração de canais e painéis com ACL real verificada.
- [ ] API, Gateway/heartbeat, banco, site/recrutamento e Git final conferidos.

## Recuperação

Registrar hashes e caminhos dos backups antes da troca. Rollback de código deve preservar
escritas recentes do banco; restauração integral de banco exige novo corte e autorização.
Falha na publicação de painéis deve manter o canal administrativo privado e permitir retry.
Não afirmar ausência universal de erros a partir de testes ou health isolados.
