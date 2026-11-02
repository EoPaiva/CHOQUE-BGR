# Tickets restritos à equipe — ExecPlan de 02/11/2026

## Pedido e aceitação

Criar cargo de tickets, restringir a equipe por esse cargo e preservar o acesso do
solicitante ao próprio ticket aberto, confirmado pelo proprietário. Sem atribuição
automática: a equipe ainda não foi indicada. Dono do servidor e cargos com permissão
Discord Administrador ignoram overwrites de canais, por limitação da plataforma já
explicada. A autorização de publicar os blocos concluídos foi dada nesta sessão.

Não alterar retenção: fechamento e transcrição mantêm o comportamento existente;
não recriar salas históricas apagadas nem abrir transcrições a terceiros. Não alterar
patentes, horas, registros de solicitações ou permissões de módulos não relacionados.

## Progresso

- [x] Reproduzir o acesso por cargo de comando e criar testes que falhavam.
- [x] Flag opt-in ticket_role_exclusive e cargo canônico ticket_responsible_role_id.
- [x] Guardas Discord antes de bypass administrativo; role atual em cada interação.
- [x] Proteger filas legadas que utilizavam recruitment.review para service_tickets.
- [x] Proteger API/inbox/dashboard com projeção canônica do cargo.
- [x] Salas novas/reabertas sem grants de comando ou participantes individuais.
- [x] Conferência de transcrição aceita o cargo dedicado; nenhum acesso público.
- [x] Preflight somente leitura e testes/revisão independentes.
- [x] Recusar recursos errados, categorias com filhos fora do escopo e cargo ambíguo.
- [x] Painel compartilhado recebe somente entrada genérica, sem contagens; opção
      explícita de preservar o canal exige edição e GET real da mensagem registrada,
      autoria do bot, dados genéricos e componentes preservados.
- [x] Concluir ensaio sobre fontes reais e cópia consistente do banco no provedor.
- [ ] Aplicar delta de fontes, reiniciar e conferir API, heartbeat, schema e hashes.
- [ ] Criar cargo sem permissões globais e sem distribuir a membros; perfil mínimo.
- [ ] Configurar IDs/flag, reconciliar salas existentes/arquivos/categorias/transcrição.
- [ ] Confirmar ACLs e painel por REST; atualizar handoffs, commit/push privado.

## Evidência atual e limitação de publicação

217 testes direcionados passaram na cópia isolada; 21 testes adicionais passaram
após refinamentos da política, antes do ajuste final aditivo do instalador. Revisões
focais aprovaram as guardas e o rollout. Suíte integral: 1.603 passed, 1 skipped,
1 failed; falha histórica do instalador Security no fingerprint de choque/bot.py,
reproduzida sem mudanças desse arquivo no corte. Não foi relaxada a verificação.

Produção ainda não foi alterada por este lote. Dois guards abortaram a preparação:
catálogo real omite migration93, e require_ticket_operator tem helper anterior não
presente no Git. O overlay preserva ambos; não substituir arquivo completo.
O catálogo só aceitará referência integral ou a omissão conhecida93 e acrescentará
103, sem aplicar93/102. Os helpers de tickets foram recuperados e versionados; cinco hashes reais conferiram no Python3.14 remoto. O ensaio seguinte identificou caminho relativo no próprio instalador; corrigido com caminhos absolutos e novo sandbox por tentativa, com teste. Nova preparação está em execução.

## Execução e recuperação

Scripts: scripts/admin_centers_release.py e scripts/ticket_role_access_rollout.py.
O primeiro prepara candidatos por símbolos com preimage/hash, ensaia a migração103
em cópia interna e verifica que as linhas antigas permanecem iguais; somente então
permite apply. Backups consistentes e ACL snapshots ficam no provedor, nunca no Git.
O segundo usa REST com timeout, retry de429 e operações seriais espaçadas; sem Gateway,
leitura de mensagens de usuários, envio de aviso ou concessão de cargo a membros.

Se o rollout parcial falhar, manter a política restritiva e retomar a reconciliação,
sem reabrir acessos automaticamente. Reversão do código preserva banco/histórico;
reversão das ACLs depende do snapshot interno e de avaliação específica, pois alarga
acesso. Nenhuma restauração cega de banco vivo é autorizada por este procedimento.

## Retomada exata

Ler este plano e ADMIN_CENTERS_EXECPLAN_20261102.md. Conferir Git e preservar ciclo
local/102/.serena. Continuar pelo primeiro item não marcado acima. Depois da publicação,
usar REST para evidência técnica; clique humano no ticket e na Central Administrativa
continua sendo uma etapa separada. Main/site/backlog não são promovidos implicitamente.


## Gate remoto concluído

Ensaio aprovado no Python3.14 do provedor: schema103, todas as linhas anteriores
preservadas e bootstrap sem Gateway.14 candidatos,235 arquivos protegidos, backup
consistente schema101. Próximo passo: apply do código, restart, verify e rollout REST.
Ainda sem cargo/ACL aplicados neste checkpoint. Não enviar seus backups ao Git.
