# Recusa da TAG DC Orgs — 31/10/2026

## Correção de escopo

O painel indicado pelo proprietário é `Solicitar TAG DC Orgs`, não a Central de
Tags MTA alterada em 26/10. O fluxo real é `OrgTagCommands`/`OrgTagDelivery` e
`OrgTagService`, encontrado somente no runtime. As sete fontes existentes (cinco
de Orgs + migration99 referenciada pelo catálogo real + registration_roles) foram recuperadas sem
credenciais, histórico pessoal ou alteração de produção. Versionar apenas essas
fontes e a integração necessária; preservar os demais deltas reais.

## Contrato

- Recusa administrativa no cartão específico, ao lado de TAG Aplicada; o painel
  público continua solicitando a TAG do Discord de Organizações.
- Motivo obrigatório, autor/hora/auditoria, controle de versão e mesmo cargo de
  aprovador já exigido pelo fluxo. Permissões REST revalidadas ao enviar a decisão.
- Recusa somente PENDING; nunca interromper APPLYING/APPLIED/COMPLETED. Corrida
  aprovação/recusa deve ter um único vencedor; não adicionar/remover cargo ao recusar.
- Estado REJECTED próprio, distinto de falha de envio; libera nova solicitação.
- Cartão encerrado sem botões, motivo restrito à auditoria/registro administrativo.
  Reparo visual durável e atualização gradual de cartões pendentes antigos.

## Risco e plano

Runtime observado: schema100, 16 registros COMPLETED e nenhum FK apontando para
org_tag_requests. O CHECK de status exige migration101. Recriar somente essa tabela
transacionalmente, preservar cada coluna/ID/nonce/receipt, sequência, índices e
triggers, e adicionar campos de recusa/renderização. Não usar writable_schema.
Recuperar o wiring já real (OrgTagService, cog e migrations99/100) no Git; migration101
é nova. A migration99 não será reaplicada em produção nem terá seu conteúdo alterado.

- [x] Localizar painel/fluxo real, inventariar configuração e schema sem dados pessoais.
- [x] Recuperar fontes do runtime que estavam ausentes no Git privado.
- [x] Regressões de migration, recusa/CAS/concorrência, permissões e transporte.
- [x] Implementação mínima no domínio, SDK e recuperação visual.
- [x] Gates/revisão independentes; falha preexistente do instalador Security registrada.
- [x] Backup consistente, ensaio em cópia e overlay preservando drift publicado.
- [x] Aceite técnico documentado; seis documentos de continuidade atualizados.
- [ ] Smoke humano real e aceite do proprietário.

Rollback: somente código, preservando banco e novas decisões. Código anterior não
deve voltar a processar o fluxo de Orgs após haver recusas sem revisão de compatibilidade;
usar flag org_tag_enabled para suspender esse módulo se recuperação emergencial exigir.
Não restaurar o banco vivo, apagar mensagens/histórico ou alterar cargos para simular teste.

## Validação

75 testes relacionados passaram: domínio, concorrência, SDK, autorizações revogadas,
mensagem/origem falsas, motivo/versão, falha pós-commit e reparo visual, fairness do
retry, migration preservando16 linhas sintéticas e sequência90, instalador/rollback,
bootstrap e migrações legadas. Ruff lint e diff-check aprovados. Preservada a
formatação preexistente dos três módulos recuperados; sem reformatar runtime.

A suíte ampla rodou antes das últimas regressões do instalador:1499 passaram,
1 ignorado,2 falharam. A fixture legada de tickets dizia schema8 mas omitia campos
de shift_segments já criados pela migration2; adicionados os três campos sem dados
e o teste passou no lote75. A falha preexistente
`test_security_release_delta.py::test_idempotent_delta_still_verifies_payloads`
continua aberta: fingerprint de choque/bot.py. Não enfraquecida a proteção do instalador.
Não houve repetição integral da suíte após o ajuste de fixture.

Revisor independente aprovou fluxo e instalador. Achados corrigidos com regressões:
falha de lookup após commit não pode negar decisão persistida; dez cartões falhados
não podem bloquear toda a fila; metadata precisa comparar SQL/índices/triggers/FKs;
backup e cada preimagem precisam ser verificados antes da primeira escrita.

## Publicação e evidência operacional

- App Discloud: choque-bgr-api. Delta contém somente as classes OrgTagCommands,
  OrgTagDelivery, OrgTagService, acréscimo101 ao catálogo real e o novo schema101.
  Bot/services locais reconciliam wiring já existente; não foram enviados sobre o runtime.
- Staging interno: `/home/user_discloud/_org_tag_rejection_20261031_v3`.
  Não versionar nem transferir seu banco de ensaio, backup ou metadados reais.
- Bundle de três artefatos (release.py/payload.json/_support.py),22042 bytes:
  SHA256 `fed0d649d0c2da26658d61b0280fcd9e2f69e9e71b99088a163db502005dfc74`.
- Payload SHA256 `1f4a5207d33aa685759a4d1bd337a57fcc9eb6aff9193dcae0226d75e69fec86`.
  Instalador SHA256 `9ec0ef07be68a3033e30728c8af4cd15fa57f73fa5151687c8db0dc2dc7137a0`.
- Preflight fail-closed: schema100 exato, SQL/índices/triggers/FKs do módulo congelado,
  nenhum FK de entrada/view dependente, preimagens AST e hashes, disco suficiente.
- Backup consistente interno `data/security_backups/choque_bgr-20261031T153916Z.db`;
  DB/manifesto restritos600. Cópia migrada a101 e ensaiada com SDK real sem Gateway.
  Todas as colunas originais dos16 registros comparadas por hash, FK/integrity aprovados.
- Apply confirmou cinco fontes e237 outras fontes/assets/configurações iguais;
  código antigo e DB ficam somente no ambiente interno para recuperação.
- Restart retornou API200; startedAt `2026-10-31T15:39:54.631646844Z` (12:39:54 BRT).
  Estado Online. Verificação posterior: schema101, API200, heartbeats5432/2879ms,
  history_count16 e protected237. Primeiro probe antes da prontidão do heartbeat
  recusou aceite; o probe posterior passou. Não confundir resposta de restart com saúde.

## Retomada exata

1. Conferir checkout/remote privado e sincronizar Desenvolvimento com ff-only.
2. Não reaplicar migration100/101, preparar novo release nem promover backlog/main.
3. Membro real solicita pelo painel **Solicitar TAG DC Orgs**. O painel público mantém
   esse botão; Recusar aparece no cartão individual, ao lado de TAG Aplicada.
4. Administrador com o cargo aprovador atual abre Recusar, envia motivo e verifica
   encerramento sem botões, auditoria e possibilidade de solicitar novamente.
   Recusa não aplica/remove cargo, não envia DM e não divulga motivo no canal.
5. Registrar smoke real sem expor dados pessoais. Paginação Top50 permanece um smoke
   humano separado do release26/10. A fila completa do site permanece como antes.

Recuperação: inspecionar hashes antes de agir. O instalador suporta rollback de
código com `release.py rollback --root /home/user_discloud --stage` no staging acima,
recusando edits desconhecidos. Suspender Orgs pela flag antes de voltar leitores
antigos após novas recusas; nunca restaurar o DB vivo de backup sobre decisões novas.
O rollback não reverte schema nem dados. Reinício e verificação são gates separados.

Checkpoint Git: este documento acompanha o commit da correção em
private/Desenvolvimento; obter SHA por `git log -1 --oneline` e comparar com ls-remote.
Não houve push ao repositório público nem promoção de main/site/backlog.
