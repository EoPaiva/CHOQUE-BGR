# Correção dos controles de cursos — corte 2026-09-15

## Escopo e autorização

O proprietário pediu revisão integral dos controles das mensagens de turmas no
servidor de recrutamento e autorizou a publicação desta correção na Discloud.
Após ciência do veredito `FAIL` em `SECURITY.md`, autorizou expressamente uma
exceção somente para este deploy. O risco operacional continua registrado; esta
autorização não cobre cortes futuros.

O pacote deve conter apenas o runtime Python/API/bot versionado. A branch
`Desenvolvimento` inclui também uma entrega de frontend não relacionada; não
promover nem publicar o frontend neste corte. Nenhuma migration nova foi feita.

## Causa e mudança

- Mutação transacional confirmada, mas resposta privada retida até a
  reconciliação de todos os cartões e painéis Discord; uma requisição lenta
  deixava a interação em estado de espera.
- Projeções de turmas agora entram em fila por guild e ID, após a resposta;
  mudanças da equipe sem turma afetada atualizam somente painel/roster/avisos.
- A fila agrupa IDs e tenta novamente respostas HTTP transitórias (429/5xx).
- O botão de limpar habilitações usava o primeiro filho da view, que era o
  próprio botão e não a seleção de cursos.
- Mudanças de permissão da call passam a informar progresso e a distinguir
  estado salvo de ACL aplicada; falhas não são apresentadas como sucesso.
- O início não altera mais a turma se a call configurada não existe; uma
  falha entre essa checagem e a ACL posterior é informada como parcial.
- `discloud.config` foi alinhado aos 2048 MB observados como já alocados no
  serviço, evitando reduzir o limite durante o commit do pacote.

## Gates e observação

- [x] Testes reproduzindo espera da substituição e a falha de limpar seleção.
- [x] Testes de progresso/falha de ACL em início, fim, aprovação, cancelamento
  e entrada excepcional; fila, retry, coalescência e atualização dirigida.
- [x] Suíte específica de cursos: 222 testes passaram no estado final.
- [x] Suíte completa: 1081 testes passaram; Ruff, compileall, `git diff
  --check` e scan de segredos passaram no estado final.
- [x] Revisar nomes de arquivos staged; excluir `.serena/`, dados, bancos,
  backups, `.env`, segredos e logs.
- [x] Commit/push somente em `Desenvolvimento`: `c4a2982`; `main` intocado.
- [x] Exportar SHA limpo; stage de 181 arquivos, hash do código conferido,
  `web`, requirements, dados e artefatos excluídos; RAM 2048 MB.
- [x] Capturar estado anterior do serviço sem ler logs/dados; publicar pacote
  de bot com requirements remotos preservados.
- [ ] Confirmar sucesso real da CLI, serviço Online estável e health HTTP 200:
  CLI retornou HTTP 200 e Online/health 200 logo após o reinício, mas o app
  ficou Offline na observação seguinte. Este gate **não passou**.
- [ ] Smoke autenticado de todos os botões no Discord depende de operador e
  acesso real, não é substituído por testes locais ou pelo status Online.

## Recuperação

Antes do corte, o serviço estava Online com 2048 MB e health 200. A cópia
opaca de código pela API Discloud falhou com HTTP 524. O utilitário versionado
criou backup SQLite consistente **no próprio provedor**: migration 90,
`integrity=ok`, `fk=0`, SHA-256
`75c09abe48f66a7c0351bfa4ea427a82b5ece318a7969197fa505f26cc8ef55d`;
o restore drill em cópia descartável passou. Não há backup off-site confirmado
nem artefato exato do código anterior por essa API.

Depois do commit Discloud, o serviço iniciou e respondeu health 200, mas ficou
Offline na checagem seguinte e permaneceu assim. Console de comando retornou
erro 500. Após autorização específica do proprietário, os logs foram lidos
somente fora do repositório e resumidos sem IDs, dados pessoais ou conteúdo de
mensagens. A inicialização registrou `CHECK_OK`, carregamento do Cog de cursos
e conexão ao Gateway. Há erros tratados de tickets/carreira e uma sequência de
HTTP 429, mas nenhum traceback fatal ou marcador `CHILD_EXITED`. A plataforma
informou `exitCode=137`, `ramKilled=false`, `autoRestart=false` apesar do
`AUTORESTART=true` no arquivo de configuração. Uma única tentativa controlada
de `app start` em 2026-09-15T11:10:22Z tornou o serviço Online e health 200;
ele voltou a ficar Offline em menos de um minuto, com o mesmo código 137.
O último marcador do log foi HTTP 429 em 2026-09-15T11:11:04Z. Esses 429 são
um problema operacional, mas não demonstram que causaram o encerramento do
contêiner. É necessária a causa do SIGKILL no nível do provedor; não repetir
deploys/restarts às cegas. Recuperar somente
o código por artefato anterior auditado ou patch compatível, sem apagar ou
restaurar o banco ativo. Uma reversão de SQLite requer autorização e drill
próprios. O Git `main` permanece sem promoção para não incluir frontend alheio
ao escopo. O smoke dos botões no Discord está bloqueado enquanto o app Offline.
