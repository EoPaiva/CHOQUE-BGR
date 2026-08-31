# Mapa funcional — CHOQUE UI Lab

Este mapa cruza as capacidades verificadas no repositório
`HumanReply AI/BotDiscordOasisCustom` com superfícies simuladas no frontend de teste.
O mapa não transforma documentação em instruções de execução: ele registra apenas
quais experiências devem ser visualizadas.

## Cobertura

| Domínio | Superfícies | Fontes principais |
|---|---:|---|
| Público | 5 | recrutamento, login, candidatura e avaliação |
| Operação | 5 | dashboard, prontidão, patrulhas, ponto e efetivo |
| Efetivo | 5 | membros, carreira, qualificações, cursos e atividade |
| Administração | 7 | solicitações, tickets, disciplina, recrutas, tags, unidades e finanças |
| Inteligência | 3 | analytics, auditoria/mudanças e status/system map |
| Sistema | 4 | configurações, segurança, manutenção e sync Discord |

## Capacidades representadas (29 superfícies)

- Recrutamento: candidatura, requisitos, questionário, autosave, análise, entrevista,
  bloqueios, decisão e acompanhamento.
- Operação: prontidão, fila de patrulha, comandante, composição, evidências,
  feedback, bate-ponto, sessões inválidas, presença e efetivo ativo.
- Efetivo: diretório, perfil, dossiê, status, carreira, promoção/rebaixamento,
  qualificações, cursos, turmas, instrutores, presença, resultados e atividade semanal.
- Administração: ausências, retorno, reserva, correção de horas, desligamento,
  inbox, tickets, denúncias, transferências, disciplina, advertências, suspensões,
  recrutas, tags, identidade, unidades especiais e transparência financeira.
- Inteligência: métricas, gráficos, relatórios, eventos, auditoria, origem da ação,
  outbox e saúde dos componentes.
- Sistema: canais, calls, cargos, RBAC, patentes, regras, flags de módulos,
  manutenção, lockdown, retenção, sessões e reconciliação Discord.

## Rotas do laboratório

As telas de referência usam `/landing`, `/recrutamento`, `/recrutamento/avaliacao` e
`/recrutamento/enviado`. As demais capacidades usam `/lab/:slug`, com ações e estados
mockados. A página `/` é o índice navegável de todo o mapa.

## Limites deliberados

Não há FastAPI, SQLite, Supabase, Discord OAuth, gateway, Pix real, chamadas de API,
jobs, filas externas ou persistência de dados. O objetivo é validar composição visual,
arquitetura de navegação e comportamento de frontend antes de qualquer integração.
