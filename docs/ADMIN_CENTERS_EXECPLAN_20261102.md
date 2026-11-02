# Centrais de Pendências e Entregas — ExecPlan

## Escopo autorizado

Pedido refere-se à numeração da resposta final do estudo:1 Central de Pendências;
3 Comprovante de concessões e saúde das filas.5 Escala por cobertura foi somente
explicada e não será implementada. Interface Discord na Central Administrativa,
somente botões, seletores e formulários, completa e simples. Preservar produção e
o trabalho local do ciclo de horas. Sem comandos novos, decisões genéricas, replay
de filas, alteração de cargos, horas, patentes ou permissões por estas centrais.

## Contrato observável

**Pendências:** acesso em Processos e no atalho Inbox de Operações; filtros por
fonte/atraso/responsável, busca, paginação e prioridade por antiguidade. Cartão com
origem, situação, idade, responsável do acompanhamento, prazo e próximo passo.
Assumir/atribuir acompanhamento e definir prazo com confirmação e auditoria;
essas ações não assumem/aprovam/negam o processo original. Abrir seu fluxo nativo
preserva o motor de decisão e suas permissões. Motivo da espera quando houver
informação canônica; indicar claramente quando não foi registrado.

Metadados de acompanhamento separados do processo, em migração aditiva independente;
CAS por versão e validação de que o item ainda está pendente na mesma guild.
Permissão admin.inbox.view mais a permissão da fonte em cada consulta/interação.
Prazos de acompanhamento não expiram solicitações. Assumir é do próprio operador;
atribuir a terceiros/alterar prazo exige settings.manage e responsável elegível.

**Entregas:** botão em Processos; saúde por fluxo/guild distinguindo pendência,
cooldown, processamento, tentativas esgotadas, fora da janela e estados concluídos.
Auditoria pendente não equivale a mensagem falhada; supressões/coalescências e
datas legadas são explícitas. Medalhas não têm teto10 de tentativas. Receipts por
membro com confirmação de cargo, aviso e datas; reação não é inferida do banco.
Botão Conferir no Discord é somente leitura, com timeout e status inconclusivo para
403/timeout. Orgs COMPLETED espera pedido removido; REJECTED não espera cargo.
Carreira histórica é mostrada como registro, sem exigir cargo de promoção antigo.

## Ledger e fronteiras

- L3 por permissões, metadados administrativos e leitura do Discord real em clique.
- Budget proporcional; máximo2 builders independentes; trabalho de escrita disjunto.
- Nenhuma publicação/restart/migração em produção nesta implementação sem autorização
  específica aplicável após gates e resultado concreto revisável.
- Hardness V2 não está no caminho configurado neste PC; aplicar os gates disponíveis.
- Alterações preexistentes de ciclo: README,bot,database,effective_management,rbac,
  shift_accounting_schema,shifts,adapters e fixtures/testes. Não incluir por acidente.
- Schema102 pertence ao ciclo local; reservar103 para metadados independentes, sem
  depender102. Validar também o corte isolado sobre HEAD/schema101. Fazer staging
  seletivo da importação/registro103, preservando o diff102 no working tree.

## DAG e ownership

1. [x] Exploração focal, leitura de instruções, explicação5 e requisitos de UI.
2. [x] Pendências: migração 103, serviço, interface e testes próprios.
3. [x] Entregas: serviço e interface estritamente leitores, com testes próprios.
4. [em andamento] Gate isolado: 179 testes direcionados passaram; suíte integral em execução.
5. [x] Revisões independentes focais de função, segurança e regressões; achados corrigidos.
6. [em andamento] Seis handoffs atualizados; registrar gate integral e conferir staged antes de commit/push privado.

Arquivos do builder Pendências: choque/admin_center_schema.py,choque/pending_center.py,
cogs/pending_center.py e testes novos; pode extrair o catálogo de fontes de
choque/operations.py sem alterar seu contrato legado. Principal é dono das integrações em
cogs/personnel_commands.py,cogs/operations_commands.py e do registro103 no banco.
Entregas: choque/delivery_center.py,cogs/delivery_center.py e testes correspondentes.
Não alterar serviços/dataclass/COGS nem criar outro Gateway: instanciar leitores
sob demanda a partir dos serviços existentes. Web continua com seus contratos atuais.

## Gates e recuperação

Testar isolamento por guild/fonte, revogação de permissão, seleção forjada, item
resolvido durante edição, CAS concorrente, prazos, busca/páginas e limites Discord;
verificar callbacks reconhecidos antes de I/O lento e navegação Voltar/Atualizar.
Testar estados reais das filas e não vazar payloads/erros brutos. Verificador de
Discord não concede cargo, envia mensagem nem reage. Regressões Orgs COMPLETED,
rejeitado, medalha sem reação persistida, API negada e timeout.

Reversão de código remove novas entradas/views. Migração é aditiva e metadados de
acompanhamento não alteram os processos originais; não restaurar banco vivo nem
apagar histórico. Registrar migração/versionamento e estado de deploy separadamente.

## Capacidade observada

Exploradores iniciais retornaram limite de uso e um modelo alternativo estava sem
capacidade. Inventário mecânico com modelo leve concluiu; implementação e revisão
independente com modelo de código especializado concluídas. QA mecânica em contexto
separado verifica os arquivos preparados, em vez de confiar nas afirmações dos builders.

## Implementação e decisões de integração

- Central Administrativa > Processos: Pendências e Entregas na primeira linha;
  Solicitações, Treinamentos e Atendimentos preservados na segunda; Voltar na terceira.
  O atalho de Operações agora abre Pendências em vez de apenas contar itens.
- Serviços instanciados sob demanda, sem registrar outro Cog ou alterar o bootstrap.
  Interface e serviços revalidam guild, operador e permissão por fonte em cada ação.
- Migração 103 cria somente `pending_center_followup`, com chave por guild/fonte/item,
  versão CAS, responsável, prazo, nota e autoria. A atualização revalida que a fonte
  ainda está pendente dentro da transação e grava auditoria no mesmo commit.
- Responsável do acompanhamento é separado do responsável decisor da fonte.
  Assumir não aprova nem reivindica a candidatura/atendimento original. Atribuir a
  terceiros ou alterar prazo requer `settings.manage` e validação do novo responsável.
- Revisão de sessão recuperada ganhou adaptador por botões, motivo e confirmação,
  chamando o serviço `ShiftService.review_shift`; regras de horas continuam canônicas.
- Curso e troca abrem o ID selecionado, inclusive além dos primeiros 100 resultados.
  Não se troca uma sinalização de patrulha pela ação de alterar comandante.
- `REGISTRATION_ACCESS` e `PATROL_COMMANDER_FLAG` não possuem decisão nativa adequada
  nesta central: acompanhamento disponível, abertura desabilitada e motivo claro.
  Sessão fechada com validação pendente também não é apresentada como sessão retomável.
- Entregas diferencia prazo de retry, processamento ativo, janela expirada, esgotamento,
  supressão e estados legados conforme cada produtor. Sem teto inventado para medalhas.
  Comprovantes distinguem concessão registrada de cargo observado agora no Discord.
- Conferência REST tem timeout e resposta inconclusiva em 403/falha. Orgs COMPLETED
  espera solicitação removida; REJECTED não exige cargo. Cargo de promoção histórica
  não precisa ser o cargo atual; reação de medalha não é inferida do banco.
- Nenhuma mudança de contrato Web, reenvio, reação ou concessão de cargo por Entregas.

## Evidência e isolamento

Base Git: `7de89872cc5a73b0cf9f0b603158f9137fc19454`. A ferramenta nativa do app
não aceitou o caminho do checkout; o ensaio usou `git worktree add --detach`, sem
branch auxiliar e sem mudar a branch Desenvolvimento do usuário. Nenhum segredo,
banco real ou arquivo de ambiente foi copiado. A entrada contém 18 arquivos próprios
com hashes verificados antes/depois da cópia. O banco preparado vem da base Git com
apenas importação/registro 103, excluindo a 102 e todas as mudanças do ciclo local.

Gates já concluídos: 25 testes próprios de Pendências, 32 testes de Entregas em
revisão independente, cinco testes do adaptador de sessão e três de navegação;
Ruff nos novos módulos/testes aprovado. No corte isolado, 179 testes direcionados
passaram, incluindo bootstrap dos Cogs sem Gateway, migrações e integridade do banco.
Suíte integral em execução; registrar resultado antes de fechar este checkpoint.

Artefatos locais descartáveis, dispensáveis na outra máquina:
`%TEMP%/choque-admin-centers-validation-input-20261102-v1` e
`%TEMP%/choque-admin-centers-qa-20261102-v1`. Não usar o segundo para desenvolver.

## Próxima ação exata e pendências

1. Concluir suíte integral, distinguir falha preexistente de regressão e registrar
   os resultados. Não relaxar o fingerprint histórico do instalador Security.
2. Rever staged e incluir somente o bloco íntegro e os seis documentos de continuidade.
   Em `choque/database.py`, staged deve conter somente 103, deixando 102 no working tree.
3. Commit/push apenas `private/Desenvolvimento`; confirmar SHA remoto e main preservada.
4. Produção, migração 103 real, restart e smoke humano ainda pendentes. A publicação
   requer autorização aplicável, backup consistente, reconciliação do drift real,
   ensaio da migração e delta revisado, sem substituir todo o runtime.
5. Após eventual publicação, testar com humano: abrir ambas as centrais, buscar item,
   atribuir acompanhamento/prazo e conferir recibo. Revogação de permissão deve fechar
   acesso sensível; conferir no Discord não pode gerar mensagem ou mudar cargo.
6. Ciclo de horas local/102 continua independente e não foi transportado. Item 5,
   escala por cobertura, somente explicado. Fila Web e smoke humano histórico de Orgs
   permanecem separados; não marcá-los concluídos por estes gates.


## Autorização de publicação e gate final

O proprietário autorizou publicar os blocos concluídos e acrescentou restrição de
tickets por cargo. Plano operacional associado: TICKET_ROLE_ACCESS_EXECPLAN_20261102.md.
217 testes amplos e116 finais isolados passaram; Ruff aprovado. Suíte integral:
1.603 passed, 1 skipped e uma falha histórica do fingerprint Security em choque/bot.py.
Esse instalador e seus fingerprints não foram relaxados ou publicados neste lote.

O ensaio no provedor preserva catálogo sem93 e acrescenta somente103. Cópia interna
do banco e hashes das linhas antigas serão comparados antes de aplicar. Foram
recuperados helpers reais de tickets, evitando perder checagem REST/DENY e retry de
fechamento. Preimagens concretas estão em scripts/release_fixtures e foram conferidas
no Python3.14 remoto; build usa3.13, o formato AST3.12 difere. Não ignorar essa guarda.

Estado: novo prepare em execução, sem apply confirmado. Nenhuma produção foi alterada
ainda por este lote. Cargo sem distribuição automática; clique humano permanece
separado da validação técnica. Continuidade só no privado/Desenvolvimento.


## Ensaio remoto aprovado

RUNTIME_REHEARSAL_OK schema=103 original_rows=preserved Gateway=none.
PREPARED_OK sources14 protected235 schema_before101. Backup consistente e candidatos
preparados no stage interno. Aplicação ainda pendente neste checkpoint; seguir apply,
restart/verify e rollout de tickets. Nenhuma tabela antiga foi alterada pelo ensaio.
