# ExecPlan ativo: Invasões simples e canais separados

## Pedido e horário

Pedido recebido em 01/10/2026: continuar às 00:32, simplificar toda a UX para usuários leigos,
configurar os dois templates a partir das fotos, separar administração/participação e publicar
após validação. Ao verificar o relógio eram 00:40 de 01/10 em America/Sao_Paulo; a próxima
ocorrência era **02/10/2026 às 00:32**. O proprietário cancelou a agenda e ordenou executar agora
em 01/10/2026; automação excluída com confirmação. Não interpretar isso como autorização para trabalhar em
outros módulos ou publicar o backlog histórico.

## Retomada mínima

1. Verificar Git/status sem sobrescrever trabalho local. Checkout de desenvolvimento:
   `C:\Users\mateu\OneDrive\Documentos\ChatGPT\Discord\CHOQUE-BGR-Desenvolvimento`.
2. Ler AGENTS.md, PROJECT_STATE.md, SESSION_HANDOFF.md, docs/INVASION_MODULE_EXECPLAN.md e
   docs/INVASIONS_OPERATIONS.md. Ler a especificação original
   `C:\Users\mateu\Downloads\PROMPT_COMPLETO_MODULO_INVASAO_CHOQUE.md` quando necessário.
3. Release anterior: PR45/main262d4bc, migrations95–98, bot/API operacionais. Painel criado em
   canal1555011347287384166/mensagem1555011349065498786. CERBERUS confirmado por REST com quatro
   botões; Invasões com cinco. Não fazer pacote completo: runtime tem drift preexistente.
4. O site recebeu só reparo de dependências preservando a base já publicada; não mexer no site
   neste corte. Não promover os commits antigos de Desenvolvimento.

## Requisitos de UX

- Remover entradas técnicas visíveis: JSON, linhas CSV, códigos de template, versões CAS,
  IDs internos e nomes de estados de banco. Esses detalhes ficam internos.
- Escolher CDD ou Jacaré por menu e usar campos com linguagem simples, preenchimento automático,
  listas e exemplos. Alterações devem preservar CAS, RBAC, auditoria e persistência.
- Manter todas as funções operacionais já exigidas: criar/gerenciar operações, templates e
  posições, candidatar-se, setagem, titular/reserva, assentos, presença/check-in, substituições
  humanas, liderança, mídia/resultados, validação, encerramento/histórico e notificações.
- Separar menus administrativos dos menus dos membros; a separação visual nunca substitui
  verificação de permissão no servidor, inclusive em botões antigos e após restart.
- Cobrir timeout de interações (ack antes de I/O quando aplicável) e erros úteis para leigos.

## Templates e imagens reais

Pastas fornecidas pelo proprietário (21 imagens verificadas):

- `C:\Users\mateu\OneDrive\Imagens\cdd`: 7 PNGs, Bailão, Beco GTR, estrada de terra P3,
  P1/P2/P3 e Sofá.
- `C:\Users\mateu\OneDrive\Imagens\jacare`: 14 PNGs, Antiga lavagem, Bailão, Corredor infinito,
  Curvas1/2, Esquina praia, Labirinto, Observatório, P1/P2, Palácio, Parkour, Tronco/Tronco baixo.

Inspecionar visualmente todas as fotos e suas escritas/marcações antes de modelar as posições.
Não inferir vagas/capacidades apenas dos nomes dos arquivos nem inventar mapa ou assentos.
Preservar originais e suas marcações, usar o importador/renderer existente e armazenamento
persistente sem EXIF desnecessário. Configurar CDD e Jacaré no fluxo simples; se faltar um dado
operacional factual (ex.: capacidade dos Coringas), perguntar apenas esse dado e continuar os
itens independentes. Não declarar template pronto se a configuração necessária ainda faltar.

## Discord: uma categoria, acessos separados

- Criar/reutilizar idempotentemente uma categoria exclusiva de invasões, seguindo os nomes,
  fonte/estilo e separadores efetivamente usados nos canais atuais do servidor.
- Painel de administração: somente administradores autorizados podem ver; não permitir acesso
  de membro comum via cargo extra, botão antigo, parent/category ou overwrite residual.
- Canal de participação separado para membros comuns aprovados, com apenas ações de membro.
- Chat de invasão e canais necessários de briefing/orientações/mídia/logs, apenas os úteis ao
  fluxo. Logs e gestão restritos; delimitar upload/visibilidade conforme função.
- Categoria administrativa não deve bloquear inadvertidamente participação/chat; conferir
  permissões efetivas dos dois perfis, ACL canônica, prevenção de duplicatas e mensagens.
- Não apagar histórico/canais existentes nem sobrescrever ACL desconhecida. Migrar/atualizar o
  painel atual com plano reversível, mantendo compatibilidade dos IDs persistentes necessários.

## Execução e gates

Manter um plano vivo do corte; usar desenvolvimento em Desenvolvimento. Retomar procedimentos
instalados de codebase-memory/skills conforme AGENTS sem repetir auditorias já suficientes.
Testar primeiro o delta: UX/callbacks, permissões admin versus membro, CAS/concorrência/restart,
templates/importação/renderer e canais idempotentes. Revisão independente de segurança e QA
proporcional. Ampliar somente pelo impacto; não repetir suítes sem mudança relevante.

Decisão posterior do proprietário: **Não; deixe pronto em Desenvolvimento**. Esta decisão
substitui a publicação anterior para este corte: não criar branch/PR, não promover main,
não fazer push, deploy, migrations ou mutações no Discord real. Preparar código e testes locais.
Uma futura publicação exige nova autorização e backup consistente/instalação delta preservando
drift, API HTTP200, Online/heartbeat avançando, DB integrity/fk, painel/mensagens/ACL por REST.
Não simular punições, faltas ou resultados em membros reais.
Não ler/expor segredos; autenticação interna pelos mecanismos configurados. Usar EoPaiva apenas
para publicar quando necessário e restaurar MateusNotazz, preservando a conta/config do Claude.

Registrar evidência verdadeira e limitações; não prometer 100% com base apenas em compilação ou
health. Se houver dado obrigatório não confirmado ou gate falho, não publicar essa parte.
Atualizar handoff, informar canais/como usar e finalizar a tarefa agendada sem repetição diária.

## Achado operacional anterior

Ativação inicial teve timeout524; somente o auxiliar foi encerrado e retry limitado idêntico
concluiu. Em bootstrap parcial, setup_hook pode abrir aiosqlite antes de _initialized e close
não limpar conexão se houver exceção; tratar com teste focado se este fluxo for alterado.
Não atribuir ao bot uma queda que não aconteceu nem afirmar causa transitória não provada.

## Plano de execução e donos exclusivos

1. Menus: trabalhador UX possui cogs/invasion_commands.py, novo cogs/invasion_ui.py e testes UX.
   Preservar IDs persistentes e domínio, versões internas; formas legíveis e seletores paginados.
2. Canais: trabalhador canais possui novo scripts/provision_invasion_channels.py e testes ACL.
   Somente prepare/teste; nenhuma ação remota pelo trabalhador. Categoria/canais idempotentes,
   administração versus participação, permissões RBAC e DENY efetivos, recuperação sem exclusão.
3. Integrador: inspecionar todas as fotos, catálogo/importação/renderer, templates/configurações,
   integração dos contratos entre UI e provisionador e documentação, somente Desenvolvimento.
4. Revisão independente e gates focados→relacionados; ensaio de banco/código e backup antes
   de publicação, confirmação API/bot/ACL/painéis. Relatar dados faltantes em vez de inventar.

Risco principal: acesso de membros ao painel administrativo por overwrites/cargos e botões antigos;
revalidar live_member/RBAC/DENY em cada ação. Riscos adicionais: CSV/JSON/IDs transformados em
escolhas incorretas, perda de CAS, foto/região trocada, duplicatas de canais/painéis e drift remoto.
Não executar rollback destrutivo do DB nem testes fictícios sobre membros reais.

- [x] Agenda cancelada; estado Git preservado (Desenvolvimento7aefee2).
- [x] Fotos e marcações inspecionadas integralmente: 21 referências, sem assentos individuais.
- [x] UX simples implementada mantendo funções; outras favelas podem ser adicionadas por wizard.
- [x] Provisionador de canais/ACL idempotente implementado/testado, sem execução remota.
- [x] Templates e assets persistentes preparados; CoringasCDD50 confirmado pelo proprietário.
- [x] Integração, revisão independente e evidências locais suficientes.
- [x] Publicação excluída por decisão explícita; deixar pronto em Desenvolvimento.

Grafo indisponível (MCP transport closed em 01/10); usar leitura/rg dos quatro caminhos conhecidos
e seus testes como fallback, sem afirmar completude do índice. Coringas da CDD foi confirmado
explicitamente pelo proprietário: **50 vagas**, frequência63, 2 reservas.

## Fechamento local — 01/10/2026

Status: **PASS_WITH_NOTES**, pronto localmente em Desenvolvimento, sem commit/push/promover/deploy.

Validação final fresca após os reparos:

```powershell
.venv/Scripts/python.exe -m pytest -q tests/test_invasions.py tests/test_invasion_runtime.py tests/test_invasion_assets.py tests/test_invasion_ux.py tests/test_invasion_channels.py tests/test_invasion_activation.py tests/test_invasion_release_delta.py
```

Resultado: **104 passed, 1 skipped, 9 warnings, 45.03s**. O skip é criação de symlink não
permitida por esta conta Windows; avisos são depreciação de label nos testes Discord.
Ruff check e format --check dos 11 arquivos Python alterados/novos passaram; compileall passou.
git diff --check sem erros. SHA256 dos 21 PNGs copiados idênticos aos originais fornecidos.

Revisão independente de assets/domínio sem achados bloqueantes; 11 testes focados e prova
de escopo/seleção, seguida de revisão dos nomes/snapshots e teste do wizard. Hardening aplicado:
manifest corrompido recuperável, marcadores numéricos normalizados, regressão de foto/bundle/cache.
Cache não possui GC automático (preexistente); não prometer retenção ilimitada sem operação de disco.

Revisão independente UX/ACL encontrou e teve reparados quatro pontos: DENY antes do bypass
owner/admin, acesso operacional sem alargar o painel admin, lista de substitutos restrita ao
esquadrão do líder e unicidade atômica dos nomes das favelas. Reteste independente dos reparos:
13 casos UX + 5 ACL passaram; nenhum novo achado acionável reportado. O relatório final desse
revisor foi interrompido por limite da plataforma; o integrador conferiu o snapshot congelado
e executou a suíte consolidada acima. Não ocultar essa limitação da trilha de evidência.

Painel administrativo só é publicado após checagem de visibilidade privada. Botões persistentes
de membros têm participação, liderança e Área do responsável; esta última abre gestão/setagem
privadas conforme autorização, sem conceder acesso a chat/mídias/participação. Upload usa
`foto Nome da favela`; nomes equivalentes não criam ambiguidades em sessões concorrentes.
Visual pagina em grupos de 100, incluindo a possível escala CDD de 101 sem omissão silenciosa.

Limites intencionais: nenhum teste ou alteração no Discord real, banco real, API ou produção;
concorrência do provisionador testada somente no processo. Discord Administrator/proprietário
contornam ACLs de canal por definição da plataforma, mas ações do bot respeitam DENY efetivo.
Wizard incompleto é privado e transitório, não cria template parcial; reabra após restart.
Fotos são referências anotadas, não assentos individuais; novas favelas dependem de fotos humanas.
Uma futura publicação precisa de autorização nova, pacote delta incluindo os novos módulos/UI
e todos os assets, backup, provisionamento/verificação real de ACLs/painéis e smoke API/bot.
O instalador/ativador da release anterior não constitui um pacote completo deste novo corte.
