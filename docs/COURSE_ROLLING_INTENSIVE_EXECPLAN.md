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

## Diagnóstico de estabilidade do release (26/09/2026)

- O pacote completo baseado em `ef20b28` com três arquivos novos (`choque/course_system.py`, `choque/database.py`, `cogs/training_commands.py`) iniciou a API e o bot, mas o contêiner foi encerrado com `exitCode=137` cerca de um minuto depois. Não houve traceback Python no trecho observado. A última amostra de RAM era aproximadamente 310 MB de 2 GB, e a API reportou `ramKilled=false`; uma amostra não exclui pico transitório nem identifica quem enviou o sinal.
- O rollback do pacote completo estável foi confirmado online. Ele também emitiu avisos 429 do Discord sem cair, portanto 429 isoladamente não explica o encerramento.
- O CLI expõe status e informações do processo atual, mas não um histórico de eventos do host; o rollback substituiu o último `exitCode` consultável. É necessário solicitar à Discloud a causa registrada no host para `choque-bgr-api`, aproximadamente 26/09/2026 23:33 UTC: OOM/cgroup, sinal do supervisor, política da plataforma ou outra causa. Não enviar banco, token nem logs brutos ao suporte.
- No contêiner estável atual, `memory.events` mostrou `oom=0` e `oom_kill=0`; esses contadores pertencem ao contêiner **após** o rollback e não absolvem o contêiner encerrado. O terminal não teve permissão de ler `dmesg` do host.
- Teste sintético novo executa 12 ciclos consecutivos da parte transacional do worker em duas guilds de teste, sem Discord real, e verifica que turmas, sessões, vínculos e histórico não crescem após o primeiro ciclo. Isso delimita essa rota sintética; não reproduz a carga, a base ou a interrupção do host de produção.
- Marcadores opcionais `CHOQUE_COURSE_DIAGNOSTICS=1` identificam as etapas de inicialização e do ciclo automático, com pico de RSS do processo e sem nomes, mensagens ou dados de membros. Ficam desligados por padrão. Servem apenas para um futuro diagnóstico autorizado; não corrigem nem provam a causa do `137`.

### Tentativa diagnóstica autorizada em 27/09/2026 UTC

- Antes do envio, um backup consistente do banco em produção e um restore drill terminaram com sucesso. O pacote foi montado do artefato estável com somente os três módulos de cursos alterados; os marcadores foram ligados apenas nesse artefato. Nenhum banco, backup ou `.env` entrou no pacote.
- O commit na Discloud respondeu 200 e a aplicação iniciou. O primeiro ciclo automático completou geração, lacunas, intensivões e reconciliação nos dois servidores. Os marcadores registraram pico de RSS do processo de 115.908 KiB (cerca de 113 MiB) durante o ciclo; a amostra da plataforma mostrou cerca de 312 MB de 2 GB. Esses pontos não excluem um pico posterior.
- Após a inicialização, a aplicação voltou a ficar Offline com `exitCode=137` e `ramKilled=false`, sem traceback Python capturado. O último marcador foi de término do primeiro ciclo; o encerramento não foi associado a uma etapa específica do worker. Avisos 429 do Discord continuaram presentes, mas já ocorrem no pacote estável sem provocar o mesmo desfecho.
- Foi feito rollback imediato do pacote estável. Os SHA-256 remotos dos três arquivos coincidiram com o artefato estável; `/health` respondeu HTTP 200 e a aplicação permaneceu Online por pelo menos três minutos após a restauração.
- Não repetir o mesmo pacote. A próxima intervenção depende do evento de encerramento no host da Discloud ou de uma hipótese isolável em réplica, com um único componente modificado por vez. Esta tentativa não validou o cronograma novo em produção.

### Próximos gates

1. Obter evento/motivo de encerramento do host. Sem isso, manter `137` como causa externa ao processo Python **não identificada**, não como OOM confirmado.
2. Usar os marcadores por etapa e testar isoladamente geração de lacunas, criação de intensivão, reconciliação de cartões e inicialização de views em réplica sem token Discord real; verificar duração, memória e cardinalidade.
3. Formular uma hipótese única a partir dos dados e criar uma reprodução que falha antes da correção. Após três tentativas de rollout malsucedidas, não repetir deploy completo por tentativa.
4. Publicar apenas com nova exceção explícita do gate de segurança, backup/restauração verificados e rollback pronto; medir saúde sustentada e fluxo no Discord antes de declarar concluído.
