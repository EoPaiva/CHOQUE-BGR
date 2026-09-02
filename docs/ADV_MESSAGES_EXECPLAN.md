# ADVs individuais — 2026-09-02

## Pedido e limites

Uma advertência por mensagem no canal de ADVs, menção válida ao membro e apresentação
militar institucional da CHOQUE. Preservar punições, prazos, cargos, auditoria, provas
privadas e registros históricos. Não alterar o site nem a exclusão de cadastros,
cujo escopo continua aguardando decisão do proprietário.

## Implementação

- [x] Migration 84 aditiva: vínculo durável ADV/mensagem e tentativa de envio.
- [x] Publicador dedicado em cogs/adv_publication.py: identificação no corpo,
  nome de apoio, estado, motivo, gravidade, patente e prazo; sem provas privadas.
- [x] Reutilizar mensagem por ID, recuperar envio antes do commit e não interpretar
  erro de permissão/rede como mensagem apagada. Não gerar pings a cada atualização.
- [x] Converter páginas agrupadas existentes em índice/aviso de formato novo,
  somente em mensagens comprovadamente pertencentes ao bot.
- [x] Reconciliação periódica para novas ADVs, vencimento, revogação e cumprimento.
- [x] Testes de formato, identidade, limites Discord, concorrência/restart/falhas,
  estado terminal, migração e preservação de dados; lint/compile/check e suíte Python.
- [x] Atualizar handoffs com evidência e limite de publicação.

## Aceite e operação

Cada ADV ativa tem um único vínculo persistido; estado terminal edita a mesma mensagem.
Menção nunca fica em título/nome de campo; nome cadastrado evita mostrar apenas um ID
quando o Discord não resolver a conta. Nenhuma evidência/observação privada é publicada.
Código em Desenvolvimento; não realizar exclusões reais nem publicar produção neste corte.
Rollback de código tolera tabela aditiva; não remover histórico nem restaurar banco vivo.

## Evidência local

- 21 testes do publicador e 10 testes disciplinares passaram. Casos: duas ADVs para o
  mesmo membro; restart/concorrência sob lock; resposta perdida depois do envio; falha
  do commit; HTTP 403/rede sem recriar; mensagem removida; autor diferente; encerramento;
  migração das páginas antigas; privacidade; menções; limites; falha isolada; outra guild.
- Recuperação não limitada às últimas 100 mensagens; 251 ADVs selecionadas sem o corte
  antigo de 250. Upgrade real 83→84 preservou punição e painel, com FK check sem erros.
- Revisão independente sem P1/P2; garantia de concorrência pressupõe uma única instância
  Gateway, como a arquitetura existente. Publicação sob lock do cog.
- Ruff, compilação e secret scan aprovados. main.py --check em banco temporário: migration 84,
  22 cogs, 46 comandos e 37 views persistentes. Nenhum sistema de voz foi iniciado.
- Menções são renderizadas no corpo, mas notificações repetidas ficam desabilitadas.
  Texto livre escapa menções/formatação; evidência e observação privadas não são publicadas.
- Não há backfill de advertências encerradas antes da implantação; todas as ativas são
  publicadas, e suas mensagens ficam no histórico quando forem encerradas.
- Suíte geral: 811 testes passaram em 256,94s, com avisos de depreciação. Duas regressões
  adicionais (upgrade e 251 ADVs) passaram na suíte focada após a coleta da suíte geral.
- Hardness: PASS_WITH_NOTES. Falta somente publicação/aceite real, não autorizados neste corte.
