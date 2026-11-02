# Sistema de cursos v2

O módulo `choque.course_system.CourseManagementService` mantém no banco a definição permanente de cursos, categorias, perfis de instrutor, habilitações, agenda recorrente, turmas, fila de espera, reconfirmação, presença, resultados, histórico e Booster.

Migrações 67–74 adicionam o modelo operacional sem apagar dados legados. A migração 74 separa os cargos de conclusão dos cargos específicos de Instrutor/Auxiliar. Turmas recorrentes são materializadas por `generate_classes`; alterações pontuais usam `course_classes.version` e alterações futuras ficam restritas à regra de agenda quando solicitado.

O Command Center expõe `/v1/course-system` para dashboard e administração. No canal do cronograma, o bot mantém uma mensagem individual por turma disponível. A janela operacional inclui o dia atual e os três dias seguintes no fuso configurado da guild, mesmo quando atravessa o fim da semana. À meia-noite local, remove as mensagens do dia encerrado e passa a materializar/publicar as turmas do novo terceiro dia futuro. Cursos cancelados não permanecem no cronograma. A reconciliação publica no máximo uma mensagem nova por ciclo de um minuto para limitar chamadas ao Discord. A Central do Instrutor mantém seu painel próprio.

A janela de exibição não inventa cursos ou horários: turmas recorrentes dependem de regras de agenda ativas. Para cada um dos três dias futuros que esteja sem turma e sem regra ativa, o bot repete o curso e horário da última turma do mesmo dia da semana, sem copiar instrutores ou auxiliares. A criação é transacional e idempotente. Se não houver histórico, ou se existir cancelamento, regra ativa não materializada ou bloqueio de agenda, a lacuna é registrada uma vez por mudança de situação para revisão; a rotina não desfaz decisões administrativas.

O catálogo ativo contém Regras Gerais / Corporativas, Códigos Q, COPOM, Abordagem, Drop / Posicionamento, Dirigibilidade e Direção / P1 e Dosimetria. Definições anteriores permanecem inativas apenas para preservar histórico e auditoria.

Instrutores e auxiliares escolhem um ou mais cursos pelo painel persistente. A seleção substitui atomicamente a anterior, é preservada entre reinícios e sincroniza cargos específicos por curso. A aprovação de aluno registra a qualificação e agenda a entrega idempotente do cargo de conclusão pelo outbox.

Promoções consultam `course_promotion_rules` tanto no fluxo automático quanto no manual. Regras Gerais / Corporativas é o requisito global inicial; data de vigência, cursos, cargos, instrutores, canais e limites Booster permanecem editáveis no banco.
