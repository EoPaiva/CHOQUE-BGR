# ExecPlan — revisão e simplificação do sistema CHOQUE

## Objetivo

Executar os requisitos de `PROMPT_COMPLETO_CHOQUE.md` de forma incremental, preservando os
contratos existentes, a auditoria, o histórico e as integrações legítimas com Discord. Este plano
não autoriza deploy, migration em produção, alteração no Discord real ou promoção para `main`.

## Limites de segurança

- Desenvolvimento exclusivamente na branch `Desenvolvimento`.
- Banco local/temporário para testes; nenhuma variável ou dado de produção.
- Autorização continua no backend, com auditoria para toda mutação administrativa.
- O bypass administrativo não transforma o proprietário em instrutor nem remove restrições de
  integridade que não sejam permissões administrativas.
- A candidatura pública sem OAuth exige um identificador de retomada não forjável e não pode abrir
  acesso administrativo ou permitir leitura da candidatura de terceiros.
- Cada corte deve incluir reprodução, teste de regressão, implementação mínima e gates relacionados.

## Estado inicial verificado

- Base: `Desenvolvimento` em `1ef700c6e690360b2c5fca4d6ad4d8053a8d4c72`.
- Baseline focado: 85 testes de cursos, treinamento, blacklist e recrutamento aprovados.
- Causa do bug `Gerenciar Curso`: o callback consultava turmas futuras antes de abrir o painel e
  encerrava o fluxo quando não encontrava turma com equipe.
- A regressão OAuth está no frontend. API, domínio e schema já representam candidaturas sem conta
  real por `anonymous_entry`, identidade técnica e campos de verificação nulos.

## Fases e evidências

### Fase 1 — cursos e instrutores

- [x] Fazer `Gerenciar Curso` abrir pelo catálogo ativo sem exigir turma operacional.
- [x] Preservar as ações de turmas existentes após a seleção do curso.
- [x] Exibir estado controlado quando o curso não possui turma operacional.
- [x] Desativar automaticamente perfil manual ou automático quando o membro sai da guild.
- [x] Atualizar as superfícies persistentes após a remoção e permitir retry pelo estado `DIRTY`.
- [x] Consolidar os botões da Central do Instrutor em uma entrada contextual sem perder funções.
- [x] Cobrir concorrência ao assumir/liberar funções e confirmar a política de uma vaga voluntária
  principal e uma auxiliar; auxiliares extras continuam sob gestão administrativa.

### Fase 2 — autorização e blacklist

- [x] Implementar o bypass administrativo central do ID solicitado no `PermissionService`.
- [x] Cobrir Discord e API sem ignorar presença, status bloqueado ou auditoria.
- [x] Criar revogação transacional da blacklist, preservando registro e motivo histórico.
- [x] Adicionar confirmação visual e atualização idempotente do cargo/mensagem.
- [x] Cobrir explicitamente registro inexistente e cancelamento; concorrência/duplo clique já
  possuem regressão.

### Fase 3 — candidatura pública sem OAuth obrigatório

- [x] Confirmar pelo histórico Git a origem exata da regressão.
- [x] Definir contrato público de criação/retomada sem Discord com cookie assinado não forjável e
  expiração de 30 dias.
- [x] Manter os dados Discord reais opcionais no domínio/API sem apagar dados antigos.
- [x] Remover a barreira OAuth das cinco etapas públicas e preservar OAuth administrativo.
- [x] Testar propriedade da ficha, acesso direto, refresh, sessão expirada e envio duplicado.

### Fase 4 — simplificação e legado

- [ ] Inventariar botões/menus dos fluxos alterados e agrupar apenas ações contextuais.
- [ ] Remover handlers, rotas e flags somente depois de comprovar ausência de consumidores.
- [ ] Atualizar especificações, ledger, handoff e relatório de implementação.

### Fase 5 — gates finais

- [x] Ruff, pytest, compileall e `main.py --check`.
- [x] Audit, typecheck, lint, Vitest e build Web.
- [ ] E2E de candidatura, cursos, instrutores e blacklist.
- [ ] QA responsivo e cenários de indisponibilidade/concorrência.
- [ ] Scanner de segredos, `git diff --check` e revisão independente.

## Progresso desta execução

- `Gerenciar Curso` passou a selecionar primeiro o curso canônico.
- Curso sem turma operacional agora abre e informa seu estado, sem o bloqueio antigo.
- Saída do Discord desativa qualquer perfil ativo de instrutor e atualiza os painéis.
- A Central do Instrutor mantém `Gerenciar Curso` em destaque e agrupa ações pessoais; funções de
  coordenação só aparecem no submenu após validação administrativa.
- Instrutores habilitados podem assumir vaga principal ou auxiliar; tomada concorrente possui um
  único vencedor e a liberação pelo próprio responsável remove a atribuição durável.
- Três testes de regressão do gerenciamento e um teste do desligamento automático foram adicionados.
- Bypass global foi centralizado e continua bloqueado para identidade ausente, suspensa ou desligada.
- Revogação de blacklist preserva histórico, é idempotente e remove o cargo atual após confirmação.
- Commit `3da71a5` foi confirmado como origem da regressão OAuth; landing e Server Action voltaram ao
  fluxo guest assinado e a aprovação impede promover a identidade técnica como membro Discord.
- Evidência acumulada: 104 testes dos módulos anteriores; 89 testes de recrutamento/API; 130 testes
  Web; corte Python consolidado com 160 testes; typecheck, ESLint, Ruff, compileall,
  `main.py --check`, audit sem vulnerabilidades, build Next e `git diff --check` aprovados.
- Next.js foi atualizado de 16.3.2 para 16.3.4 e Sharp para 0.35.4 após o audit encontrar avisos
  críticos/altos; quatro assinaturas antigas de páginas foram alinhadas ao contrato atual.

## Próxima ação exata

Cobrir os cenários restantes de cancelamento/registro inexistente da blacklist e de
expiração/acesso direto da candidatura. Depois inventariar os fluxos legados antes de qualquer
remoção, sem apagar handlers ou dados que ainda possuam consumidores.
