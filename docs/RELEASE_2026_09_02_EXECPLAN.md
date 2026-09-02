# Publicação coordenada — 2026-09-02

## Objetivo e autorização

Publicar as quatro entregas locais: ADVs individuais (migration 84), requisitos de
Oficialato, menções dos instrutores e reset de ficha (migration 85). Pedido do
proprietário: subir o que não está em produção; após pergunta sobre exceção do
SECURITY.md, confirmou continuação. A exceção é somente deste corte; o veredito
operacional de segurança continua FAIL, sem alteração de credenciais.

## Estado e limites

- Desenvolvimento f375d84; main 82f368c no início. Discloud choque-bgr-api Online,
  reinício observado 2026-09-02T11:02:41Z. Site Vercel web, projeto
  prj_NEIpSeUpzW2EEJZXomhMn3Gnm2Gp, produção anterior dpl_2m84PGuGXsxdN5Cv4EQ91aaaFYxX.
- Preservar/excluir uv.lock alterado, .tmp-routing-log, discloud e caches .next locais.
- Só commits em Desenvolvimento e promoção por PR; nenhuma alteração direta em main.
- Não abrir segredos, bancos, backups ou logs reais. Backup opaco: registrar confirmação
  do provedor, tamanho e SHA-256; isso não prova integridade lógica SQLite.
- Não simular reset/punição/promoção usando membro real. Não iniciar Gateway local.

## Plano e evidências

- [x] Inventário Git/docs/produção e escopo confirmado.
- [x] Evidências locais anteriores preservadas: 887 Python em dois lotes (683+204),
  121 Web, lint/typecheck/build, Ruff/compile/check isolado schema85, revisões funcionais.
- [ ] Novo commit revisado, scan e CI no SHA exato; E2E com ambiente sintético.
- [ ] PR para main com checks aprovados; exportação limpa do commit promovido.
- [ ] Backup Discloud opaco verificável antes da publicação.
- [ ] API/bot primeiro, preservar requirements remotos (nenhuma dependência nova).
- [ ] Verificar Online estável e health; somente então publicar frontend Vercel web.
- [ ] Verificar READY/SHA/alias e HTTP; registrar limites de observação e handoff.

## Compatibilidade e recuperação

A API antiga rejeita expected_version: frontend nunca antecede backend. Não usar
reset durante versões mistas. Migrations são aditivas, mas código antigo ignora
last_reset_at: não reverter backend cegamente com resets abertos. Em falha, interromper
promoção do site; conservar banco e recuperar com patch compatível. Restore do backup
exige janela controlada e autorização específica, sem sobrescrever dados vivos.

O deploy parte de clone/export limpo do SHA aprovado, com deploy_discloud_staged.ps1
-SkipRequirements. Não utilizar o workspace sujo para empacotar. Conferir código de
saída real da CLI; a mensagem final do script por si só não prova publicação.

## Revisão e limitações

As revisões independentes das funcionalidades já foram concluídas. A revisão adicional
de empacotamento não executou por limite de uso do agente; revisão de release feita
pelo integrador. Observação de logs reais permanece proibida pelas instruções locais;
não declarar ausência de erros no runtime nem jornada autenticada real sem evidência.
