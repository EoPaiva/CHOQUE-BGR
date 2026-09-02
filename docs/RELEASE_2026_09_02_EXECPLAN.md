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

## Progresso operacional

- Commit 0bd24f9 em Desenvolvimento; PR35 reaproveitada para as quatro entregas.
  Scan do conjunto e Ruff passaram. CodeQL33659178580 aprovado; Security33659178578
  em execução no mesmo SHA.
- E2E: seis Chromium desktop/mobile passaram; dois Firefox passaram e um visual
  ignorado por configuração. Firefox do cache falhou ao iniciar (spawn UNKNOWN);
  instalação isolada no TEMP resolveu sem alteração de código.
- API health200 antes do corte. Download do backup do provedor retornou 524 em duas
  tentativas; nenhuma cópia externa foi confirmada. Alternativa do runbook executada
  pelo utilitário versionado no servidor, sem expor conteúdo do banco: BACKUP_OK e
  RESTORE_DRILL_OK, schema83, integrity=ok, fk=0, tamanho48766976.
  Arquivo: /home/user_discloud/data/security_backups/choque_bgr-20260902T171344Z.db.
  SHA256: 1ba05c595278f35ff6aa39563d82e00e2d335e9ad88d4e695f882c8bae7b2144.
  O drill usou cópia temporária, sem restaurar sobre o banco ativo. Esta cópia é local
  ao provedor; o deploy preserva todo data/. Não afirmar backup off-site deste corte.
- Clone de testes separado; pacote definitivo será criado novamente do commit
  promovido, sem test-results/trace, .env, bancos ou mudanças locais desconhecidas.

### Incidente contido no primeiro corte

- PR35 promovida para main691d6d4 após gates aprovados. Backend atualizado17:17:26UTC;
  14 hashes de runtime correspondiam ao pacote. API502, processo preso em main --check.
- Check em banco sintético no runtime passou85/22/46/37. Upgrade em cópia temporária
  do backup reproduziu OperationalError: discipline_adv_messages already exists.
- Metadados estruturais confirmaram tabela legada pré-v84: message_id NOT NULL,
  created_at/updated_at, UNIQUE(guild_id,message_id), sem campos de tentativa/renderização.
  Não houve leitura de cadastros nem restauração sobre o banco vivo.
- Rollback somente do código para82f368c, banco ainda83 preservado, frontend nunca
  promovido e fluxo de reset nunca iniciado. Backend reiniciado17:21:40UTC, health200.
- Próximo: migração transacional da projeção legada preservando IDs das mensagens,
  cobertura de upgrade realista e fechamento de conexão se a inicialização falhar;
  validar em cópia descartável antes da nova tentativa. Não repetir o corte sem isso.
