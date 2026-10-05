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
- [x] Backend anterior às correções finais: 1328 passed/1 skipped; lint e secret scan
  aprovados, pip-audit sem vulnerabilidades; compileall e CHECK_OK na árvore integrada.
  Correções adicionais verificadas separadamente: API/pessoal89, lifecycle7 e incremental22.
- [x] Web com npm ci e Next16.3.8: typecheck/lint/build aprovados; Vitest192; navegador14.
  Baselines obsoletos de recrutamento (aviso Discord) e home móvel foram inspecionados e
  atualizados; segunda execução de navegador passou sem atualização automática.
- [x] Auditoria completa npm: exceção limitada para GHSA-vfj7-8cjw-p6xm, braces3.0.3, sem patch
  publicado. Árvore afetada exclusivamente dev: eslint-config-next -> plugin-next ->
  fast-glob -> micromatch -> braces. `npm audit --omit=dev` reporta zero vulnerabilidades.
  Após a explicação deste bloqueador, proprietário respondeu "pode publica para produção".
  Exceção específica autorizada em05/10, somente braces3.0.3 e cadeia dev exata; expira
  12/10/2026 às00:00 America/Sao_Paulo. Gate continua rejeitando qualquer outro alerta,
  exposição em produção, metadados inesperados ou renovação automática.
- [x] Revisão independente das alterações sensíveis: promoção Web, bridge/cargos espelho,
  reativação/blacklist, lifecycle e comparação do código remoto aprovados após reparos.
- [x] Commit em Desenvolvimento, integração de main, push e PR protegido46.
- [ ] CI/security gates aprovados e main promovida.
- [ ] Backup fresco, comparação de drift, ensaio e autorização operacional satisfeitos.
- [ ] Publicação backend/Web, configuração de canais e painéis com ACL real verificada.
- [ ] API, Gateway/heartbeat, banco, site/recrutamento e Git final conferidos.

## Checkpoint antes da decisão sobre dependência de desenvolvimento

PR: https://github.com/EoPaiva/CHOQUE-BGR/pull/46 (anexado à tarefa), mergeável após
integração de origin/main em Desenvolvimento. Invasões commit2797a53; mergef9e4af1;
correções de promoção Web e lifecycle4fb3d3d. Não foi mesclado nem feito deploy neste corte.

Backup remoto consistente: `data/security_backups/choque_bgr-20261005T035138Z.db`,
SHA256 `1953d93303a588555ee01e26322e26b5692e253455bb1cec4b5528627d2eb19d`,
164880384bytes, migration98, integrityok/fk0. O backup contém marcadores91–98, inclusive93,
as cinco tabelas de intensivão e a coluna esperada; nenhuma reconciliação manual necessária.
Arquivo de código remoto não registra93, mas o banco já havia recebido essa migration;
não confundir inventário de código com marcadores realmente aplicados.

Revisão independente do drift normalizado: diferenças em database/course_system/training
representam variantes anteriores do backlog aprovado, sem função nova exclusiva de produção.
Após a primeira correção de cargos, revisão encontrou paridade com servidor de cursos;
correção adicional foi implementada e revisada: valida exclusivamente o par de guilds
autorizado e cargos espelho, sem transportar autoridade administrativa do servidor de cursos
para o servidor principal. 23 testes focados aprovados nesta revisão (14 API anteriores,
  7 casos bridge/API e2 de espelhamento vinculado/não vinculado no domínio).
  Suítes relacionadas completas após o reparo: pessoal/API89passed em89.41s.

Produção existente preservada: APIhealth200; domínio principal, recrutamento e status200;
duas linhas de heartbeat com24.6s de idade, clean_shutdownfalse, banco íntegro. Isso comprova
o estado existente, não a implantação desta versão. Download de backup Discloud retornou524;
backup SQLite consistente interno foi criado e verificado; não encerrar processos do bot.

Fonte do alerta: https://github.com/advisories/GHSA-vfj7-8cjw-p6xm, atualizado02/10/2026.
Hardness atual: exceção expressa aceita e revisada; publicação aguarda CI final e ensaio;
não declarar o sistema livre de todos os erros. Nenhum token, .env ou banco foi versionado.
CI da base integrada37261299741 confirmou falha exatamente no npm audit dev; CodeQL passou.
Gate específico com 9 testes e revisão independente: produção=0; somente os cinco
registros transitivos do alerta autorizado são aceitos até a expiração documentada.

## Recuperação

Registrar hashes e caminhos dos backups antes da troca. Rollback de código deve preservar
escritas recentes do banco; restauração integral de banco exige novo corte e autorização.
Falha na publicação de painéis deve manter o canal administrativo privado e permitir retry.
Não afirmar ausência universal de erros a partir de testes ou health isolados.
