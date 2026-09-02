# Sincronização de conclusões principal ↔ REC2

## Pedido e limites

Atualizar catálogo/cargos de conclusão do principal usando REC2 e propagar cursos
nos dois sentidos, inclusive conclusões futuras. Não copiar patentes, apelidos,
cargos de equipe, permissões, inscrições ou agendas. Preservar registros e cargos
históricos sem inventar equivalência entre cursos antigos e novos.

## Estado inicial e riscos

- Desenvolvimento em 8f5e264; PR documental #32 ainda em CI; uv.lock e diretórios
  locais desconhecidos preservados. Nenhuma publicação desta mudança ainda.
- Principal é origem somente leitura do cutover: não executar ensure_defaults
  nele, pois também altera equipe/regras de promoção.
- Conclusão de turma usava source COURSE_SYSTEM, rejeitado pelo CHECK do ledger.
- Catálogo corresponde por internal_code, nunca por cargo entre servidores.
- Remoção manual deve propagar revogação, sem um cargo atrasado ressuscitá-la.
- Ausência de membro, erro de API e reinício não podem apagar qualificações.

## Implementação e aceitação

1. Corrigir source de conclusão; teste real de aprovação com presença.
2. Ponte opt-in validando o vínculo principal/REC2. Estado durável por pessoa/curso,
   revisão e entregas independentes. Projeção no ledger local quando há cadastro;
   nenhum cadastro/patente criado pela ponte.
3. Catálogo/cargos de conclusão sem permissões no principal; histórico desativado
   no catálogo, nunca apagado. Backfill aditivo dos sete cursos equivalentes;
   revogações explícitas prevalecem. Importação não confunde staff com conclusão.
4. Gateway manual/join e outbox de conclusão acionam a ponte; retries limitados
   em frequência e erro observável. Eventos do próprio bot não geram ciclos.
5. Testar dois sentidos, revogação, ausência/retorno, reinício, falha parcial,
   isolamento de terceiro servidor, idempotência, catálogo e aprovação.
6. Ruff, compileall, main.py --check, pytest completo e revisão independente.
   Publicar somente com gates aprovados, backup e verificação operacional.

## Progresso

- [x] Leitura e mapa dos fluxos; revisão independente somente leitura.
- [x] Implementação e 35 testes específicos; aprovação de turma com presença testada.
- [x] Revisão independente sem P1/P2 pendentes; Ruff, compileall, secret scan e
  check isolado migration83/22cogs/46comandos/37views aprovados.
- [ ] Suíte completa/CI e promoção.
- [ ] Backup, aplicação, reconciliação e evidência real.

## Decisões verificadas

- Migration83 aditiva: estado compartilhado revisionado e entregas independentes.
  Consome ledger e audit Discord com curso/ator/vínculo verificados; jamais usa
  snapshots atrasados do Gateway como novo GRANT. Cursor persistido e baseline
  anterior à enumeração preservam revogações durante bootstrap e reinício.
- Exige leitura de auditoria nos dois servidores; falha pausa entregas. Grants de
  cadastros inativos ficam bloqueados. Cargo com privilégios ou mapping de
  patente/RBAC/equipe não é aceito como conclusão na origem nem no destino.
- Preserva IDs de cargos existentes, atualiza catálogo público principal para os
  sete cursos e encaminha inscrições para REC2. Não reativa agenda no principal.
- Meus Cursos passa a mostrar ledger de qualificações, incluindo sincronizadas.
- Priorização de revogação/evento novo, lote máximo4 a cada5s, retry5min e retomada
  no ingresso. Cadastro concluído depois do envio recebe projeção reparada.
- Inspeção real somente leitura antes do deploy: sete cargos válidos por servidor,
  zero titulares desses sete cargos, auditoria acessível nos dois. Histórico de
  conclusão ainda será comparado pelo bootstrap; cursos antigos não são convertidos.
- Corrigida perda silenciosa: INSERT OR IGNORE com source COURSE_SYSTEM era
  ignorado pelo CHECK. Usa TRAINING; payload mantém origem detalhada COURSE_SYSTEM.

## Operação

- Habilitar course_qualification_bridge_enabled somente no principal já vinculado.
- `python scripts/inspect_course_bridge.py --scan-members` não altera nada e imprime
  apenas catálogo/contagens/filas, nunca credenciais ou lista pessoal.
- Verificar backup pré e pós, health porta8080, status Discloud, catálogo visível,
  backfill_done e filas antes de afirmar conclusão. Não gerar aprovação fictícia.

Rollback: desabilitar course_qualification_bridge_enabled no principal; código
anterior tolera tabelas aditivas. Cargos e histórico existentes não são removidos.
