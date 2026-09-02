# Sincronização de conclusões principal ↔ REC2

## Pedido e limites

Atualizar catálogo/cargos de conclusão do principal usando REC2 e propagar cursos
nos dois sentidos, inclusive conclusões futuras. Não copiar patentes, apelidos,
cargos de equipe, permissões, inscrições ou agendas. Preservar registros e cargos
históricos sem inventar equivalência entre cursos antigos e novos.

## Estado inicial e riscos

- Desenvolvimento em 8f5e264; PR documental #32 ainda em CI; uv.lock e diretórios
  locais desconhecidos preservados. Nenhuma publicação desta mudança ainda.
- Não executar ensure_defaults na ponte: também altera equipe/regras de promoção.
  A inspeção operacional posterior mostrou que as flags do antigo cutover não
  estão persistidas em produção. O vínculo real é identity_source_guild_id no REC2.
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

- Habilitar course_qualification_bridge_enabled somente no principal; definir
  course_qualification_bridge_target_guild_id=1541908574463070311. A ponte exige
  esse destino explícito e identity_source_guild_id no REC2 apontando de volta.
  Não depende de ativar flags de migração de recrutamento.
- `python scripts/inspect_course_bridge.py --scan-members` não altera nada e imprime
  apenas catálogo/contagens/filas, nunca credenciais ou lista pessoal.
- Verificar backup pré e pós, health porta8080, status Discloud, catálogo visível,
  backfill_done e filas antes de afirmar conclusão. Não gerar aprovação fictícia.

### Evidência do primeiro corte operacional

- PR33, código cfe36ca, main cce7b65; CI Security gate e CodeQL aprovados, suite
  final com782 testes coletados. Runtime SHA256 dos módulos conferiu; migration83.
- Backup pré: choque_bgr-20260902T054303Z.db, v82, integrity=ok/FK0,
  SHA256 74efca46034dcfbb2e877725f34e9e9669e8f314954c3ad059912671296b7c63.
- Discloud retomada às05:48:54 UTC, health200. Primeira tentativa start recebeu409
  durante transição; segunda recebeu200. Nenhum dado restaurado/apagado.
- Flag da ponte foi ligada, mas exigência do cutover antigo deixou recurso inerte:
  zero baseline/filas e nenhuma alteração de curso. Correção: vínculo próprio
  explícito + validação reversa de identidade, sem mexer no recrutamento.
- Correção do vínculo:44 testes específicos passaram, incluindo8 destinos inválidos,
  operação sem qualquer flag do cutover e cargos com mapping QUALIFICATION legítimo.
  Ruff/secret scan/diff-check aprovados. Inspeção real:zero mudanças do ledger ligadas
  aos sete cursos ativos; nenhum histórico novo deve ser inventado no bootstrap.
- Fechado também o caminho de avaliações individuais: elas gravam member_qualifications
  sem outbox. O worker agora ingere resultados aprovados novos continuamente, em lote
  de até500, somente se posteriores ao estado compartilhado. Regressão de tick real
  após bootstrap + revogação posterior passou; suíte específica agora45 testes.

Rollback: desabilitar course_qualification_bridge_enabled no principal; código
anterior tolera tabelas aditivas. Cargos e histórico existentes não são removidos.

### Gate da correção

- CI da PR34:792 testes Python passaram;106 testes web passaram, mas o processo
  falhou duas vezes por callbacks React após jsdom encerrar window, em changes/page.
- Setup global não registrava cleanup (globals do Vitest desligados). Correção
  limitada à infraestrutura de testes: desmontar cada render e drenar a fila
  immediate antes do teardown. Nenhuma alteração visual ou supressão de erros.
- Ponte permanece desativada em produção até novo CI completo aprovado.

### Aceite final — 2026-09-02 11:08 UTC

- Correção do setup de testes validada: 107 Web em paralelo/sequencial e revisão independente.
  CI 33621902431/33621902425 verdes (792 Python, 107 Web e build). PR34 mesclada:
  código aec0dca, main 82f368c. A versão anterior cfe36ca foi substituída.
- Publicação por clone limpo/SkipRequirements: API 200; Online desde 11:02:41 UTC e health 200.
  Hashes bridge/cog/database conferidos; migration 83 íntegra.
- Flag e destino explícito ativos, backfill_done=true, zero filas/estados. Sete cargos válidos
  nas duas guilds, auditoria legível. Não há titulares dos novos cargos no corte; não houve
  teste destrutivo/fictício em membros reais. Falhas/revogações/join cobertos por 45 testes.
- O antigo canal do catálogo retornou 404 e não consta da listagem atual. Reparado setting
  para o canal existente avisos-de-cursos 1544556877004939354, com auditoria. Publicação do
  catálogo pelo método validado via REST, sem Gateway adicional. Mensagem 1544665006245941249
  tem 7 cursos/convite/zero botões. Referências históricas preservadas, canais ausentes ignorados.
- Backups pré/pós com integrity ok/FK0: 20260902T105833Z / 20260902T110800Z; hashes no SESSION_HANDOFF.
- Hardness: PASS_WITH_NOTES. Entrega real de cargo aguarda conclusão legítima futura (não há
  titulares atuais); catálogo e configuração foram confirmados no Discord e banco em agregado.
