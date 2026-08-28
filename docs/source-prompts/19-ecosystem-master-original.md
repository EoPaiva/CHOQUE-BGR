PROMPT MASTER — EVOLUÇÃO COMPLETA DO ECOSSISTEMA CHOQUE

Quero realizar uma grande evolução no ecossistema atual da CHOQUE, envolvendo Bot Discord, site, banco de dados, Analytics, automações, sistema administrativo e novas experiências visuais 3D.

REGRA PRINCIPAL

NÃO RECRIE O PROJETO DO ZERO.

Antes de escrever código, faça uma auditoria completa do projeto atual.

Mapeie:

* Stack e versões
* Estrutura de pastas
* Bot Discord
* Site/frontend
* Backend/API
* Banco de dados
* Models/schemas
* Sistema de cadastro
* Sistema de bate-ponto
* Formulários
* Cursos
* ADVs existentes, se houver
* Tickets
* Transferências
* Patentes
* Setores
* Cargos/tags
* Apelidos
* Logs
* Permissões
* Autenticação
* Integração entre Servidor 1 e Servidor 2
* Jobs/cron/filas existentes
* WebSockets/SSE, caso existam
* Sistema de Analytics existente
* Componentes gráficos existentes
* Biblioteca 3D existente, caso haja
* Infraestrutura/deploy

Preserve dados e funcionalidades atuais.

Sempre prefira:

MAPEAR → REUTILIZAR → REFATORAR → INTEGRAR → CRIAR

e não:

APAGAR → RECRIAR

Antes da implementação, apresente um plano indicando:

1. O que já existe
2. O que será reutilizado
3. O que precisa ser corrigido
4. O que precisa ser refatorado
5. O que realmente precisa ser criado
6. Alterações no banco
7. Riscos de migração
8. Ordem recomendada de implementação

⸻

1. PRINCÍPIO DE INTERAÇÃO DO BOT

Quero reduzir ao máximo a necessidade de comandos digitados.

As funcionalidades administrativas deverão priorizar:

Botões → Select Menus → Modais → Confirmações → Automação

Não obrigue usuários a decorar comandos para operações que podem ser realizadas através de interface.

Todas as ações sensíveis devem respeitar permissões e gerar auditoria.

⸻

2. ⚠️ SISTEMA DE ADVERTÊNCIAS — ADV

Implementar ou reestruturar um sistema completo de advertências disciplinares.

Utilize como referência conceitual sistemas de ADV comuns em comunidades MTA/FiveM, mas adapte a implementação à estrutura atual da CHOQUE.

Cada ADV deverá possuir:

* ID único
* Militar
* Discord ID
* Tipo/nível
* Gravidade
* Motivo
* Evidências
* Responsável
* Data/hora
* Duração
* Data de expiração
* Status
* Histórico de alterações

Gravidade

Disponibilizar níveis configuráveis, inicialmente:

🟢 Leve
🟡 Moderada
🟠 Grave
🔴 Gravíssima

A gravidade deverá ser selecionada por menu.

Duração

A duração deverá ser configurável.

Calcular automaticamente:

Aplicação → Duração → Expiração → Tempo restante

Quando chegar ao prazo:

ATIVA → EXPIRADA

Nunca apagar o histórico.

⸻

3. 📋 PAINEL GLOBAL DE ADVs NO DISCORD

Criar um canal exclusivo mostrando todas as ADVs ativas.

Exemplo:

01. @Militar — ADV 1

Gravidade: 🟠 Grave
Motivo: Insubordinação
Aplicada: 20/08/2026
Duração: 30 dias
Restante: 24 dias

A lista deverá atualizar automaticamente quando uma ADV:

* For aplicada
* Expirar
* For cancelada
* For removida
* For alterada

Se ultrapassar os limites do Discord, implementar paginação ou múltiplas mensagens gerenciadas pelo próprio bot.

O histórico permanece armazenado mesmo depois que a ADV sai da lista ativa.

⸻

4. 🎓 SISTEMA DE CURSOS

Os cursos, canais e categorias já existem.

Não recrie tudo.

Primeiro faça um mapeamento do sistema atual:

* Categorias
* Canais
* Cursos
* Mensagens
* Cargos
* Instrutores
* Requisitos
* Permissões
* Fluxo
* Logs
* Banco de dados

Depois melhore e integre.

REGRA IMPORTANTE

NÃO colocar todos os cursos em uma única mensagem.

Cada curso deverá possuir sua própria mensagem/painel no respectivo canal.

Cada curso poderá possuir requisitos próprios:

* Patente mínima
* Cursos anteriores
* Tempo de corporação
* Horas de bate-ponto
* Setor
* Cargo
* Ausência de ADV
* Outros requisitos

O bot deverá validar automaticamente.

Caso alguém não cumpra os requisitos, informar exatamente o requisito faltante.

Quando um curso for concluído:

* Registrar no cadastro
* Registrar data
* Registrar instrutor
* Aplicar cargo correspondente, quando necessário
* Gerar histórico
* Gerar log

Tudo através de interface.

⸻

5. 🪪 SISTEMA ROBUSTO DE APELIDOS

Reestruturar o sistema de sincronização de apelidos.

Não assumir que o problema é simplesmente:

OFFLINE = NÃO ALTERA

Investigar e tratar:

* Membro offline
* Membro fora do cache
* Dados desatualizados
* Falta de permissão
* Hierarquia de cargos
* Membro não gerenciável
* Dono do servidor
* Rate limit
* Falha temporária da API
* Usuário fora do servidor
* Cadastro inconsistente
* Alterações simultâneas
* Cargo e nickname sendo alterados simultaneamente
* Nickname já correto

Utilizar o Discord ID como identificação principal.

Fila de sincronização

Mudanças como:

* Cadastro
* Promoção
* Rebaixamento
* Transferência
* Alteração de nome
* Alteração de matrícula
* Alteração de função
* Alteração de setor

devem solicitar uma sincronização.

Fluxo:

EVENTO
→ FILA
→ BUSCAR MEMBRO
→ VALIDAR
→ GERAR NICKNAME
→ COMPARAR
→ ALTERAR
→ CONFIRMAR
→ LOG

Implementar retries controlados.

Erros permanentes não podem gerar loops infinitos.

⸻

6. 🔧 PAINEL DE SINCRONIZAÇÃO

No site/painel administrativo, disponibilizar:

SINCRONIZAR APELIDOS

SINCRONIZAR CARGOS

VER PENDÊNCIAS

REENVIAR REGISTROS

Permitir:

UM MEMBRO

ou:

TODOS

Operações em massa devem utilizar filas e controle de concorrência.

⸻

7. 🔄 TRANSFERÊNCIAS

As transferências são solicitadas através de tickets.

Quando um ticket do tipo Transferência for aberto, adicionar automaticamente um painel:

[ ✅ ACEITAR ] [ ❌ NEGAR ]

Dados

Registrar:

* Solicitante
* Discord ID
* Corporação de origem
* Patente anterior
* Evidências/comprovantes
* Data
* Responsável

Aceitar

Antes da confirmação, apresentar um menu para selecionar a patente que o militar receberá na CHOQUE.

REGRA ABSOLUTA

Independentemente da patente anterior:

A MAIOR PATENTE POSSÍVEL POR TRANSFERÊNCIA É CAPITÃO.

Patentes superiores não devem sequer aparecer como opção.

A patente anterior é somente informação para análise e não garante equivalência.

Depois:

Militar: @Membro
Origem: …
Patente anterior: …
Patente concedida: …

[ CONFIRMAR ] [ VOLTAR ]

Ao confirmar:

1. Validar membro
2. Verificar duplicidade
3. Obter Discord ID
4. Criar cadastro
5. Registrar ingresso como Transferência
6. Salvar corporação anterior
7. Salvar patente anterior
8. Aplicar patente concedida
9. Aplicar cargos
10. Aplicar tags organizacionais
11. Sincronizar apelido
12. Registrar responsável
13. Criar logs
14. Atualizar ticket

Negar

Abrir modal solicitando:

* Motivo
* Observação interna opcional

Solicitar confirmação antes de concluir.

⸻

8. 🆔 RASTREAMENTO DAS TRANSFERÊNCIAS

Cada transferência deverá receber ID único.

Exemplo:

TRF-000142

O ID deverá conectar:

TICKET ↔ TRANSFERÊNCIA ↔ CADASTRO ↔ LOG ↔ SERVIDOR 2

⸻

9. 📡 REGISTRO DE TRANSFERÊNCIAS — SERVIDOR 2

Existe um segundo servidor Discord.

Criar/configurar um canal exclusivo nele para registros de transferências.

Transferência aprovada:

🟢 TRANSFERÊNCIA APROVADA

Militar
Discord ID
Corporação anterior
Patente anterior
Patente concedida
Responsável
Data
TRF-ID

Cadastro: ✅
Cargos: ✅
Apelido: ✅

Transferências negadas também devem ser registradas.

Caso o Servidor 2 esteja indisponível:

NÃO desfazer a transferência.

Marcar:

REGISTRO SERVIDOR 2: PENDENTE

Colocar em fila e permitir:

REENVIAR REGISTRO

⸻

10. 🏷️ CARGOS ORGANIZACIONAIS

Já existem cargos organizacionais como:

▬▬▬▬▬【 𝙲𝙷𝙾𝚀𝚄𝙴 】▬▬▬▬▬▬▬▬▬▬

╔══════ ᴀᴅᴠᴇʀᴛᴇɴᴄɪᴀs ══════╗

╔════ ʀᴇsᴘᴏɴsᴀʙɪʟɪᴅᴀᴅᴇs ════╗

e outros seguindo o mesmo padrão.

NÃO RECRIAR ESSES CARGOS.

Mapear os existentes e armazenar os IDs.

Classificar em:

GLOBAIS — todos os militares cadastrados recebem.

CONDICIONAIS — dependem de setor, curso, função ou responsabilidade.

⸻

11. 👥 SINCRONIZAÇÃO DOS CADASTROS EXISTENTES

Não aplicar os cargos somente aos novos membros.

Executar uma migração/sincronização sobre todos os militares já cadastrados.

Para cada membro:

1. Buscar pelo Discord ID
2. Verificar cargos necessários
3. Identificar ausentes
4. Aplicar somente ausentes
5. Preservar cargos válidos
6. Registrar falhas

Não duplicar, recriar ou reorganizar cargos.

⸻

12. 🆕 NOVOS CADASTROS

Todo novo cadastro deverá executar o pipeline:

CADASTRO
↓
VALIDAÇÃO
↓
DISCORD ID
↓
PATENTE
↓
CARGOS
↓
TAGS ORGANIZACIONAIS
↓
APELIDO
↓
LOG
↓
CONCLUÍDO

Transferências deverão reutilizar esse pipeline sempre que possível.

Evitar lógica duplicada.

⸻

13. 📊 ANALYTICS GLOBAL NO SITE

Criar uma nova área de Analytics Global, sem simplesmente duplicar dashboards já existentes.

Ela deverá transformar dados históricos da corporação em visualizações interativas.

Filtros:

24H 7D 30D 3M 6M 1A TUDO PERSONALIZADO

Granularidade:

HORA DIA SEMANA MÊS

Comparação:

PERÍODO ATUAL × PERÍODO ANTERIOR

⸻

14. 📈 HORAS GLOBAIS DE BATE-PONTO

Esse deverá ser um dos principais gráficos.

Mostrar a evolução das horas totais da corporação.

Permitir alternar entre:

* Horas globais
* Militares ativos
* Efetivo simultâneo
* Sessões
* Média de horas
* Novos membros ativos

Tooltip:

Data/hora
Horas
Militares ativos
Média
Pico simultâneo
Variação

⸻

15. 🔥 HEATMAP DE ATIVIDADE

Criar:

DIA DA SEMANA × HORÁRIO

Mostrar visualmente:

* Horários mais ativos
* Horários menos ativos
* Dias mais ativos
* Picos
* Quedas

Clicar em uma célula abre os detalhes.

⸻

16. 👥 EFETIVO SIMULTÂNEO

Mostrar evolução da quantidade de militares simultaneamente em serviço.

Registrar recordes:

Maior efetivo simultâneo
Data
Horário

⸻

17. 📅 CALENDÁRIO DE ATIVIDADE

Criar um calendário semelhante a contribution graphs.

A intensidade representa a atividade global daquele dia.

Ao selecionar:

Horas
Militares
Sessões
Pico simultâneo
Média

⸻

18. 🎖️ ATIVIDADE POR PATENTE E SETOR

Permitir analisar:

* Horas
* Efetivo
* Média
* Participação no total

por:

PATENTE

e:

SETOR

Clicar em um grupo deve permitir utilizá-lo como filtro global.

⸻

19. ⏱️ ANALYTICS DE SESSÕES

Mostrar:

* Quantidade
* Média
* Mediana
* Maior sessão
* Distribuição

Faixas:

<1h

1–2h

2–4h

4–6h

6–8h

8h+

⸻

20. 🆕 NOVOS MEMBROS × ATIVIDADE

Não mostrar apenas novos cadastros.

Mostrar conversão em atividade.

Exemplo:

126 cadastrados

103 bateram ponto
81 atingiram 5h
54 atingiram 10h
37 continuaram ativos após 30 dias

⸻

21. 🔄 RETENÇÃO

Medir quantos militares ativos continuam ativos nos períodos seguintes.

Exemplo:

JAN 91% → FEV 88% → MAR 86% → ABR 89%

Os critérios de “ativo” deverão ser configuráveis.

⸻

22. 🏆 RECORDES GLOBAIS

Calcular automaticamente:

* Maior quantidade de horas/dia
* Maior efetivo simultâneo
* Maior atividade semanal
* Maior quantidade de militares ativos/dia
* Maior quantidade de sessões
* Sequências relevantes

⸻

23. 🚨 ANOMALIAS

Criar detecção estatística de comportamentos fora do padrão.

Exemplos:

Atividade 34% abaixo do esperado.

Sessões acima de 8h aumentaram significativamente.

Atividade 03h–06h caiu nas últimas semanas.

Novo recorde de atividade nos últimos 90 dias.

Esses indicadores são informativos.

Não utilizar automaticamente para punir, promover ou classificar pessoas.

⸻

24. 🛡️ ANALYTICS ADMINISTRATIVO

Registrar ações administrativas realizadas pelo sistema.

Estrutura mínima de evento:

* action_type
* executor_id
* target_id
* timestamp
* source
* result
* metadata

⸻

25. 🏷️ QUEM MAIS APLICA TAGS

Criar Analytics mostrando os responsáveis que mais aplicam tags/cargos.

Permitir filtros por período e, quando possível, categoria.

Mostrar:

* Total
* Evolução
* Participação no total
* Histórico

⸻

26. 📋 QUEM MAIS PROCESSA FORMULÁRIOS

Mapear:

* Formulários processados
* Aceitos
* Negados
* Taxa de aprovação
* Tempo médio
* Mediana

Criar rankings:

MAIS PROCESSADOS

MAIS ACEITOS

MAIS NEGADOS

Evitar rankings percentuais enganosos com amostras muito pequenas.

⸻

27. ⏱️ TEMPO DE ANÁLISE

Quando existirem timestamps suficientes:

* Tempo médio
* Mediana
* Mais rápido
* Mais antigo pendente
* Acima do prazo

Permitir detalhamento por responsável.

⸻

28. 🧭 DISTRIBUIÇÃO DO TRABALHO

Identificar concentração administrativa.

Exemplo:

Os 3 responsáveis mais ativos processaram 68% das solicitações deste mês.

Não transformar isso automaticamente em avaliação de qualidade.

⸻

29. 👤 PERFIL ANALÍTICO ADMINISTRATIVO

Ao selecionar um responsável:

* Formulários
* Aceitos
* Negados
* Tags
* Transferências
* Cadastros
* Cursos
* ADVs
* Promoções

Mostrar evolução histórica.

⸻

30. 🧠 PULSO DA CHOQUE

Criar uma visualização global resumindo o estado operacional atual.

Exemplos:

47 em serviço

+18% atividade versus padrão

Pico esperado próximo das 21h

486h acumuladas hoje

Utilizar somente dados objetivos.

⸻

31. 🔮 PREVISÃO DE EFETIVO

Utilizando histórico de bate-ponto, criar uma estimativa de efetivo para próximas horas.

Considerar:

* Dia da semana
* Horário
* Histórico
* Tendência recente

Exemplo:

18h — ~42

20h — ~67

22h — ~51

Sempre deixar claro:

ESTIMATIVA / PREVISÃO

Nunca apresentar como certeza.

⸻

32. 🌊 REPLAY DA CORPORAÇÃO

Permitir selecionar uma data e reproduzir a atividade daquele período.

Timeline:

00:00 ━━━━━━━━━━━━━ 23:59

Durante o replay, mostrar:

* Entradas em bate-ponto
* Saídas
* Efetivo simultâneo
* Eventos administrativos relevantes
* Cursos
* Promoções
* Transferências

Permitir:

PAUSAR

AVANÇAR

VELOCIDADE

⸻

33. 🕰️ MÁQUINA DO TEMPO

Quando os dados históricos permitirem, adicionar:

VER SISTEMA NESTA DATA

Reconstruir:

* Efetivo
* Patentes
* Setores
* ADVs ativas
* Estrutura
* Atividade

em uma data histórica.

Não falsificar estados que não possam ser reconstruídos pelos dados disponíveis.

⸻

34. 🧬 DNA DA CORPORAÇÃO

Criar uma visualização comparativa entre períodos mostrando características globais.

Exemplo:

AGOSTO × JULHO

Dimensões podem incluir:

* Atividade
* Retenção
* Formação
* Renovação do efetivo
* Distribuição hierárquica
* Disciplina

Não transformar isso em uma nota absoluta de “qualidade”.

⸻

35. 🌡️ CAPACIDADE OPERACIONAL

Criar indicador baseado em critérios objetivos configuráveis.

Exemplo:

BAIXA

NORMAL

ALTA

Pode considerar:

* Efetivo atual
* Patentes necessárias
* Setores
* Cobertura

Sempre permitir visualizar por que o indicador recebeu aquele estado.

⸻

36. 🎬 RETROSPECTIVA — CHOQUE WRAPPED

Gerar retrospectivas automáticas mensais/anuais.

Exemplo:

AGOSTO 2026

12.482 horas

312 novos membros

Pico: 84 simultâneos

1.284 cursos concluídos

Dia mais ativo

Horário de pico

Recordes quebrados

Evolução versus julho

Criar uma apresentação visual de alta qualidade.

⸻

37. 🏅 CONQUISTAS INSTITUCIONAIS

Criar marcos da corporação, não necessariamente individuais.

Exemplos:

100.000 HORAS

1.000 CURSOS

100 SIMULTÂNEOS

30 DIAS ACIMA DA META

Gamificar conquistas coletivas, evitando incentivar manipulação de métricas individuais.

⸻

38. 🖥️ QG 3D / COMMAND CENTER

Criar uma área especial no site:

/command-center

ou equivalente.

Não substituir o painel administrativo tradicional.

O QG 3D deverá ser uma experiência visual premium.

Direção artística:

MILITAR CONTEMPORÂNEO + CENTRO DE OPERAÇÕES + REALISMO

Evitar aparência genérica de:

CYBERPUNK / TEMPLATE FUTURISTA

Utilizar:

* Materiais PBR
* Metal
* Concreto
* Iluminação realista
* Monitores
* Elementos táticos
* Identidade CHOQUE
* Animações discretas
* Câmera cinematográfica

⸻

39. 🏢 DIGITAL TWIN DA CHOQUE

O ambiente 3D poderá representar a estrutura real.

Exemplos de áreas:

COMANDO

OPERACIONAL

DISCIPLINAR

FORMAÇÃO

ADMINISTRATIVO

CURSOS

Cada área deverá consumir dados reais.

Exemplo:

OPERACIONAL

38 em serviço

Clicar deve abrir detalhes.

O 3D deve ser funcional, não apenas decorativo.

⸻

40. 📱 PERFORMANCE DO 3D

Implementar níveis de qualidade.

Exemplo:

ULTRA

ALTO

MÉDIO

BAIXO

AUTOMÁTICO

Adaptar:

* Resolução
* Sombras
* Pós-processamento
* Partículas
* Reflexos
* Qualidade dos modelos

Em celulares ou hardware fraco, reduzir automaticamente.

Manter interface 2D tradicional disponível.

⸻

41. 🧠 NEURAL CORE — CÉREBRO VIVO DO SISTEMA

Criar uma seção visual chamada, por exemplo:

NEURAL CORE

SYSTEM BRAIN

NÚCLEO

ou outro nome coerente com a identidade visual.

Ela poderá possuir aparência inspirada em uma Deep Neural Network, mas:

NÃO fingir que existe uma rede neural real se ela não existir.

Cada nó deve representar componentes reais do sistema.

⸻

42. 🌐 ARQUITETURA VISUAL DO CÉREBRO

Nós principais:

DISCORD

BOT CORE

EVENT BUS

QUEUE

DATABASE

CACHE

API

WEB

Ramificações:

CADASTRO

BATE-PONTO

CURSOS

ADV

TRANSFERÊNCIAS

CARGOS

APELIDOS

FORMULÁRIOS

ANALYTICS

As conexões representam fluxos reais.

⸻

43. ⚡ EVENTOS VIVOS NO NEURAL CORE

Quando eventos reais acontecerem, representar visualmente o caminho.

Exemplo:

DISCORD
→ BOT CORE
→ BATE-POINT
→ DATABASE
→ ANALYTICS

Um pulso/partícula percorre essa conexão.

Transferência:

DISCORD
→ TRANSFER
→ REGISTRATION
→ ROLES
→ NICKNAME
→ DATABASE
→ SERVER 2

Os pulsos devem corresponder a telemetria/eventos reais, e não simplesmente animações aleatórias fingindo atividade.

⸻

44. 🔬 DRILL-DOWN DO NEURAL CORE

Permitir clicar nos nós.

Exemplo:

BATE-POINT CORE

Status: ONLINE

Eventos/min: 31

Sessões: 47

Processados hoje: 1.842

Latência: 38ms

Falhas 24h: 2

Último evento: 0.8s

DATABASE

Status

Conexões

Queries/min

Latência

Erros

DISCORD

Bot

Servidor 1

Servidor 2

Gateway

Latência

⸻

45. 🧠 ESTADO VISUAL DO CÉREBRO

O Neural Core deverá reagir ao estado real.

Exemplo conceitual:

NORMAL → fluxo estável

ATENÇÃO → nó/conexão destacada

ERRO → indicação visual clara

OFFLINE → conexão interrompida

ALTA CARGA → maior intensidade do fluxo

Não depender exclusivamente de cor. Utilizar também ícones, padrões, texto ou animações para acessibilidade.

⸻

46. 🔬 MODO MICROSCÓPIO

Permitir navegar pela arquitetura:

CHOQUE SYSTEM

↓ zoom

BOT CORE

↓ zoom

EVENT PROCESSOR

↓ zoom

TRANSFER SERVICE

↓ detalhes

Mostrar métricas e dependências daquele serviço.

O usuário deverá sentir que está entrando dentro da arquitetura do sistema.

⸻

47. ⚡ LIVE EVENT STREAM

Criar um stream técnico opcional:

02:31:42 BATE_POINT_STARTED

02:31:43 MEMBER_ROLE_SYNCED

02:31:44 FORM_ACCEPTED

02:31:45 NICKNAME_UPDATED

02:31:48 COURSE_COMPLETED

02:31:51 TRANSFER_APPROVED

Ao clicar em um evento, destacar no Neural Core o caminho percorrido por ele.

Aplicar permissões para não expor dados administrativos sensíveis a usuários não autorizados.

⸻

48. ⏪ REPLAY DO SISTEMA

Quando a infraestrutura de eventos permitir:

REPLAY — DATA/HORÁRIO

Reproduzir visualmente os eventos históricos passando pelo Neural Core.

Isso poderá auxiliar:

* Auditoria
* Debug
* Investigação de falhas
* Demonstração visual

⸻

49. 🤖 AI CORE — SOMENTE SE EXISTIR IA REAL

Caso futuramente o sistema utilize modelos de IA reais, adicionar um nó:

AI CORE

Mostrar somente telemetria legítima:

* Modelo/serviço
* Requisições
* Inferências
* Latência
* Fila
* Erros
* Uso por módulo

NÃO representar:

* “Pensamentos”
* Chain-of-thought
* Neurônios reais
* Pesos internos

como se estivessem sendo observados quando não estão.

A visualização neural representa arquitetura e telemetria, não pensamentos internos de um modelo.

⸻

50. 📡 OBSERVABILIDADE

Para tornar o Neural Core realmente vivo, avaliar a criação de uma camada central de telemetria.

Cada serviço/módulo poderá emitir:

* Evento
* Timestamp
* Origem
* Destino
* Duração
* Status
* Correlação
* Erro
* Metadata segura

Utilizar IDs de correlação para acompanhar uma ação completa entre diferentes módulos.

Exemplo:

correlation_id = TRF-000142

Assim uma transferência pode ser acompanhada:

Ticket → aprovação → cadastro → cargo → nickname → banco → Servidor 2

⸻

51. 🩺 SYSTEM HEALTH

Criar uma área de saúde técnica integrada ao Neural Core.

Mostrar:

* Bot
* Backend
* Frontend
* Database
* Cache
* Queue
* Discord Gateway
* Servidor 1
* Servidor 2
* Jobs
* Sincronizações
* Erros recentes
* Pendências

Não expor secrets, tokens, credenciais ou informações internas perigosas.

⸻

52. ⚙️ EVENT-DRIVEN ARCHITECTURE

Avaliar se a arquitetura atual comporta um modelo orientado a eventos.

Exemplo:

TRANSFER_APPROVED

pode acionar:

CREATE_REGISTRATION

ASSIGN_RANK

SYNC_ROLES

SYNC_NICKNAME

CREATE_AUDIT_LOG

SEND_SERVER_2_RECORD

Sem criar acoplamento desnecessário entre módulos.

Não migrar toda a arquitetura para eventos apenas por estética.

Faça isso somente se trouxer benefício técnico real.

⸻

53. 🗃️ DADOS PARA ANALYTICS E REPLAY

Evitar armazenar apenas estados atuais quando histórico for necessário.

Preservar eventos/snapshots suficientes para reconstruir métricas.

Avaliar:

* Event log
* Audit log
* Snapshots
* Agregações
* Retenção
* Particionamento
* Índices

Não guardar dados desnecessários indefinidamente.

⸻

54. ⚡ PERFORMANCE

O sistema deverá continuar performático com crescimento histórico.

Avaliar:

* Índices
* Cache
* Redis, se já utilizado ou justificável
* Filas
* Jobs
* Agregações
* Materialized views, se aplicável
* WebSocket/SSE
* Lazy loading
* Paginação
* Level of Detail no 3D
* Instancing
* Frustum culling
* Compressão de modelos
* Code splitting

Não calcular milhões de eventos diretamente no navegador.

⸻

55. 🔐 SEGURANÇA

Garantir:

* Autorização server-side
* Validação de permissões
* Sanitização
* Rate limiting
* Auditoria
* Proteção contra ações duplicadas
* Idempotência
* Controle de concorrência
* Proteção contra CSRF quando aplicável
* Validação de inputs
* Proteção de APIs
* Secrets somente no backend
* Nenhum token Discord exposto no frontend

Botões escondidos no frontend não são segurança.

Toda ação sensível deverá ser validada novamente no backend.

⸻

56. 🧾 AUDITORIA

Ações críticas devem armazenar:

* Quem executou
* Quem foi afetado
* O que aconteceu
* Valor anterior
* Valor novo
* Data
* Origem
* Resultado
* Correlation ID quando aplicável

O histórico não deverá ser silenciosamente alterável.

⸻

57. 🔄 IDEMPOTÊNCIA E RECUPERAÇÃO

Operações complexas como transferências devem ser resistentes a clique duplo, timeout e retry.

Exemplo:

Se:

CADASTRO = OK

CARGO = OK

NICKNAME = FALHOU

um retry não deverá criar outro cadastro.

Deverá continuar a partir da etapa pendente.

⸻

58. 🎨 DESIGN SYSTEM

Todas as novas áreas deverão seguir uma identidade visual consistente.

Direção:

CHOQUE / MILITAR / TECNOLOGIA / PRECISÃO

Evitar excesso de neon e aparência genérica de template sci-fi.

Priorizar:

* Preto
* Grafite
* Metal
* Branco
* Tons institucionais
* Verde somente quando fizer sentido operacional
* Tipografia forte
* Microinterações
* Animações discretas
* Hierarquia visual clara

O objetivo é parecer:

SOFTWARE MILITAR PREMIUM

e não:

DASHBOARD GAMER GENÉRICO

⸻

59. ♿ ACESSIBILIDADE

Mesmo com visual avançado:

* Contraste adequado
* Navegação por teclado
* Estados não dependentes apenas de cor
* prefers-reduced-motion
* Interface 2D equivalente
* Responsividade
* Touch
* Textos legíveis
* Tooltips acessíveis

⸻

60. 📱 MOBILE

No celular, não tentar simplesmente reduzir o QG desktop inteiro.

Criar experiência adaptada.

O sistema administrativo deve continuar totalmente funcional sem 3D.

O 3D poderá utilizar uma versão simplificada.

⸻

61. 🧪 TESTES

Adicionar testes para fluxos críticos.

Principalmente:

* Cadastro
* Transferência
* Limite Capitão
* Cargos
* Nickname
* ADV
* Cursos
* Permissões
* Expiração
* Filas
* Retry
* Idempotência
* Servidor 2
* Analytics
* Eventos

Criar testes para falhas parciais.

⸻

62. 📊 MONITORAMENTO DE QUALIDADE

Depois da implementação, acompanhar:

* Erros
* Latência
* Jobs falhando
* Eventos perdidos
* Filas acumuladas
* WebSocket desconectando
* Falhas de sincronização
* Queries lentas
* FPS do QG/Neural Core
* Tempo de carregamento

⸻

63. 🚀 ESTRATÉGIA DE IMPLEMENTAÇÃO

NÃO implementar tudo simultaneamente.

Depois de analisar o projeto, proponha fases.

Sugestão inicial:

FASE 1 — FUNDAÇÃO

* Auditoria
* Models
* Eventos
* Logs
* Permissões
* Serviços compartilhados
* Idempotência

FASE 2 — SISTEMAS DO BOT

* ADV
* Cursos
* Nickname
* Transferências
* Cargos organizacionais

FASE 3 — SINCRONIZAÇÃO

* Base existente
* Filas
* Pendências
* Servidor 2

FASE 4 — ANALYTICS

* Telemetria
* Bate-ponto global
* Administrativo
* Heatmap
* Retenção
* Recordes
* Anomalias

FASE 5 — EXPERIÊNCIAS AVANÇADAS

* Pulso
* Previsões
* Replay
* Máquina do tempo
* Wrapped

FASE 6 — QG 3D

* Protótipo
* Digital Twin
* Dados reais
* Performance
* Mobile

FASE 7 — NEURAL CORE

* Telemetria
* Grafo
* Eventos live
* Drill-down
* Microscope
* Replay

Não siga essas fases cegamente.

Depois de analisar o código existente, ajuste a ordem conforme dependências reais.

⸻

64. ⚠️ QUALIDADE MÁXIMA

Não quero implementações “fake” apenas para parecer que determinada funcionalidade existe.

Exemplos do que NÃO fazer:

Não criar partículas aleatórias e chamar de eventos reais.

Não gerar dados fictícios no Analytics em produção.

Não criar uma “Deep Neural Network” falsa.

Não mostrar previsão como fato.

Não marcar serviço como saudável sem health check real.

Não mostrar métricas inventadas.

Não fingir que o sistema consegue reconstruir histórico que nunca foi armazenado.

Não recriar cursos que já existem.

Não recriar cargos que já existem.

Não duplicar serviços que já existem.

⸻

65. OBJETIVO FINAL

Quero transformar o ecossistema atual em uma plataforma integrada:

DISCORD
↕
BOT
↕
EVENTOS
↕
SERVIÇOS
↕
BANCO
↕
API
↕
SITE
↕
ANALYTICS
↕
QG 3D
↕
NEURAL CORE

A experiência deverá possuir três grandes perspectivas:

🏢 QG 3D

O que está acontecendo na corporação?

📊 ANALYTICS

O que os dados dizem sobre a corporação?

🧠 NEURAL CORE

O que está acontecendo dentro do próprio sistema?

Tudo deverá utilizar dados reais, compartilhar a mesma infraestrutura e respeitar permissões.

O resultado final deve transmitir a sensação de um sistema operacional administrativo da CHOQUE, e não apenas um bot Discord acompanhado de um site.

⸻

ENTREGA ESPERADA ANTES DE CODIFICAR

Primeiro entregue um relatório técnico contendo:

1. Arquitetura atual encontrada
2. Tecnologias e versões
3. Sistemas existentes
4. Banco e schemas relevantes
5. Fluxos atuais
6. Problemas encontrados
7. Código que pode ser reutilizado
8. Código que precisa ser refatorado
9. Novos componentes necessários
10. Migrações necessárias
11. Estratégia de telemetria
12. Estratégia de Analytics
13. Estratégia do QG 3D
14. Estratégia do Neural Core
15. Estratégia de performance
16. Estratégia mobile
17. Estratégia de segurança
18. Estratégia de testes
19. Plano de implementação por fases
20. Riscos e dependências

Somente depois desse diagnóstico, iniciar a implementação de forma incremental, testável e sem quebrar o sistema atual.
