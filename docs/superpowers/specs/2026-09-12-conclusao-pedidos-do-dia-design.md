# Conclusão dos pedidos de 12/09/2026 — Design consolidado

## Escopo aprovado

Esta entrega conclui somente os pedidos feitos em 12/09/2026:

1. impedir que uma contribuição digitada como `50` seja registrada como `50.000.000`;
2. retirar o cronograma semanal agregado antigo e manter uma mensagem persistente por turma;
3. eliminar a resposta tardia falsa ao adicionar ou remover integrantes da equipe de cursos;
4. aposentar a escala automática e exigir que instrutores e auxiliares assumam manualmente;
5. concluir o Painel Geral de Horas e Gestão do Efetivo conforme
   `docs/EFFECTIVE_MANAGEMENT_PANEL_EXECPLAN.md`;
6. revisar integração, recuperação, testes e documentação desses cortes.

Não fazem parte deste fechamento os Prompts Master históricos completos, Neural Core, QG 3D,
reformulação integral do site ou dívidas externas de segurança.

## Estado inicial verificado

Os cinco pedidos já possuem blocos implementados na branch `Desenvolvimento`:

- `deba59c` protege a interpretação de valores financeiros ambíguos e oferece estorno auditado;
- `7ce8435` aposenta o cronograma semanal agregado;
- os callbacks de cadastro e desligamento da equipe reconhecem a interação antes das operações;
- `5541745` adiciona o domínio e a interface do Painel Geral de Horas e Gestão do Efetivo;
- `1e05789` cria a assunção manual por turma e remove os disparadores de escala automática.

Esses commits constituem evidência de implementação, não de produção. O fechamento exige revisão
integrada e validação fresca antes de qualquer pedido de rollout.

## Arquitetura e decisões

### Valores financeiros exatos

`FinancialAidService` permanece a única autoridade para converter texto monetário em centavos.
Entradas curtas sem separador representam reais; entradas longas e ambíguas são rejeitadas com
orientação explícita. Valores grandes somente são aceitos quando usam separadores inequívocos.
Correções de lançamentos confirmados usam estorno imutável e auditado; registros financeiros não
são editados ou apagados silenciosamente.

### Cursos por mensagem individual

`CourseManagementService` continua sendo a autoridade transacional. Regras recorrentes descrevem
curso, data, duração e capacidade, mas não equipe. Cada turma ativa possui uma projeção persistente
no Discord com `Inscrever-me`, `Assumir função` e `Gerenciar`. A Central do Instrutor funciona como
índice resumido e aponta para essas mensagens, sem repetir a grade completa.

Instrutores e auxiliares habilitados disputam uma vaga por operação atômica. Geração recorrente,
duplicação, liberação e recusa nunca convocam outra pessoa. Convocações antigas pendentes são
encerradas de maneira idempotente e não modificam atribuições já existentes.

Callbacks administrativos que podem consultar Discord, banco e cargos reconhecem a interação antes
do trabalho demorado. O resultado posterior é entregue por `followup`, evitando a mensagem falsa de
timeout mesmo quando a mutação já venceu no domínio.

### Painel Geral de Horas e Gestão do Efetivo

`EffectiveManagementService` agrega dados canônicos de membros, ponto, patrulha, cursos, ADV e
situação funcional sem duplicar regras de negócio. `EffectiveManagementCommands` entrega painel
persistente, busca, filtros, paginação, detalhes, exportação e ações humanas autorizadas. O painel é
consultivo: não promove, rebaixa, pune ou desliga automaticamente.

## Sequência de fechamento

1. Auditar os diffs dos cinco commits e mapear seus chamadores com Code Review Graph.
2. Executar testes focados de financeiro, cursos, interações e efetivo.
3. Corrigir qualquer lacuna reproduzida por teste antes de alterar implementação.
4. Executar Ruff, compilação, `main.py --check`, suíte Python completa e `git diff --check`.
5. Reconciliar `docs/PHASE_QUEUE.md`, `docs/REQUEST_LEDGER.md`,
   `docs/IMPLEMENTATION_REPORT.md` e os ExecPlans afetados.
6. Criar commits atômicos e enviar somente para `private/Desenvolvimento`.
7. Apresentar evidências e aguardar autorização explícita para publicar na Discloud.

## Critérios observáveis de aceite

- `50` é interpretado como R$ 50,00 e uma forma ambígua não pode inflar o total.
- Uma correção financeira preserva o ledger por estorno, com idempotência e auditoria.
- O painel agregado antigo não é publicado por worker, startup ou script operacional.
- Toda turma ativa possui uma única mensagem recuperável e a Central aponta para ela.
- Nenhum worker, recusa, liberação ou duplicação escala equipe automaticamente.
- Adicionar ou remover integrante da equipe reconhece a interação antes da operação demorada.
- O painel de efetivo usa apenas dados canônicos, respeita RBAC e não toma decisões administrativas.
- Testes focados e suíte completa passam; Git fica sincronizado sem `.env`, bancos, backups,
  logs ou `.serena` versionados.
- Produção permanece inalterada até uma autorização específica posterior.

## Recuperação e segurança

As migrations são aditivas ou de saneamento limitado às configurações de escala recorrente; não
removem equipe de turmas já materializadas. Mensagens são localizadas por IDs persistidos, editadas
no lugar e recriadas somente quando realmente ausentes. O rollback usa os commits anteriores e não
reescreve ledger, auditoria ou histórico de cursos.

Nenhum teste local conecta o Gateway ou usa credenciais reais. O pacote de deploy, backup remoto,
restart e smoke humano pertencem a um gate separado após autorização do proprietário.
