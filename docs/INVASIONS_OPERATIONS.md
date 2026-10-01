# Central de Invasões

Configuração → Painéis → Invasões publica a Central no canal escolhido. O painel e confirmações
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

Formulários administrativos usam os números exibidos no painel privado. Alocação:
MEMBER, RESERVE, LEADER, VICE_LEADER, SECOND_VICE, HELI_PILOT, HELI_GUNNER_1/2,
ARMORED_DRIVER, ARMORED_FRONT, ARMORED_REAR_LEFT e ARMORED_REAR_RIGHT.

## Templates / fotos

- Jacaré: P1 10/60; P2 10/61; Parkour 6/62; Tronco 15/63; 2 reservas por esquadrão.
- CDD: P1 10/60; P2 12/61; P3 14/62. Coringas exige configuração de capacidade antes de operar.
- Templates / fotos cria/edita capacidades, frequências e reservas com versão. Operações antigas
  preservam snapshots; não ganham novos valores retroativamente.
- No canal da Central, responsável `invasion.settings` menciona o bot, anexa uma foto real de até
  10 MB PNG/JPEG/WEBP e escreve `invasao-foto JACARE` (ou outro template).
- Marcadores aprovados: JSON `{"P1:LEADER":{"x":0.5,"y":0.5}}`, coordenadas normalizadas.
  Posições genéricas usam nº assignment na chave exibida pelo visual/briefing.
- Sem fotos/posições aprovadas há visual textual local, nunca mapa inventado. Storage e cache:
  `data/invasions`, fora do Git; metadados removidos e limite de pixels na importação.
- Prazo ambíguo de meia-noite, Coringas e imagens reais continuam decisões do operador.
- Mídia neste corte é vínculo HTTPS persistido, não download automático de arquivos de terceiros.

## Recuperação / publicação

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
