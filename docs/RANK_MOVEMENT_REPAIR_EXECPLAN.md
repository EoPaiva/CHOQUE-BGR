# Rebaixamento e sincronização — 2026-09-01

## Escopo e evidência

Preservar decisões de patente no principal; não alterar o REC2 nem regras de desligamento.
A correção de reimportação `7cf7cd0` já foi promovida e publicada. O reparo formal de um membro
foi revertido: a reconciliação pode importar cargos antigos antes da outbox; além disso a
outbox não removia patentes antigas quando a limpeza passiva estava desabilitada.

## Plano e gates

- [x] Reproduzir em testes a leitura obsoleta com movimentos pendentes/em processamento/retry.
- [x] Preservar somente a patente enquanto a saída correspondente ainda é elegível a retry;
  continuar projetando cargos funcionais e revogações de acesso reais.
- [x] Movimentos formais substituem todas as patentes mapeadas pela patente canônica atual.
- [x] Testar a jornada rebaixamento → startup → outbox → reconciliação; revisão independente.
- [x] 134 testes relacionados, 699 completos, Ruff, compileall, check isolado e diff-check.
- [x] Publicar com autorização vigente, backup verificado e pacote limpo.
- [x] Reparar somente o membro autorizado e verificar banco, cargos e apelido em produção.

## Riscos e recuperação

Decisão humana direta deve continuar prevalecendo. Jobs expirados, esgotados, concluídos ou de
outra patente não devem bloquear leitura. Nunca retirar cargos não mapeados como patente.
O código temporário de reparo não integra o repositório nem deve permanecer ativo em produção.
Backup pré-corte migration 80, quick_check ok e zero violações FK já foi verificado.
Falhas de console e interrupções do contêiner ocorreram; a última imagem limpa foi republicada.

## Revisão e aceitação local

A revisão independente reproduziu a atualização via API durante o I/O Discord e o eco do bot;
ambos agora preservam a decisão mais recente. Eventos humanos continuam autoritativos. A proteção
preserva somente a patente: revogações de funções/perfis continuam projetadas e testadas.
Sem migration nova e sem mudanças no site, recrutamento ou desligamento automático neste complemento.
O teste completo passou com 21 avisos de depreciação já existentes no uso de labels Discord.

Backup complementar: `choque_bgr-20260902T020222Z.db`, migration 80, integridade ok, FK 0,
SHA-256 `557c66096393e5bcd64960697d67a94c240464c4a96ff646476bb4dd6da1fe19`.

## Aceitação operacional

Runtime `920c07a` publicado por pacote criado com git archive; cinco hashes de código conferidos
remotamente. Discloud Online, API HTTP 200. Executor temporário removido, launcher original ativo.
A promoção Git usa PR de Desenvolvimento para main após este registro, sem push direto na main.

Reparo autorizado do membro `333414633471737868` no principal: ação `37`, outbox
`721af687-fe34-4ebd-89b2-063628748281` em COMPLETED na primeira tentativa, banco Recruta/SYNCED.
GET Discord confirmou cargo Recruta presente, Capitão ausente e apelido `[REC] Eduarda [118]`.
Não repetir o reparo. Nenhuma mutação foi solicitada no REC2 neste corte.
