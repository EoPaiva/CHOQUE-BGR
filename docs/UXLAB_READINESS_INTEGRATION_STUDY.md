# Readiness operacional — contrato e corte real (2026-09-14)

## Fonte e fronteira

- `/v1/readiness` exige `operations.view` e combina `ActivityService.current_dashboard` com
  `OperationsService.readiness`.
- Horas vêm de segmentos e ajustes canônicos. Meta e classificação semanal vêm da configuração
  vigente; o fuso define o início e o fim reais da semana.
- O frontend não possui fixtures. Dados sintéticos continuam restritos a unit/E2E.

## Derivações permitidas

- `completion_percent = total_ms elegível / target_ms elegível`.
- `elapsed_percent = tempo transcorrido / duração da semana no fuso configurado`.
- `pace_delta_percent = completion_percent - elapsed_percent`.
- Membros `EXEMPT` ficam fora dos dois lados da meta agregada.
- Alertas operacionais (`SUSPENDED`, `AWAY`, `UNAVAILABLE`) precedem alertas semanais (`NEAR`,
  `NOT_MET`) e a identidade é deduplicada.

## Estados e validação

- Meta ausente resulta em `NO_TARGET`; não há divisão por zero, `NaN` nem percentual inventado.
- A interface mantém tabela e composição, acrescentando ritmo, alertas e estados semanais.
- O gate cobriu contrato API, vazio/sem meta, deduplicação, desktop, tablet, mobile, ultrawide e
  escala 125%, além de lint, tipagem e build.

Este registro documenta uma implementação local em `Desenvolvimento`; não autoriza deploy.
