# Mapa funcional — CHOQUE UI Lab

Este mapa cruza as capacidades verificadas no repositório
`HumanReply AI/BotDiscordOasisCustom` com superfícies simuladas no frontend de teste.
O mapa não transforma documentação em instruções de execução: ele registra apenas
quais experiências devem ser visualizadas.

## Cobertura

| Domínio | Superfícies | Fontes principais |
|---|---:|---|
| Público | 6 | recrutamento, login, candidatura, avaliação e acesso visitante |
| Operação | 5 | dashboard, prontidão, patrulhas, ponto e efetivo |
| Efetivo | 8 | membros, perfil, carreira, qualificações, cursos, honrarias, hierarquia e atividade |
| Administração | 9 | solicitações, tickets, disciplina, recrutas, oficialato, registro, tags, unidades e finanças |
| Inteligência | 3 | analytics, auditoria/mudanças e status/system map |
| Sistema | 5 | configurações, segurança, manutenção, backups e sync Discord |

## Capacidades representadas (37 superfícies)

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
  manutenção, backups, lockdown, retenção, sessões e reconciliação Discord.

Além das rotas de tela do portal, o mapa inclui as superfícies de apoio encontradas
no checkout real: portão de registro, acesso de visitante, candidaturas a oficial,
perfil operacional, honrarias, sistema avançado de cursos e hierarquia. Todas são
representadas por fixtures e estados locais; nenhuma dependência do backend é
carregada pelo UI Lab.

## Rotas do laboratório

As telas de referência usam `/landing`, `/recrutamento`, `/avaliacao`,
`/recrutamento/avaliacao` e
`/recrutamento/enviado`. As demais capacidades usam `/lab/:slug`, com ações e estados
mockados. A página `/` é o índice navegável de todo o mapa.

## Limites deliberados

Não há FastAPI, SQLite, Supabase, Discord OAuth, gateway, Pix real, chamadas de API,
jobs, filas externas ou persistência de dados. O objetivo é validar composição visual,
arquitetura de navegação e comportamento de frontend antes de qualquer integração.
