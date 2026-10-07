# Invasões: agendamento e participação rápidos

## Objetivo e limites

Substituir o fluxo principal de candidatura/setagem/aprovação pelo agendamento com inscrições abertas e pela participação com alocação automática. O responsável escolhe favela, dia e horário em um formulário; o membro clica em Participar. Manter as funções avançadas e a compatibilidade com mensagens antigas, mas fora do caminho principal.

Sem migração, dependência, alteração de canais/permissões ou acesso ao banco de produção. Desenvolvimento é o destino deste corte; publicação em produção requer autorização própria.

## Implementação

- [x] Domínio (`choque/invasion_operations.py`): agendamento atômico, entrada idempotente, capacidade e identidade canônica, sem inventar aprovação humana.
- [x] Interface (`cogs/invasion_commands.py`, `cogs/invasion_ui.py`): formulário único, painéis enxutos, funções avançadas separadas.
- [x] Publicação (`cogs/invasion_publication.py`): cartão persistente Participar no canal de membros; escala e fotos automáticas no canal de posições existente.
- [x] Evidências: concorrência/rollback/capacidade, permissões atuais, serialização SDK, persistência e publicação sem duplicação.
- [x] Revisão independente, validação focada e handoff com estado real de Git/produção.

## Critérios observáveis

Agendar cria uma operação aberta, com as equipes existentes, e dispara as publicações de fotos/posições. Participar confirma e aloca em uma vaga titular disponível, mostrando equipe/frequência e link das posições, sem setagem/aprovação manual. Clique repetido não duplica a vaga; operação encerrada, cadastro inativo, recusa explícita e lotação não são contornados. Não há identificação privada nos cartões públicos. Falhas de transporte preservam o cadastro e são recuperadas pelo reconciliador existente.

## Início e funções avançadas

Operações criadas por Agendar recebem o evento auditado `INVASION_QUICK_SCHEDULED` no mesmo commit de criação/abertura. Iniciar fecha inscrições e inicia atomicamente: exige pelo menos um participante e todas as identidades/inscrições válidas. Não exige lotação completa, líderes, reservas, veículos, presença ou checklists técnicos; não marca essas conferências como realizadas. Justificativa não libera identidade inválida. Operações legadas sem esse evento preservam os controles anteriores. Fechar/reabrir mantém a escala e utiliza CAS; estados ativos/terminais não reabrem.

Preferências, resultados, configuração de fotos/equipes, ajustes da escala, aprovação/recusa legadas e controles de líderes continuam disponíveis em Mais opções/Outras ações. Painéis antigos continuam registrados, com autorização atualizada em cada ação. O painel administrativo permanece no canal privado existente; participação e posições/fotos usam seus canais distintos. Destino das posições no servidor CHOQUE: `1557086496157077617`.

## Evidências e limites

155 testes relacionados distintos passaram em rodadas focadas: 83 de domínio/runtime/compatibilidade, 61 de interface/publicação/transporte e 11 da interface rápida. O teste inicialmente falho de agendamento comparava segundos de uma fixture com entrada de precisão de minutos; foi corrigido e o formulário real do SDK foi novamente exercitado, incluindo `_refresh`, serialização, criação aberta, fotos e cartão Participar. Ruff e diff-check passaram; revisão independente final PASS.

SQLite e imagens sintéticos; transporte HTTP interceptado após serialização do SDK `discord.py 2.7.1`, sem conexão Gateway ou Discord de produção. O formulário usa `discord.ui.Label` com Select/TextInput suportados no SDK instalado. Não foram lidos bancos/logs/segredos reais nem alteradas ACLs, migrações, dependências ou canais. Este corte ainda não foi implantado em produção.

## Recuperação

Mudanças aditivas sobre o esquema atual. Fluxos legados permanecem acessíveis em Mais opções e seus botões persistentes continuam registrados. Sem reset/clean/force ou alteração do artefato antigo `scripts/full_release.py`.
