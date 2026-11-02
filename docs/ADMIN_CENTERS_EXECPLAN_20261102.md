# Centrais de Pendências e Entregas — ExecPlan concluído tecnicamente

## Estado e escopo

Publicado em 02/11/2026 com autorização do proprietário. Itens 1 e 3 da resposta final
do estudo: Pendências e Comprovantes/saúde das filas. Item 5 escala por cobertura
apenas explicado. Interface Discord; Web, ciclo de horas local e backlog separados.
Clique humano e escolha de quem receberá o cargo de tickets permanecem pendentes.

## Contrato entregue

- Entrada em Central Administrativa > Processos, com Pendências/Entregas na primeira
  linha, Solicitações/Treinamentos/Atendimentos na segunda e Voltar na terceira.
  Atalho Pendências de Operações também abre a central.
- Pendências de 13 fontes com filtro por fonte, atraso e responsável, busca por
  nomes/estado, prioridade por antiguidade, paginação e cartão de contexto.
- Acompanhamento separado do decisor: assumir, atribuir responsável elegível e
  definir/remover prazo, com confirmação, CAS e auditoria na mesma transação.
  Verifica fonte ainda pendente, guild e permissões atuais em cada interação.
- Atribuição a terceiros e prazo requerem settings.manage; assumir acompanhamento
  próprio não assume/aprova/rejeita o processo original.
- Abertura do fluxo nativo de cadastro, REC, solicitação/ausência, atendimento,
  curso/troca e revisão de sessão. Curso/troca além dos 100 primeiros funcionam.
  Revisão recuperada chama ShiftService.review_shift e preserva regras de horas.
- REGISTRATION_ACCESS e PATROL_COMMANDER_FLAG não têm decisão nativa adequada:
  acompanhamento disponível, abertura desabilitada com motivo. Sessão encerrada
  sinalizada não é falsamente apresentada como retomável.
- Entregas: saúde de oito fluxos por guild; pendência, cooldown, processamento,
  esgotamento, janela expirada, supressão e legado conforme cada produtor.
  Sem teto fictício de tentativas para medalhas. Auditoria pendente não é falha de mensagem.
- Comprovantes por membro distinguem concessão registrada de cargo atual no Discord.
  Datas/identidade estáveis; revalidação de permissão, seleção, fonte e guild.
  Conferência REST somente leitura, timeout e resultado inconclusivo para 403/falha.
  Orgs COMPLETED espera pedido removido; REJECTED não exige cargo. Promoção histórica
  não exige cargo antigo atual; reação de medalha não é inferida do banco.

## Banco e fronteiras

Migração 103 cria somente pending_center_followup e índice próprios, sem depender 102.
Chave por guild/fonte/item; responsável, prazo, nota, versão e autoria. Catálogo real
omite 93 por histórico anterior: instalador preserva essa omissão e acrescenta 103,
sem executar 93/102. Nenhum dado antigo foi alterado no ensaio. Não restaurar banco vivo.

Serviços instanciados sob demanda; sem novo Cog/Gateway ou mudança no bootstrap.
Entregas não concede cargo, envia/reenvia mensagem, reage, faz replay ou corrige filas.
Permissões de cada fonte continuam obrigatórias; erros/payloads brutos não são expostos.

## Ledger e evidência

- [x] Exploração/instruções, requisitos e explicação do item 5.
- [x] Implementação independente de Pendências e Entregas, integrações e testes.
- [x] Revisões focais de função, segurança e regressão; achados resolvidos.
- [x] Corte isolado de 7de8987 sem trabalho local do ciclo/102.
- [x] 217 testes amplos e 116 finais isolados aprovados, além de gates focais.
- [x] Ruff/diff/varredura de segredos do staged aprovados.
- [x] Ensaio remoto no SDK/banco consistentes: schema 103, linhas antigas iguais,
  bootstrap sem Gateway. Guards por preimagem preservam drift não relacionado.
- [x] Delta 14 fontes aplicado; 235 arquivos protegidos iguais.
- [x] Restart 02/11/2026 15:06:25 BRT, bot Online/API200/schema 103/integrity/FK e
  dois heartbeats novos conferidos. Verificação técnica repetida após ativar o cargo.
- [x] Smoke técnico real por conexão query_only nas 13 fontes e oito fluxos, sem
  exportar nomes, respostas, payloads ou conteúdo privado.
- [x] Código e handoffs no privado/Desenvolvimento, com main/público preservados.
- [ ] Clique humano nas centrais, busca e acompanhamento, sem confundir com os gates técnicos.

Suíte integral: 1.603 passed, 1 skipped e uma falha histórica de fingerprint do
instalador Security em choque/bot.py. Não foi relaxada nem incluída neste release.
Último gate de operação: 12 testes de rollout e revisão focal aprovados. O teste
humano não foi simulado nem realizado por mutações fictícias de dados reais.

## Publicação e recuperação

Código ec7f44da309d796f36665f745eee2dcd7979d77d, privado/Desenvolvimento.
Main 262d4bc não promovida. Stage interno:
/home/user_discloud/_admin_centers_release_20261102_v1.
Backup consistente interno: data/security_backups/choque_bgr-20261102T180425Z.db.
Manifesto de fontes instaladas SHA256:
913fb7c465dad08f9fb0c93b0974b4de52fff3140b12454daaecc952036b0cd6.

State.json interno contém preimagens, candidatos, ZIP anterior e 235 hashes protegidos.
Reversão de código preserva a tabela aditiva/histórico; não restaurar banco vivo.
Nunca enviar bancos/backups/ZIPs reais ao Git. Não publicar o checkout inteiro.
Fingerprints AST foram conferidos no Python 3.14 remoto; build 3.13; 3.12 produz outro
dump e deve falhar fechado, sem contornar guardas. Fonte e teste do instalador estão
versionados; arquivos temporários de QA são dispensáveis para continuar em outro PC.

## Próxima ação exata

Proprietário atribui cargo de tickets a atendentes escolhidos; humano abre as centrais,
busca item, testa confirmação/cancelamento do acompanhamento e conferência de entrega.
Registro antigo de painel ausente não exige recriação. Não repetir deploy/restart/apply.
Plano de acesso real: TICKET_ROLE_ACCESS_EXECPLAN_20261102.md. Ciclo de horas e fila
Web continuam separados, conforme SESSION_HANDOFF. Não implementar o item 5 por engano.
