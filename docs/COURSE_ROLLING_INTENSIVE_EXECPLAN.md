# Cronograma móvel e intensivão — plano de execução

Status em 25/09/2026: janela móvel concluída em `Desenvolvimento`; preenchimento de lacunas implementado e validado localmente; intensivão pendente. Nenhuma etapa deste plano autoriza deploy.

## Contrato confirmado

- O cronograma mostra os cursos do dia atual até 23h59 e dos três dias seguintes, no fuso configurado da guild. Ao virar o dia, o dia encerrado sai e entra o novo terceiro dia futuro.
- Se faltar turma em algum dos três dias futuros, repetir o curso e o horário da última turma do mesmo dia da semana. Sem histórico, sinalizar a lacuna; não inventar curso/horário.
- Aos sábados e domingos, abrir um intensivão às 17h que engloba todos os cursos ativos. Aprovação e conclusão são separadas por curso, nunca uma concessão automática de todos os cargos.
- O intensivão permite múltiplos instrutores responsáveis e múltiplos auxiliares, sem limite numérico. A adesão à equipe é manual.
- Cancelamentos, suspensões e datas bloqueadas não devem ser silenciosamente desfeitos pela rotina automática.

## Entregas e gates

1. **Janela móvel:** geração, publicação, expiração e recuperação entre semanas; testes de meia-noite e da semana seguinte. Concluído em `Desenvolvimento`; suíte completa: 1.138 testes.
2. **Lacunas diárias:** preenchimento transacional e idempotente a partir da última turma do mesmo dia da semana implementado; não ressuscita cancelamentos nem períodos bloqueados e registra lacunas. Suíte completa: 1.140 testes aprovados; Ruff e diff limpos.
3. **Intensivão:** modelar grupo de sete avaliações individuais com uma turma pública por dia de fim de semana; permitir equipe de instrutores e auxiliares sem limite sem atribuir dois papéis conflitantes à mesma pessoa; testar inscrição, presença, conclusão/cargos, cancelamento e migração.
4. **Aceitação:** Ruff, testes focados, suíte completa, revisão de migração e simulação do fluxo do Discord com banco de teste. Conferir diff e segredos antes do commit em `Desenvolvimento`.
5. **Produção:** não publicar nem reiniciar Discloud sem exceção explícita do gate de segurança para o deploy específico, backup válido, plano de reversão e validação observável.

## Descobertas

- `TrainingCommands` materializava apenas a semana atual e conciliava cartões por turma; o cronograma novo usa uma janela diária de quatro datas.
- `CourseManagementService.generate_classes` cria turmas somente a partir de regras ativas; uma lacuna sem regra não é preenchida por essa rotina.
- `course_classes` admite um único `primary_instructor_id`; auxiliares múltiplos já usam `course_class_auxiliaries`. O intensivão não pode fingir que sete cursos avaliados separadamente são uma única qualificação.
- `course_qualifications` tem unicidade por turma e membro, e `enroll_in_class` bloqueia sobreposição de turmas. Um intensivão com sete avaliações precisa de uma sessão agregadora vinculada a resultados/qualificações por curso; uma aprovação global não é compatível com o contrato confirmado.
