# Publicação limitada de Invasões — 06/10/2026

Autorização atual: publicar o módulo de invasões pendente após interrupção por limite.
Escopo: simplificação do commit 2797a53, sete fontes Python e 21 fotos de referência,
mais o utilitário já versionado `scripts/activate_invasion_panel.py`, importado
somente pelas funções de ACL do provisionador. A função `activate()` não foi chamada.
Não promover o backlog da Desenvolvimento/PR46; não modificar site, dependências,
outros módulos ou a correção de transcrições já publicada. Exceção operacional
SECURITY.md anteriormente autorizada não significa resolução das pendências.

## Gates e recuperação

- [x] Preimagens reais e hashes dos arquivos preservados confirmados.
- [x] Testes focados de UX, canais/ACL, templates/assets e domínio/runtime.
- [x] Stage isolado, sem dados, segredos ou dependências; revisão do instalador.
- [x] Backup consistente do banco e backup do código exato antes da instalação.
- [x] Bootstrap isolado sobre cópia do backup, schema 98 e integridade/FK.
- [x] Provisionamento REST em dry-run antes de aplicar; journal reversível de ACL.
- [x] Instalação somente se as preimagens continuarem iguais.
- [x] Admin/logs privados, participação separada, dois templates e 21 fotos.
- [x] Bot Online, health HTTP200 e heartbeat avançando após publicação.

O stage pode causar reinício do processo antigo pelo mecanismo Discloud; o
restart posterior carrega o delta. Nenhuma segunda conexão Gateway é criada.
O ensaio não usa credenciais nem altera dados reais. Não criar operações,
faltas, punições ou resultados fictícios para demonstrar sucesso.

## Evidência

Publicado na instância combinada `choque-bgr-api`; último restart autorizado:
**2026-10-06T17:46:23.976840836Z**. Às 17:49 UTC a instância permanecia Online,
sem restart adicional. Health retornou HTTP200. Heartbeat foi observado com
idades de 1,2s/1,1s, depois avançou para a próxima amostra de aproximadamente
17:48:30 UTC (cadência normal de um minuto); nenhuma linha marcou clean shutdown.

Validação local: **96 passed**, nove avisos de depreciação de labels do Discord,
sem falhas; Ruff passou. Ensaio remoto sobre backup copiado: cogs26, schema98,
integridade ok, FK0, templates2, photos21, CDD-Coringas50, views persistentes
admin5/member3. Revisão independente sem achados bloqueadores após exigir
`sys.flags.optimize == 0` no runner, evitando desativação dos gates `assert`.

As quatro fontes existentes tinham AST idêntica à release anterior `262d4bc`;
novas fontes/fotos estavam ausentes. Stage restrito e config Discloud byte-idêntica
(CRLF). Instalação conferiu 29 hashes e oito arquivos protegidos; a verificação
posterior repetiu essa comparação, inclusive as três fontes do hotfix de tickets.

## Discord real

- Categoria: `1557086487248502855`, nomenclatura estilizada padrão do servidor.
- Administração: canal `1555011347287384166`, mensagem `1555011349065498786`,
  reutilizados sem apagar histórico; título **ADMINISTRAÇÃO DE INVASÕES**, cinco botões.
- Participação: canal `1557086491329429564`, mensagem `1557086901364854804`,
  título **PARTICIPAÇÃO EM INVASÕES**, três botões.
- Chat: `1557086494148141086`.
- Briefing: `1557086496157077617`.
- Mídias: `1557086497910554674`.
- Registros privados: `1557086512024387605`.

Verificação REST read-only: ACLs das sete superfícies iguais ao plano canônico;
nenhum membro comum sem `invasion.settings` consegue ver administração/registros.
Administradores nativos/owner do Discord possuem bypass inerente; DENY de aplicação
continua bloqueando callbacks. Painéis reais têm os IDs persistentes esperados,
autor correto e canais separados. Replanejamento encontrou zero recursos a criar.
CDD ACTIVE/fotos7; JACARE ACTIVE/fotos14; CoringasCDD50. Nenhuma operação, resultado,
falta ou inscrição fictícia foi criada para testar em membros reais.

### Exceção estreita de planejamento

O dry-run encontrou o cargo apagado `1146622062987841554` ainda referenciado por
uma patente ativa. Não modificar a base de patentes nem `member_role_id`: um wrapper
operacional excluiu **somente esse ID da consulta exata de cargos de patentes**,
após verificar via REST que era o único ID ausente e que os outros 17 existiam.
Settings, RBAC e auditoria usaram o banco original; nenhum cargo substituto ganhou
acesso. As mesmas precondições foram repetidas no apply e na verificação posterior.
O provisionador normal continua fail-closed para cargos ausentes; a limpeza futura
dessa referência global é trabalho separado, não incluído neste deploy.

## Backups e recuperação

- Stage isolado: `/home/user_discloud/_invasion_ux_20261006`.
- Manifesto final SHA256: `46bda5200de3b36cda661b7ca6420157989ef00bfb79dcdb4d1879da32621460`.
- Backup consistente do ensaio final:
  `data/security_backups/choque_bgr-20261006T174040Z.db`, SHA256
  `6de2ff3e74f2a4ee2450e5704f61ad94325917d0e312a50252260dd82f74dcaf`.
- Backup de código: `data/security_backups/invasion-ux-code-20261006.zip`, SHA256
  `2130858a89984dd1b728da06771c313b0eab7de79e9afbbd91ac740be881dbac`.
- Journal de recursos/ACL: setting `invasion_channels_recovery`.

Em falha durante overlay, o runner restaura automaticamente as preimagens. Depois
de publicado, recuperação manual deve limitar-se aos caminhos do manifesto,
restaurando fontes anteriores e removendo apenas os arquivos cuja preimagem era
nula, seguida de restart autorizado. Não restaurar automaticamente o banco vivo
nem apagar canais/histórico; revisar o journal de ACL antes de qualquer reversão.

Main/PR46 e backlog histórico continuam fora desta publicação. O teste CI legado
do instalador anterior continua uma pendência da promoção ampla, não foi mascarado
nem apresentado como aprovado. O arquivo local não versionado `scripts/full_release.py`
foi preservado e não usado no stage, na produção ou neste commit.
