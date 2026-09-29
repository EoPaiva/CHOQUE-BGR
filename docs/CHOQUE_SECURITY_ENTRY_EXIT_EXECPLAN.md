# Entrada/saída e CHOQUE Security — ExecPlan

Estado: implementação local em revisão na branch `Desenvolvimento` (base `0fd0ea2`). O proprietário autorizou publicar somente estes novos módulos, mediante validação e release isolado a partir de `main`.

## Objetivo e aceitação

O bot publica registros compactos de toda entrada/saída nos canais definidos, preserva histórico de reentrada e mantém o fluxo de cadastro existente. O CHOQUE Security detecta comportamento de alto risco por múltiplos sinais, contém a conta até revisão humana, limpa cópias recentes, registra evidências sem conteúdo bruto e oferece uma central privada com ações auditadas e persistentes após reinício. Raid Shield observa entradas coordenadas e pode ativar modo temporário; banimento é sempre manual.

## Estado e arquitetura encontrados

- Python, discord.py 2.7.1 e SQLite/aiosqlite; `choque/bot.py` registra cogs e serviços.
- `registration_gate_system.py` já envia DM de portaria no join. Essa DM pertence ao cadastro e não será removida.
- `security_system.py` só executa auditoria de permissões e backup; `SecurityService` mantém eventos de governança.
- A runtime limpa application commands da guild; a administração nova será por painel persistente, não por `/raid`.
- O bot ainda não pede a intent privilegiada `message_content`. A detecção de texto depende da habilitação também no Discord Developer Portal; sem isso, o novo módulo deve permanecer em modo seguro/observacional sem derrubar o bot.

## Riscos e limites

- Contas acima do cargo do bot ou o dono do servidor não podem ser moderados via API Discord. O incidente deve registrar falha parcial sem declarar contenção completa.
- Timeout do Discord tem duração máxima; quarentena durável exige registro local, revalidação periódica e/ou cargo de quarentena com permissões adequadas. Não afirmar proteção completa se a aplicação da restrição falhar.
- Entrada/saída e incidentes causam I/O Discord sujeito a rate limits. Nenhum I/O Discord dentro de transações SQLite; buffer em memória limitado e expiração automática.
- Evidências guardam somente metadados/assinaturas, não texto bruto nem URLs clicáveis.
- Migração local é aditiva; deploy, migrations e criação de canal no servidor real exigem autorização separada.

## Plano de implementação

1. [feito localmente] Migração aditiva 094 para visitas, incidentes, evidências, quarentenas e estado de raid; defaults de configuração.
2. [feito localmente] Eventos públicos de entrada/saída com histórico, última saída e testes.
3. [feito localmente] Motor determinístico de sinais com TTL, limites de memória, spam coordenado e testes de falsos positivos.
4. [feito localmente] Persistência e integração Discord: limpeza, timeout renovável, DM, raid, painel privado, evidências, política e ações RBAC. A Central falha fechada quando não consegue provar que todos os leitores são autorizados.
5. [em andamento em 29/09/2026] Testes focados e relacionados, lint e smoke test local passaram. A revisão independente confirmou a correção do bloqueio de contenção sem card privado. Falta validar a configuração efetiva de produção e o release isolado sobre `main`.

## Evidência local acumulada

- 71 testes focados/relacionados passaram antes da correção final; após ela, 51 testes focados/relacionados passaram, incluindo portaria, auditoria de segurança, RBAC da Central, concorrência e falhas de liberação/configuração.
- Ruff passou nos módulos novos e `git diff --check` não encontrou whitespace inválido.
- `setup_hook` iniciou 25 cogs com banco temporário em modo de verificação; nenhum login Discord nem banco de produção foi utilizado.

## Limites ainda abertos

- A captura do Portal enviada pelo proprietário mostra a intenção Message Content habilitada; ainda faltam confirmar a aplicação correta, a variável runtime e a ativação administrativa para declarar o Account Shield funcional.
- A contenção durável agora exige card privado publicado e verificado. Falha de canal/permissão impede quarentena e timeout, registra `FAILED` e auditoria. Revisão independente confirmou ausência de P0/P1 nessa correção; resta uma corrida P2 recuperável se um administrador agir antes do fim da limpeza.
- Pré-flight Git em 29/09/2026: checkout `Desenvolvimento` em `0fd0ea2` com mudanças não commitadas; `gh auth switch` para `EoPaiva` permitiu consultar o remoto e foi revertido para `MateusNotazz`. O proprietário autorizou uma branch temporária de release para publicar apenas estes módulos, sem incluir os 38 commits pendentes da `Desenvolvimento`.

- Sem Message Content privilegiado no Portal e `CHOQUE_SHIELD_MESSAGE_CONTENT=1`, a leitura comportamental das mensagens fica desativada; o monitor de entradas do Raid Shield ainda pode operar. Não habilitar no ambiente real sem pré-flight.
- Timeout exige `Moderate Members` e hierarquia adequada. Dono, administradores e cargos iguais/superiores ao bot não podem receber timeout; nesses casos o incidente registra `FAILED` e o bot tenta apagar mensagens futuras enquanto estiver online. Não afirmar quarentena total nesses casos.
- O timeout é renovado pelo job enquanto o bot está online; indisponibilidade por mais de 27 dias ultrapassa essa proteção. Bloqueio de comandos de outros bots e papel de quarentena dedicado não estão implementados.
- Ainda não há validação em guild de teste com as intents/permissões reais. Nenhum deploy, migration de produção, push ou mutação no Discord foi executado.

## Gates operacionais

- Código e testes na `Desenvolvimento`; sem push/deploy automático.
- `message_content` precisa estar habilitada no Portal antes de ativar o monitoramento de mensagens em produção.
- Conta do bot precisa de permissões para gerenciar mensagens, moderar membros, criar/gerenciar tópicos privados e ver o canal da central. O pré-flight operacional ainda precisa confirmar essas permissões na guild de teste; falta esse gate.
- Validar com guild de teste antes de promover; testar em produção somente após autorização explícita.

## Decisões

- Um único painel com views persistentes e confirmação na liberação.
- Banimento automático fora de escopo; no máximo botão manual autorizado.
- O fluxo da portaria não será alterado porque é independente dos avisos públicos.
