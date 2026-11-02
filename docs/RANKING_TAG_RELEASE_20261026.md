# Publicação limitada de Ranking e Tags — 26/10/2026

## Autoridade e escopo

Pedido explícito atual: "sobe", após a entrega `aebb8de` e divulgação da falha
preexistente do ensaio legado de Security. Publicar somente ranking Top 50/paginação
e recusa administrativa de Tags. Sem promover backlog, alterar site, dependências,
schema, permissões, canais ou dados de membros.

## Preflight factual

Discloud `choque-bgr-api` Online, RAM 656,7/2048 MB, último início observado
2026-10-21T03:38:20Z. Git privado em Desenvolvimento/aebb8de; main protegida preservada.
Produção tem diferenças de código não relacionadas no módulo de pessoal. A classe
de Tags corresponde por AST à base e os dois símbolos de ranking foram inspecionados.
Não substituir módulos inteiros a partir do checkout.

## Plano e gates

- [x] Conferir runtime real, Git e instruções.
- [x] Preparar overlay por símbolo com guardas AST e preservação dos demais bytes.
- [x] 30 testes focados, incluindo preimagem/colisão, drift e recuperação interrompida.
- [x] Revisão independente: recuperação parcial corrigida, oito testes do instalador
  repetidos pelo revisor; aprovação sem bloqueadores.
- [x] Stage apenas de helper/payload, sem fontes substituídas no upload.
- [x] Backup consistente interno de banco e ZIP das duas fontes exatas.
- [x] Ensaio isolado com fontes/dependências reais, sem env/Gateway/rede Discord.
- [x] Aplicação atômica com preimagens e hashes de fontes/assets/config protegidos.
- [x] Reinício autorizado, API200, heartbeat novo e hashes finais.
- [x] Seis documentos de continuidade atualizados; checkpoint privado ao encerrar.
- [ ] Smoke humano de paginação/recusa.

## Execução e recuperação

`scripts/ranking_tag_release.py` constrói payload de dois módulos, permite preparar,
aplicar, verificar e restaurar somente as duas fontes. O stage remoto deve usar uma
pasta nova `_ranking_tag_release_20261026_*`. Preparação registra hashes, backup de
banco com integridade/FK e versão, backup das fontes e candidatos ensaiados. Aplicação
recusa qualquer drift após a preparação; em falha de escrita restaura as preimagens.
Rollback posterior requer os hashes instalados intactos, restaura somente código e
é seguido de restart. Nunca restaurar automaticamente o banco vivo.

O upload do helper pode provocar restart do código antigo pelo mecanismo Discloud;
o restart após aplicar o overlay carrega as novas fontes. Nenhuma segunda instância
Gateway é iniciada. Não gerar candidaturas ou decisões fictícias em membros reais.

## Estado

Publicado o código de `aebb8de` por delta de símbolos em duas fontes. Restart real:
2026-10-26T22:20:44.904195482Z (19:20:44 America/Sao_Paulo). Primeira verificação:
Online, API200, dois heartbeats novos com idades 5,1/4,2s, schema100 preservado,
239 fontes/assets/config protegidos byte-idênticos.

Segunda verificação, após mais de dois minutos: mesmo startedAt, Online, sem
ramKilled/exitCode0, API200, heartbeats renovados com idades36,7/36,3s e mesmos
hashes/schema100. Consumo observado201,8/2048MB; nenhum reinício adicional.

Stage e recuperação: `/home/user_discloud/_ranking_tag_release_20261026_aebb8de_v2`.
`release.py` SHA256 `386f2618bef596bb7cc0f8c62e99749bbac486682f3588b491612a181519cb26`;
payload SHA256 `63c350d171b5f1664b130e157131cb9e10e5fae1633fcde9e06d2b54741dbb63`.
Backup consistente: `data/security_backups/choque_bgr-20261026T222006Z.db`,
SHA256 `68ec22f8a66632504e8809fcf9f155b8929bf9adf1cc7f22d3d63073320786572`,
integridade ok/FK0/schema100. Backup de código: `code-before.zip` dentro do stage,
SHA256 `f0a3ce53e7d2e0efd01c07415b409240675f226b0c43accfe05b406abd72ccac`.

Hashes instalados:
- `cogs/personnel_commands.py`: `163036dfc31a658242f332605fd8b45676a97b666a0c5ea44081214e43df5d4a`.
- `cogs/tag_commands.py`: `dae48fd600a8aa65d3077972b06319c7930fe95d340b8bb6bb96f2ebde8b439d3`.

O upload Discloud devolveu API400 por validação do requirements existente, porém
depositou os dois artefatos de preparação. Confirmados ambos os hashes reais pelo
terminal; aplicação antiga permaneceu Online com o mesmo início. Preparação e
aplicação prosseguiram pelo console, sem alterar/reinstalar dependências. Nenhum
pacote completo do checkout foi publicado. A versão real de PersonnelService usa
as views `accounted_shift_segments`/`accounted_shift_adjustments`; preservada integralmente.

Smoke humano pendente: abrir ranking, navegar até a quinta página quando houver
50 membros, e recusar uma solicitação real apropriada com motivo. Não foram criadas
decisões fictícias nem atualizados cartões em massa. Cartões antigos oferecem
Ver detalhes/Mais ações → Recusar; cartões novos/atualizados recebem o botão direto.

A suíte completa anterior registrou 1.478 aprovados,
1 ignorado e a falha preexistente do ensaio Security, reproduzida sem alterações em
seus insumos. Esse instalador histórico não será usado nem terá hashes enfraquecidos.
Os módulos Hardness V2 indicados pelo Harness não existem neste PC; usados os gates
locais disponíveis e revisão independente. Trabalho de escrita exclusivo do agente
principal; revisão somente leitura. Reparo 1; aceite técnico de produção confirmado,
smoke humano pendente. Main/backlog do site e de Invasões não promovidos por este corte.
