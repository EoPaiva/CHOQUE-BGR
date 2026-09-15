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
- [ ] Suíte completa, Ruff, compileall, `git diff --check` no estado final.
- [ ] Revisar nomes de arquivos staged; excluir `.serena/`, dados, bancos,
  backups, `.env`, segredos e logs.
- [ ] Commit/push somente em `Desenvolvimento`; registrar SHA exato.
- [ ] Exportar SHA limpo; verificar que stage exclui `web`, dados e artefatos.
- [ ] Capturar estado anterior do serviço sem ler logs/dados; publicar pacote
  de bot com requirements remotos preservados.
- [ ] Confirmar sucesso real da CLI, serviço Online estável e health HTTP 200.
- [ ] Smoke autenticado de todos os botões no Discord depende de operador e
  acesso real, não é substituído por testes locais ou pelo status Online.

## Recuperação

Se o serviço ficar Offline, parar a validação de novos fluxos e recuperar
somente o código por artefato anterior auditado, sem apagar/restaurar o banco
ativo. Uma reversão do estado SQLite requer autorização e drill próprios.
Não repetir deploys/restarts às cegas. O Git `main` permanece sem promoção
neste corte, para não incluir a entrega de frontend alheia ao escopo.
