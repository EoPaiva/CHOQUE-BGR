# Sistema de cursos v2

O módulo `choque.course_system.CourseManagementService` mantém no banco a definição permanente de cursos, categorias, perfis de instrutor, habilitações, agenda recorrente, turmas, fila de espera, reconfirmação, presença, resultados, histórico e Booster.

Migrações 67–69 adicionam o modelo operacional sem apagar dados legados. Turmas recorrentes são materializadas por `generate_classes`; alterações pontuais usam `course_classes.version` e alterações futuras ficam restritas à regra de agenda quando solicitado.

O Command Center expõe `/v1/course-system` para dashboard e administração. O bot mantém uma mensagem única por guild para cronograma semanal e uma mensagem única para a Central do Instrutor, recuperando mensagens apagadas no próximo `on_ready`.

Promoções consultam `course_promotion_rules` tanto no fluxo automático quanto no manual. O seed inicial cria Regras Gerais como requisito global, mas data de vigência, cursos, cargos, instrutores, canais e limites Booster permanecem editáveis no banco.
