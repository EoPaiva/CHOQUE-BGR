# Ranking de horas e recusa de Tags — 26/10/2026

## Escopo aprovado

- Ranking de Horas: aumentar de 20 para até 50 membros por consulta, com paginação.
- Tags: o administrador recusa a solicitação; não é uma recusa do próprio membro.

## Comportamento

O painel de Ranking e a entrada pela Central do Membro preservam os períodos
Hoje/Semana/Mês/Total. Cada consulta apresenta dez membros por página, até cinco
páginas. As posições são globais e os cálculos de horas permanecem no serviço
canônico. A navegação é privada, vinculada ao usuário/servidor e revalida o módulo.
As interações são reconhecidas antes das consultas para respeitar a janela do Discord.

Cartões de Tags aguardando set, assumidos, aguardando confirmação ou com pendência
ganham o botão persistente Recusar. Abrir o formulário exige `tag.reject`, servidor
correto e situação atual elegível. O formulário existente exige motivo e revalida
permissões ao enviar. A decisão reutiliza versão otimista, auditoria, encerramento,
notificação e reconciliação de cargos existentes. Nenhuma permissão foi ampliada.

Cartões antigos mantêm Ver detalhes/Mais ações → Recusar; o novo botão direto aparece
nos cartões criados ou atualizados pelo renderizador após a publicação. Não é necessário
recriar canais ou apagar mensagens para usar o fluxo administrativo.

## Evidência e estado

- Os dez testes novos falharam antes da implementação pela ausência dos controles.
- 22 testes focados passaram após a implementação; Ruff e diff-check passaram.
- Revisão independente: sem achados; 22 testes focados também passaram na revisão.
- Suíte Python completa: 1.478 passaram, 1 ignorado, 1 falhou (612 s).
- Falha preexistente: `tests/test_security_release_delta.py::test_idempotent_delta_still_verifies_payloads`,
  com `release source fingerprint mismatch: choque/bot.py`. Reproduzida isoladamente
  (1 passou, 1 falhou). Teste, instalador e todos os arquivos usados pelos hashes
  estão idênticos à base `eef2782`; nenhum pertence a este ajuste. O instalador
  exige fontes congeladas de seu release antigo, mas o teste copia as fontes atuais.
  Não alterar fingerprints nem contornar a verificação de segurança para liberar
  este corte. A suíte completa não está verde; corrigir o ensaio legado separadamente.
- Desenvolvimento é a branch do corte. Nenhuma publicação, reinício ou alteração no
  Discord de produção foi executada nesta tarefa.

## Retomada

O corte está validado pelos testes focados e revisão; registrar o checkpoint no remoto
privado de desenvolvimento com a falha de baseline explicitada. A publicação em produção
é uma etapa separada, preservando o drift de
runtime documentado no handoff de Invasões. Após uma publicação autorizada, validar
humanamente as cinco páginas do ranking e a recusa de uma solicitação de teste.
