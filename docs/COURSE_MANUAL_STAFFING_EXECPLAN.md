# Plano de execução — Cursos com equipe assumida manualmente

Este documento acompanha a substituição definitiva da escalação automática de instrutores pelo fluxo de assunção voluntária e manual nas mensagens individuais de turma.

## Resultado esperado

- A Central do Instrutor deixa de repetir a grade completa e passa a ser apenas um painel-resumo com acesso às mensagens individuais.
- Cada turma continua com sua própria mensagem persistente e oferece a ação `Assumir função` para instrutores habilitados.
- Turmas geradas por regras recorrentes nascem sem instrutor ou auxiliar.
- Duplicar turma ou semana não copia a equipe anterior.
- O worker não cria, renova nem encadeia convocações automáticas.
- Convocações automáticas antigas ainda pendentes são encerradas e seus controles são desativados de forma idempotente.
- A atribuição continua atômica: duas pessoas não podem ocupar a mesma vaga.

## Progresso

- [x] Confirmar que o canal `1543694595819311234` usa dados atuais, mas ainda renderiza o layout agregado antigo.
- [x] Mapear mensagens individuais, painel central, geração recorrente, duplicação, convocações e liberação de equipe.
- [x] Implementar o painel-resumo sem duplicar detalhes das turmas.
- [x] Expor a assunção manual diretamente em cada mensagem individual.
- [x] Remover todos os disparadores automáticos de seleção/convocação.
- [x] Impedir que geração e duplicação copiem equipe automaticamente.
- [x] Encerrar projeções de convocações pendentes antigas.
- [x] Cobrir o novo contrato com testes de domínio, UI, worker e recuperação.
- [x] Executar gates focados, suíte completa e revisão de impacto.
- [x] Criar commit e enviar para `private/Desenvolvimento`.
- [x] Publicar na Discloud após autorização explícita e validar runtime técnico.

## Restrições operacionais

- Não publicar na Discloud nem alterar o Discord real sem autorização explícita do proprietário.
- Não remover atribuições já existentes em turmas ativas; a mudança vale para novas gerações e novas duplicações.
- Preservar tabelas e histórico legados para leitura/auditoria, mantendo o fluxo de convocações dormente.

## Critérios de aceite observáveis

1. O painel central não contém a lista agregada com candidatos/instrutores de cada curso.
2. Uma mensagem individual de turma ativa contém `Inscrever-me`, `Assumir função` e `Gerenciar`.
3. Uma turma materializada por regra com equipe legada nasce `WAITING_INSTRUCTOR`, sem equipe e sem confirmações.
4. O worker periódico nunca chama a fila automática de voluntários.
5. Liberar ou recusar uma função não convoca outra pessoa automaticamente.
6. Convocações antigas pendentes ficam encerradas e não podem atribuir uma função.
7. Os testes focados e a suíte completa passam sem regressões.

## Evidência local

- Code Review Graph: risco médio no conjunto alterado; os pontos prioritários foram revisados e
  receberam cobertura focada para UI, worker, domínio, migração e compatibilidade.
- Testes focados: 95 aprovados.
- Suíte completa: 1.015 aprovados, 22 avisos de depreciação preexistentes.
- O código morto dos dois scripts históricos de escala/painel agregado foi removido; ambos agora
  encerram imediatamente com orientação para o fluxo atual.
- Publicação técnica concluída em 2026-09-12: migration 89, health 200, SQLite íntegro,
  aplicação combinada Online com um processo do bot e standalone Offline. O smoke humano das
  interações permanece pendente.
