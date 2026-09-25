# Cronograma móvel e intensivão — plano de execução

Status em 25/09/2026: janela móvel, preenchimento de lacunas e intensivão implementados em `Desenvolvimento`. A conciliação local dos cartões foi unificada em ordem cronológica; o aceite no Discord real permanece pendente. Nenhuma etapa deste plano autoriza deploy.

## Contrato confirmado

- O cronograma mostra os cursos do dia atual até 23h59 e dos três dias seguintes, no fuso configurado da guild. Ao virar o dia, o dia encerrado sai e entra o novo terceiro dia futuro.
- Se faltar turma em algum dos três dias futuros, repetir o curso e o horário da última turma do mesmo dia da semana. Sem histórico, sinalizar a lacuna; não inventar curso/horário.
- Aos sábados e domingos, abrir um intensivão às 17h que engloba todos os cursos ativos. Aprovação e conclusão são separadas por curso, nunca uma concessão automática de todos os cargos.
- O intensivão permite múltiplos instrutores responsáveis e múltiplos auxiliares, sem limite numérico. A adesão à equipe é manual.
- Cancelamentos, suspensões e datas bloqueadas não devem ser silenciosamente desfeitos pela rotina automática.

## Entregas e gates

1. **Janela móvel:** geração, publicação, expiração e recuperação entre semanas; testes de meia-noite e da semana seguinte. Concluído em `Desenvolvimento`; suíte completa: 1.138 testes.
2. **Lacunas diárias:** preenchimento transacional e idempotente a partir da última turma do mesmo dia da semana implementado; não ressuscita cancelamentos nem períodos bloqueados e registra lacunas. Suíte completa: 1.140 testes aprovados; Ruff e diff limpos.
3. **Intensivão:** sessão agregadora às 17h de cada sábado/domingo da janela móvel, com snapshot dos cursos ativos, equipe voluntária com vários responsáveis e auxiliares sem limite, inscrição única e resultado individual por curso. `MIGRATION_093` separa inscrições/equipe/resultados do fluxo regular; a qualificação é registrada apenas após aprovação manual do curso, com outbox idempotente. Cartão público único por sessão e cancelamento administrativo. O conciliador reúne turmas normais e intensivões em ordem de data/hora, corrige cartões publicados fora de ordem gradualmente e limita a uma publicação ou exclusão por ciclo. Implementado e testado localmente; aceite real do Discord pendente.
4. **Aceitação local:** Ruff e `git diff --check` limpos; 157 testes focados e 1.155 testes da suíte completa aprovados em 25/09/2026. A simulação usa banco de teste e canais falsos; o comportamento no Discord real ainda precisa ser observado após um deploy especificamente autorizado. Conferir diff e segredos antes do commit em `Desenvolvimento`.
5. **Produção:** não publicar nem reiniciar Discloud sem exceção explícita do gate de segurança para o deploy específico, backup válido, plano de reversão e validação observável.

## Descobertas

- `TrainingCommands` materializava apenas a semana atual e conciliava cartões por turma; o cronograma novo usa uma janela diária de quatro datas.
- `CourseManagementService.generate_classes` cria turmas somente a partir de regras ativas; uma lacuna sem regra não é preenchida por essa rotina.
- `course_classes` admite um único `primary_instructor_id`; auxiliares múltiplos já usam `course_class_auxiliaries`. O intensivão não pode fingir que sete cursos avaliados separadamente são uma única qualificação.
- `course_qualifications` tem unicidade por turma e membro, e `enroll_in_class` bloqueia sobreposição de turmas. Um intensivão com sete avaliações precisa de uma sessão agregadora vinculada a resultados/qualificações por curso; uma aprovação global não é compatível com o contrato confirmado.
- O novo fluxo guarda a equipe e os inscritos na sessão. Uma turma interna concluída por curso só é criada ao registrar a primeira aprovação daquele curso; essas turmas internas não aparecem no cronograma regular nem servem como fonte para preencher lacunas diárias.
- A aprovação no intensivão preserva pré-requisitos, patente mínima e habilitação do instrutor por curso. Uma segunda aprovação idêntica é idempotente; resultado conflitante requer revisão administrativa, não sobrescrita silenciosa.
- O cartão fica visível durante o dia do intensivão e some após a meia-noite ou cancelamento. A ordem relativa entre cartões normais e cartões de intensivão é reconciliada por horário dentro de cada canal, com no máximo uma exclusão/publicação por ciclo; a ordem visual real ainda precisa de aceite após um deploy autorizado.
