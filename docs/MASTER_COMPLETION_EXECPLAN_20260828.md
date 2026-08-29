# Continuidade autorizada — seis pendências, 28/08/2026

## Pedido e limites

Após a promoção PR21 (head 3c15340, main f1ffac1), o proprietário pediu "faça tudo" sobre:
publicar Analytics, estatísticas de sessões, Analytics operacional/administrativo, lacunas do bot,
e cutover REC seguro. A autorização inclui execução incremental e publicação destes cortes após
gates. NÃO reabre QA/performance globais, heatmap, QG/Neural, previsões/replay/DNA/capacidade.
Não inventar requisitos, história, autoria administrativa, classificações de cargos ou conclusão.

## Ordem e ownership

1. Root: publicação do código já aprovado **f1ffac1** a partir de exportação Git
   isolada, backup oficial, sem segredos/dados reais no payload. Backend antes da Web.
2. Lane operacional: activity_analytics.py/helpers/testes e UI /analytics;
   §§14/16–23. Contratos bounded, dados canônicos, DST, distintas pessoas,
   pausas/abertas, janela comparável e cobertura explícita.
3. Lane administrativa: novos admin_analytics.py/testes e /analytics/admin;
   §§24–29. RBAC audit.view, dados mínimos, sem motivações privadas ou atores inferidos.
4. Revisão read-only bot/REC: plano de ADV, falhas de sync, S2/cargos e preflight de cutover.
   Divergências de regra não autorizam remoção silenciosa das duas decisões humanas atuais.
5. Root integra API/serviços/acesso/menus, fixtures, documentação e Git. Um dono por arquivo;
   lanes não editam database.py/app.py/shared menus nem fazem deploy/commit.

## Gates e recuperação

- Exportar SHA aprovado antes de deploy: nunca empacotar o worktree com trabalho de outras lanes.
- Backup oficial em pasta privada fora do Git/OneDrive; verificar metadados/hash sem imprimir dados.
- Nenhuma migration de produção sem ensaio em banco sintético e verificação aditiva/recovery.
- Cutover somente com diagnóstico agregado e precondições oficiais satisfeitas. Não apagar,
  cancelar candidaturas ou arquivar painéis para forçar uma passagem. Se bloqueado, manter vínculo
  compatível já publicado e registrar o motivo sem impedir outras pendências independentes.
- Focados RED/GREEN → relacionados → amplos; Ruff/compileall/startup sintético, Web
  lint/typecheck/build, E2E com fixtures assinadas; revisão independente e gates GitHub no SHA final.
- Deploy reversível: preservar versão anterior e dados; não trocar API por build parcial.
- Validação de produção limitada a health/metadados/HTTP e fluxo autorizado, sem ler segredos,
  logs privados, dados pessoais ou conteúdo de backups.

## Progresso

- [x] PR21 confirmada na main f1ffac1; sem pendência de merge desse corte.
- [x] Instruções/contratos/handoff e capacidades de publicação inspecionados.
- [ ] Publicação e verificação do corte já aprovado.
- [ ] Estatísticas/Analytics operacional e administrativo implementados.
- [ ] Lacunas de bot implementadas ou decisões indispensáveis documentadas com evidência.
- [ ] Cutover executado com precondições satisfeitas ou impedimento preciso documentado.
- [ ] Integração, revisão, gates e promoção dos novos cortes.

Não confundir fonte recuperada e matriz completa de 65 seções com implementação integral.
