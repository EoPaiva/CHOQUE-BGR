# ExecPlan — Painel Geral de Horas e Gestão do Efetivo

## Objetivo

Entregar no canal `1548309456520085574` uma única mensagem persistente de gestão do
efetivo, baseada exclusivamente nos membros, patentes, pontos, ajustes, progressão
e registros administrativos canônicos. O painel fornece fatos para decisão humana;
ele não promove, rebaixa, pune ou desliga automaticamente.

## Limites operacionais

- Desenvolvimento e checkpoints acontecem somente na branch `Desenvolvimento`.
- Commit/push não autorizam deploy, migration, restart ou mutação no Discord real.
- A Discloud só pode ser atualizada após autorização explícita do proprietário.
- `.env`, bancos, backups, logs e segredos nunca entram no Git.
- A ponte de cursos descrita no prompt é contexto histórico; não faz parte deste
  corte e não será reexecutada.

## Fontes canônicas reutilizadas

- `members` e `ranks`: identidade, situação e patente.
- `shifts`, `shift_segments`, `shift_adjustments`: horas válidas, inclusive pontos
  abertos e recortes que atravessam períodos.
- `career_progression_rules` e `personnel_actions`: progressão e histórico real.
- `punishments`, afastamentos e serviços disciplinares: dados administrativos.
- `SettingsService`, RBAC e tabela `panels`: configuração, permissões e mensagem
  persistente já adotadas pelo projeto.

## Arquitetura escolhida

1. Uma projeção de leitura `EffectiveManagementService` agrega todos os membros em
   lote. CTEs distintas evitam multiplicação entre segmentos e ajustes e eliminam
   N+1.
2. Janelas de tempo são resolvidas no timezone configurado, com fim exclusivo.
   Segmentos são recortados por sobreposição, não pela data de abertura do ponto.
3. Cache curto é local, limitado por guild/período/ordenação, e possui invalidação
   explícita. Dados administrativos não entram no cache público.
4. A mensagem pública apresenta a semana atual e os dez primeiros. Filtros,
   pesquisa, paginação, perfil e posição são respostas privadas por usuário.
5. Um coordenador no cog serializa e agrupa atualizações. Eventos de ponto e membro
   invalidam o cache; um ciclo leve é somente rede de segurança.
6. O ID da mensagem usa `SettingsService.upsert_panel` com um novo tipo estável.
   Mensagem apagada é recriada; componentes têm `custom_id` persistente.

## Etapas e progresso

- [x] Ler o prompt completo e separar requisitos ativos de histórico operacional.
- [x] Mapear serviços atuais de atividade, ponto, carreira, RBAC e painéis.
- [x] Identificar N+1 do quadro semanal e a fórmula canônica de sobreposição.
- [x] Implementar janelas completas, projeção agregada, ordenação e cache.
- [x] Implementar perfil factual, consistência, tendência, progressão e histórico.
- [x] Implementar painel persistente e interações privadas concorrentes.
- [x] Integrar invalidação por eventos e sincronização periódica leve.
- [x] Cobrir 1/10/11/150+ membros, zeros, empates, ponto aberto, fronteiras,
      paginação, busca, permissões, cache, concorrência e recuperação de mensagem.
- [x] Rodar Ruff, compile, `main.py --check`, testes focados e suíte completa.
- [x] Revisar diff, segurança, desempenho e compatibilidade.
- [x] Commit e push em `private/Desenvolvimento` após gates verdes.
- [x] Publicar na Discloud após autorização explícita e validar o runtime técnico.

## Critérios observáveis de aceite

- Uma consulta de ranking retorna também membros com zero horas e ordenação estável.
- Um ponto `31/08 23:00 → 01/09 02:00` soma somente duas horas no dia `01/09`.
- Um ponto aberto cresce conforme o relógio sem escrita artificial no banco.
- O painel público mantém uma mensagem; exclusão causa recriação controlada.
- Dois usuários podem paginar/filtrar sem alterar a visualização um do outro.
- Dados disciplinares e ações de comando ficam bloqueados por `activity.manage`.
- A interface de promoção existente é reutilizada; nenhuma segunda decisão é criada.
- O custo do ranking não cresce como uma consulta por membro.
- Reinício restaura componentes e não cria mensagens duplicadas.

## Descobertas e decisões

- O `ActivityService.current_dashboard` atual executa `total_for_member` e consulta
  de isenção dentro de um loop; ele continuará compatível, mas o novo painel não o
  utilizará.
- `ShiftService.total_for_member` já define a semântica válida de segmentos,
  ajustes e pontos abertos. A projeção em lote deve reproduzir essa semântica.
- O sistema atual já separa `activity.view.self`, `activity.view.all` e
  `activity.manage`; não será criado RBAC paralelo.
- O painel público não terá estado de paginação global. Os botões abrem uma sessão
  privada com estado pertencente ao usuário.
- A revisão adversarial encontrou e corrigiu três riscos antes do gate completo:
  perfil sem resumo estatístico, interações demoradas sem ACK inicial e ajustes/
  validações manuais que não invalidavam o painel.
- A última atividade operacional usa o ledger de ponto; `last_activity_at` do
  cadastro é apenas fallback quando nunca houve sessão válida.
- Indicadores do comando usam limiares explícitos: baixa atividade fica abaixo da
  média semanal e acima de zero; tendência exige variação superior a 10%; próximo
  do requisito significa faltar até 10% ou uma hora, o que for maior.
- A migration 88 permaneceu estritamente aditiva e foi validada tanto em banco
  atual quanto no fixture legado iniciado na versão 8.
- Gate final integrado em 12/09/2026: 1.015 testes aprovados; Ruff, compilação, carregamento
  dos 23 cogs, `main.py --check` e `git diff --check` aprovados.

## Rollback

O novo painel usa tipo de mensagem e cog próprios. Antes de deploy futuro, rollback
consiste em desabilitar o carregamento desse cog ou restaurar o commit anterior. As
tabelas canônicas não são reescritas e nenhuma migration destrutiva é necessária.
