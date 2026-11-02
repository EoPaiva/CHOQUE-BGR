# Medalhas cumulativas de bate-ponto até 1.000 horas

## Correção de apresentação —02/11/2026

Pedido após screenshot200h: retirar nome duplicado, sempre mencionar Membro CHOQUE
e reagir clapping/👏. Embed passa a identificar o condecorado somente pela menção;
content inclui o cargo canônico member_role_id com allowed_mentions restrito ao ID.
Reação confirmada antes de DELIVERED; falha recupera a mesma mensagem pelo histórico.
Reparo único do cartão200h valida receipt/autor/footer/guild antes de editar. Como
edição não notifica, um aviso separado com role+link é autorizado pelo pedido e
deduplicado por histórico completo; não recriar condecoração nem alterar horas/cargos.
Escrita exclusiva principal; revisão independente. Instalação por mesmo overlay e
backup, preservando trabalho local de ciclo de horas.

- [x] Reproduzir duplicação e testes vermelhos de menção/reação.
- [x] Corrigir envio e retry; testar allowed_mentions e falha sem ping disponível.
- [x] Revisar, ensaiar, publicar módulo isolado e verificar saúde.
- [x] Dry-run e reparo do cartão real; conferir reação e notificação via REST.
- [x] Documentos atualizados; checkpoint privado restrito à correção validada.

Resultado:35 testes relacionados passaram e revisão independente PASS (26 testes
executados pelo revisor). Corrigido também o builder para bases que já possuem as
constantes MILESTONE_HOURS/DELAY: preservar as existentes se idênticas, sem colidir
nem ignorar alterações. Regressão cobre bases72d8097 e1640c4d.

Publicado somente activity_commands.py, SHA256
`46daf7ef7ff1fa3649472578e2cf4c3ed66762fc7d2187da418852cebe7bd0ac`.
Schema101 e241 outros arquivos iguais. Backup interno prévio
`data/security_backups/choque_bgr-20261102T065447Z.db`, ZIP/hashes no staging
`/home/user_discloud/_medals_presentation_20261102_v1`. Bundle16105 bytes,
SHA256 `933bd7cf22d7e9371f5dff4458bd093d941578d827106af4ca4267b10222a7a4`;
payload `0ea7b4570fa084dd39a812c8fb7e3fe70b27e23de88cdc905104f439da87a63d`.
Reinício03:56:18 BRT (`2026-11-02T06:56:18.92184623Z`), Online/API200 e dois
heartbeats novos4,1/3,7s. Não alterar DB, cargos, patentes ou o ciclo de horas.

Reparo real: mensagem original1566701243425099839 editada preservando receipt e
hora/total da condecoração; menção única ao membro, cargo canônico1146622062924943461
no content, reação confirmada por REST. Aviso novo1566707557039472722 com menção
ao cargo e link ao cartão, também com👏. Reparo validou autoria/footer/guild antes
de editar e não reenviou embed/condecoração. Executar seu dry-run antes de eventual
retomada: `scripts/repair_milestone_announcement.py` só aplica com --apply, deduplica
o aviso por histórico completo. Não rodar --apply rotineiramente; o reparo foi feito.

## Autoridade e limite

Pedido de02/11/2026: criar cargos200,300,400,500,600,700,800,900,1000h,
consultar horas reais e entregar a quem já atingiu os marcos. Preservar100h,
histórico, patentes, acessos e alterações locais do ciclo de horas em andamento.
Total oficial canônico; ciclo de eventos não participa. Não publicar pacote completo.

## Execução e risco

L3 operacional: cargos simbólicos sem permissões e concessões reais autorizadas.
Escrita exclusiva do agente principal; revisão/QA independente somente leitura.
Hardness V2 indisponível conforme checkpoint anterior; gates disponíveis do Harness.
Reutilizar persistência por milestone_key existente, sem migration nova. Recuperação
de código por backup/hash; nunca desfazer horas ou remover condecorações já entregues.

- [x] Localizar100h, registro idempotente e serviço canônico; preservar checkout sujo.
- [x] Testes de limites/cumulatividade,100h, retry e segurança de cargos.
- [x] Estender somente o adaptador ActivityCommands e suas definições.
- [x] Revisão independente,43 testes relacionados, lint e ensaio com SDK real.
- [x] Overlay de símbolos, backup interno e restart limitado autorizado.
- [x] Nove cargos criados sem permissões; fila com intervalo2s.
- [x] Concessão200h real conferida via REST; receipt DELIVERED, saúde aprovada.
- [x] Continuidade atualizada; checkpoint privado restrito ao bloco validado.

Aceitação: nove cargos reais, concessões por faixa sobre total válido, nenhuma medalha
acima do total, efeito repetido sem duplicar avisos e nenhuma mudança em horas/patentes.
Fila serial e discord.py cuidam dos limites; nenhum loop concorrente externo ao bot.

## Resultado real de02/11/2026

Antes: nove membros atuais com100h, um com200h, nenhum com300h ou mais. O histórico
de100h tem12 entregas antigas, preservadas mesmo que a elegibilidade atual tenha
mudado. Depois: nove novos cargos200..1000h confirmados por REST, todos sem permissões
e sem managed/default. O elegível200h possui o cargo; registro200h DELIVERED com
anúncio confirmado.100h permanece com12 receipts e nove elegíveis atuais com cargo.
Não retirar honrarias antigas, alterar totais, promover patente ou simular membro.

## Publicação isolada e recuperação

- Único alvo de código: cogs/activity_commands.py; substituição protegida de
  ActivityCommands e MILESTONE_FOOTER (com as duas novas constantes).
- Instalador scripts/activity_milestone_release.py reutiliza a implementação
  ranking_tag_release isolada por importlib, sem contaminar seu estado global.
- Runtime e ensaio usam fontes reais, inclusive os totais accounted_shift_*;
  nenhuma fonte local de shifts/ciclo de horas foi enviada.
- Staging interno `/home/user_discloud/_medals_release_20261102_v1` contém o bundle
  local v2. Artefatos somente de código; não versionar seus backups/metadados reais.
- Bundle13467 bytes, SHA256
  `9f5f70fc11c2d806361bd34a8af2bb2316a0d5af3cac7e3b2a10eb6e3e585398`.
  Payload `d379c7df38ad4a208a76ccdb891a4a032c20c20c23aaea58a2d5812e72009d37`.
  Wrapper `bb11f47f008b891aad3eee0e4595aa879f99512be83eaa0cee36eabe1711ca39`.
- Backup consistente interno `data/security_backups/choque_bgr-20261102T062901Z.db`,
  ZIP da fonte e hashes internos no state.json. Não restaurar o banco vivo.
- Fonte instalada SHA256
  `4ba6583d96cd0bc67b64dada96a08be911cb01b4a0898fe1576e925c3db5c5c8`.
  Outros241 arquivos de código/assets/configuração iguais. Schema101 preservado.
  O helper histórico imprime sources=2, mas o manifest verificado possui somente
  o alvo activity_commands.py; nenhum segundo módulo foi instalado.
- Reinício02/11/2026 03:30:35 BRT (`2026-11-02T06:30:35.447883996Z`), Online/API200,
  dois heartbeats novos30,2/28,9s. Concessão real verificada após esse reinício.

Revisor independente aprovou após corrigir: revalidação REST de cargos durante
fila; isolamento do helper; guard de guild também no fechamento do turno. Testes
provam footer por faixa, leitura de histórico completa e erro sem envio duplicado,
limite inferior/exato das nove faixas, cumulatividade e persistência idempotente.
Revisor rodou30 testes; execução principal relacionada43 passed. Suíte integral
não repetida; a falha preexistente de fingerprint Security continua em outro corte.

Rollback de código: usar o helper no staging com rollback e hashes intactos, seguido
de restart/verificação. Não remover cargos/concessões ou restaurar DB para desfazer
este código. Main/site/ciclo de horas não foram promovidos. Alterações locais do ciclo
e .serena preservadas fora do commit. Continuidade em private/Desenvolvimento.
