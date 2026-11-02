# Central de Invasões

Configuração → Painéis → Invasões publica a administração no canal escolhido. O painel e confirmações
de setagem são persistentes; telas privadas podem ser reabertas. Toda ação busca o membro atual no
Discord, respeita DENY e revalida a identidade canônica. Líder atua somente no próprio esquadrão.

## Fluxo

1. Criar operação: template, nome, data local e prazo explícito opcional de setagem.
2. Abrir candidatura; o membro declara sua setagem na organização.
3. Não setado cria pendência única e avisa os dois cargos autorizados, deduplicando destinatários.
   Regularização humana libera a candidatura. Não altera os cargos de tag funcional BGR.
4. Aprovar/recusar e alocar titular, líder, vice, segundo vice, reserva ou veículo.
5. Check-in entre 30 e 10 minutos antes; ausências e reservas ficam disponíveis para substituição.
   Promoção/sucessão é humana, atômica, com motivo e histórico.
6. Confirmar checklist VISUAL, BRIEFING e REVIEW. Mudança da escala invalida confirmações antigas.
   Iniciar com pendências exige Alto Comando e justificativa auditada.
7. Operação ativa aceita mídias HTTPS, kills com evidência e ocorrências. Validação humana não pode
   ser feita pelo próprio autor. Encerramento grava snapshot imutável e relatório.

Os menus usam nomes: escolha a favela, operação, esquadrão, candidato e função nas listas.
Não digite IDs, códigos, versões, JSON ou linhas CSV. A paginação mantém listas grandes
acessíveis. Versões e controles contra alterações simultâneas são internos.
Funções: titular, reserva, líder, vice, segundo vice, piloto/atiradores do helicóptero e
motorista/passagem dianteira/traseiros do blindado. A mudança exige confirmação humana.

## Templates / fotos

- Jacaré: P1 10/60; P2 10/61; Parkour 6/62; Tronco 15/63; 2 reservas por esquadrão.
- CDD: P1 10/60; P2 12/61; P3 14/62; Coringas **50/63**, confirmado pelo proprietário em
  01/10/2026; 2 reservas por esquadrão. Configurações administrativas já existentes prevalecem.
- Templates / fotos cria/edita capacidades, frequências e reservas com versão. Operações antigas
  preservam snapshots; não ganham novos valores retroativamente.
- No canal administrativo, o responsável menciona o bot, anexa uma foto real de até
  10 MB PNG/JPEG/WEBP e escreve `foto Jacaré` (ou o nome de outra favela).
  O comando técnico antigo é reconhecido apenas por compatibilidade, sem ser exigido no menu.
- As 21 fotos originais estão em `assets/invasions` (CDD7/Jacaré14), com catálogo por nomes.
  Escolha a foto de referência no menu. Áreas marcadas não são vagas individuais: não há pins
  de jogadores inventados. Tronco alto/médio/túnel/piscina/baixo continuam partes do Tronco.
  O visual usa referências da equipe autorizada e lista sua escala separadamente.
- Sem fotos/posições aprovadas há visual textual local, nunca mapa inventado. Storage e cache:
  `data/invasions`, fora do Git; metadados removidos e limite de pixels na importação.
- Prazo ambíguo de meia-noite continua explícito no formulário, sem suposição de data.
- Mídia neste corte é vínculo HTTPS persistido, não download automático de arquivos de terceiros.

## Recuperação / publicação

### Canais separados (preparado em Desenvolvimento, não aplicado em produção)

`scripts/provision_invasion_channels.py` prepara uma categoria própria na fonte Small Caps
do projeto: Administração Invasões, Participar Invasões, Chat Invasões, Briefing Invasões,
Mídias Invasões e Registros Invasões. Administração/registros ficam restritos; participação
não permite postar, chat/mídias permitem as ações de membros aprovados. DENY explícito e
combinado de cargos/pessoa é verificado, além dos handlers dos botões. Administradores nativos
e o proprietário do Discord possuem bypass inerente da plataforma, registrado no planejamento.

Sem `--apply`, o script só verifica por REST e abre SQLite em modo somente leitura, sem
Gateway, bootstrap ou migrations. `--apply` é uma ação futura de operador autorizado.
A API `provision_channels(..., controller=controller)` publica painéis separados usando
`audience="admin"` e `audience="member"`; a CLI sem controlador prepara apenas os canais.
O painel de membros tem tipo persistente `INVASIONS_MEMBERS` e é republicado após restart.
As chaves `invasion_*_channel_id` e `invasion_category_id` guardam os destinos.
Responsáveis operacionais usam **Área do responsável** na entrada de participação: a tela é
privada e cada ação revalida gestão/setagem. Ter esse acesso não concede participação, chat,
upload ou acesso ao painel administrativo. O cadastro de nova favela exige nome único e
esquadrões válidos; nomes equivalentes são rejeitados atomicamente mesmo em sessões concorrentes.
Visuais extensos são paginados sem omitir participantes.

Destinos ambíguos, tipos incompatíveis, ACL desconhecida e drift interrompem o processo.
Histórico não é apagado. Recuperação registra preimagens e canais criados; falha incerta após
início da publicação mantém ACL privada e destinos seguros para retry, sem tornar painel
administrativo público. Não usar o ativador antigo sozinho para organizar os novos canais.

**Última decisão: deixar pronto em Desenvolvimento.** Nenhuma alteração deste novo corte
foi aplicada no servidor ou publicada na main/produção.

Jobs têm claim persistente e token. DM proibida aparece como contato manual. Queda durante envio
tem resultado incerto e exige revisão manual, nunca reenvio cego. Saída da guild arquiva candidatura
e remove alocação sem apagar histórico. Nenhum I/O Discord dentro de transação de domínio.

Não publicar Desenvolvimento inteira nem substituir o runtime por main: há backlog fora do escopo
e drift operacional anterior. O instalador isolado valida hashes de seis preimagens/payloads, exige
ensaio de migrations em cópia consistente e bootstrap sem Gateway, guarda código e compensa falhas.
Backup antes de aplicar; verificar health200, Online e heartbeat avançando depois. Não simular faltas,
kills ou alterações de membros reais como smoke test.

Rollback de código usa `data/invasion-code-backup-*`. Tabelas 95–98 são aditivas e toleradas pelo
código anterior. Não restaurar automaticamente banco após novos registros: exige reconciliação.
