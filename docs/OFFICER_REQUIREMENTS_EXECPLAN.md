# Formação mínima para Oficialato — 2026-09-02

## Escopo e decisão

- Vínculo ACTIVE em unidade habilitada (special_unit_memberships), não texto do cadastro.
- Conclusão vigente dos sete CURRENT_COURSES; considerar registros no principal e REC2
  explicitamente vinculados, inclusive revogações e estado compartilhado da ponte.
- Promover de Cadete ou acima, inclusive saltar uma patente para acima de Cadete,
  exige esses requisitos. Chegar a Cadete por horas permanece sem exigência de cursos.
- Exigir também no início, edição, envio e aprovação do Oficialato; preservar demais
  critérios existentes, decisão humana, permissões, auditoria e outbox.
- Não rebaixar existentes, desfazer mudanças humanas no Discord, alterar requisitos
  das patentes inferiores nem publicar em produção neste corte.

## Implementação e aceite

- [x] Helper de requisitos em choque/officer_requirements.py; sem nova migration.
- [x] PersonnelService/CareerService: validação dentro da transação da mutação.
- [x] OperationsService: prévia da promoção com unidade e cursos faltantes.
- [x] Testes: vínculo pendente/inativo, sete cursos, ausência de catálogo, revogação,
  isolamento entre servidores, rascunho antigo, mudança antes de decisão, patentes
  inferiores, Cadete e demissões/rebaixamentos preservados.
- [x] Site candidatura-oficial: requisitos legíveis, cursos pendentes, rascunho
  inelegível bloqueado sem apagar respostas; candidaturas concluídas continuam legíveis.
- [x] Revisão independente; pytest focado e completo, Ruff, compileall, main --check,
  secret scan e git diff --check. Atualizar handoffs com evidência real.

## Riscos / recuperação

Verificação e gravação compartilham a transação SQLite para evitar corrida. Histórico
de curso não pode ressuscitar uma revogação posterior. Projeções course-bridge não
podem ultrapassar a data do evento original. Nenhum efeito no Discord em testes.
Rollback de código não altera dados. Preservar trabalho de ADVs, uv.lock e temporários.

## Evidência final de validação

- Casos focados do domínio, API e UI passaram. A API respondeu 409 ao iniciar sem
  formação e ao aprovar depois da perda de unidade, sem alterar o estado IN_REVIEW.
- 112 testes Web passaram (30 arquivos), incluindo cinco de elegibilidade/rascunho.
  npm run lint, typecheck e build passaram. Sem publicação manual do frontend.
- Revisão independente corrigiu o caller fora do par principal/REC2; teste cobre
  caller REC2 aceito e terceiro servidor recusado. Nenhum P1/P2 remanescente no domínio.
- Ruff/compileall/secret scan/diff-check passaram; check isolado com banco temporário,
  sem carregar .env nem conectar Discord: migration 84, 22 cogs, 46 comandos, 37 views.
- A fixture de teste da regra acima de Cadete foi corrigida com sequence_number e
  o teste passou. Fixture do fluxo de API agora inclui formação, mantendo permissões.
- Suíte Python completa após corrigir fixtures: **845 passed, 233 warnings em 691,64s**.
  Avisos são depreciações existentes do discord.py (count/label), não falhas.
- Suíte focada final: 52 testes de requisitos, Oficialato, pessoal e progressão passaram.
- Revisão final independente da UI, fixture/API e helper: PASS sem P1/P2; cinco testes
  da página confirmados pelo revisor. Escopo de publicação permanece fechado.

## Gate Hardness

PASS_WITH_NOTES: requisitos cobertos, testes frescos, domínio/integração revisados,
sem migration nova nem mutação real. Nenhum defeito bloqueante encontrado. A jornada
real no Discord/site de produção não foi executada; publicação depende de autorização,
gates de promoção, backup e verificação pós-deploy. Não confundir testes locais com rollout.

## Compatibilidade e limites

A patente mínima e as horas configuradas para iniciar o Oficialato continuam como
antes; o requisito adicionado é unidade + formação. Não criar promoções automáticas
após Oficialato nem transformar mérito em patente. Regras automáticas antigas que
apontem acima de Cadete retornam MANUAL_ONLY. Papel de instrutor/auxiliar, candidatura
pendente à unidade, matrícula em turma e cursos históricos não satisfazem formação.
Somente registros efetivos de conclusão, concessão e revogação são considerados.
