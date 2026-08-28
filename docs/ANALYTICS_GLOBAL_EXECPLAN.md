# Analytics Global — corte incremental do Prompt Master

## Contrato e escopo (2026-08-28)

Retomada autorizada pelo reenvio da fonte e `Continue`. Fonte confirmada pelo SHA original.
Este corte atende parte das seções 13/14/54/59/61; não conclui as 65 seções.
Preservar adiamentos específicos de QA/performance globais e heatmap, e as exclusões da auditoria
de 26/08. A numeração dessas filas não equivale às sete fases sugeridas pelo prompt.

- Entrada nova `/analytics`, menu Inteligência, permissão existente `reports.view` revalidada na API.
- API `/v1/analytics/activity`: presets 24h/7d/30d/90d/180d/365d/tudo/personalizado; datas locais
  no fuso configurado; granularidade hora/dia/semana/mês. Limites explícitos de 400 buckets,
  50.000 registros e 10 anos, com rejeição orientada, nunca truncamento silencioso.
- Reutilizar `ActivityService`, `countable_shift_clause`, segmentos, ajustes, configurações e BFF.
  Não mudar cálculos existentes, tabelas, snapshots, ponto ou permissões.
- Duração medida: interseção de segmentos válidos com cada janela semiaberta [início,fim).
  Sessões/membros: distintos com segmento positivo no intervalo, não soma de contagens diárias.
  Ajustes: canônicos pela data inicial da sessão, somente no resumo; não distribuídos no gráfico.
  Total ajustado: clamp por membro no período como no serviço canônico. Soma dos segmentos e
  ajustes pode diferir do total por esse clamp; explicitar a política.
- Comparação: janela imediatamente anterior de igual duração, mesmo instante de consulta; percentual
  sem base não calculado. Ausência de registros não comprova inatividade ou retenção completa.
- UI: linha verde sem suavização, grade discreta, detalhe por mouse/toque/teclado e tabela equivalente;
  sem novo pacote, polling, cache compartilhado, gráfico 3D ou dados pessoais.
- Risco: privacidade/guild, limites, DST, pausas, ajustes, contagens distintas, negativos e dados vazios.
  Recuperação: retirar rota/menu novos; nenhuma migration ou efeito externo.

## Ordem e evidências

- [x] Fonte integral recuperada; instruções e serviços existentes inspecionados.
- [x] Matriz das 65 seções reconciliada com código (revisão independente).
- [x] Testes RED do contrato e agregação (método de Analytics ausente antes da implementação).
- [x] Serviço, endpoint, navegação e UI.
- [x] Testes focados, regressões Python/Web, lint/typecheck/build e smoke local.
- [x] Revisão independente, correção DST e handoff; retoque visual final com novo build/E2E.
- [x] §19: estatísticas de sessão calculadas a partir dos segmentos válidos, com média, mediana,
  maior sessão e seis faixas de duração; painel visual integrado ao Analytics Global.
- [x] §20: funil de novos membros no recorte (`registered`, primeiro ponto, 5h, 10h e atividade
  após 30 dias), com teto de 50.000 cadastros/segmentos e critérios expostos na interface.
- [x] §21: retenção mensal entre coortes consecutivas, com ativos, mantidos e percentual; o critério
  factual (`at_least_one_valid_segment`) fica explícito na interface.
- [x] §22: recordes globais do recorte (dia, semana, pico simultâneo, efetivo, sessões e sequência)
  derivados em memória dos segmentos válidos, sem IDs no DTO.
- [x] §23: sinais informativos de queda de atividade e aumento de sessões acima de 8h, sempre com
  comparação explícita e sem acionamento automático.
- [x] §24: atividade administrativa agregada a partir de `audit_logs`, com saúde de entrega e ações
  frequentes, sem expor atores, motivos ou payloads.
- [x] §25: ranking de aplicação de tags a partir de `TAG_SET_PERFORMED`, limitado aos 20 responsáveis
  mais ativos e sem expor os membros atendidos.
- [x] §§26–28: processamento de formulários com aceitos/negados, taxa com amostra mínima, tempos
  médio/mediano/extremos, SLA explícito e concentração dos três maiores processadores.
- [x] §29: perfil administrativo agregado por responsável e categorias auditadas, sem payloads,
  motivos ou alvos pessoais.
- [x] §30: Pulso da Choque com efetivo atual e horas do dia, usando apenas o snapshot factual;
  previsões e expectativas continuam fora deste corte.

Sem push, PR, deploy, acesso a banco real/segredos ou alterações Discord nesta execução.

## Evidências locais

- Python: suíte ampla com **709 testes aprovados**. Após o último ajuste DST, regressões focadas
  de Analytics/API/relatórios: **9 aprovados, 52 deselectados**. São execuções distintas, não somar.
- Web: **242 testes / 57 arquivos aprovados**; regressões focadas repetidas após retoques da UI.
- Ruff em `choque cogs command_center tests main.py`, compileall, Web lint/typecheck e
  `npm audit --omit=dev`: aprovados, nenhuma vulnerabilidade no audit de dependências de produção.
- Startup sintético: `CHECK_OK`, migration 57, 21 cogs, 46 comandos, 35 views persistentes.
  Usou `AppConfig` explícito e SQLite temporário, sem ler `.env` ou banco operacional.
- Secret scan: `SECRET_SCAN_OK`; candidato limitado a fontes/testes/docs, excluindo apenas
  diretórios de build `.next*`. Artefatos antigos não foram removidos.
- E2E autenticado com fixture **sintética, assinada e restrita a localhost**: navegação desktop e
  drawer mobile, 1440/390 px, filtros 30d/7d, erro personalizado, teclado, hover/fixação/soltar,
  troca de métrica, tabela e ausência de overflow. Não substitui OAuth/Discord real ou teste humano.
- Capturas locais: `web/test-results/analytics-1440.png` e `analytics-390.png`.
- Resultado final do build novo + E2E: **1 aprovado em 56,0 s**, incluindo as duas larguras,
  cinco métricas sem rolagem lateral e rótulo grande medido dentro dos limites do SVG.
- Revisão independente encontrou janela horária sem avanço em transição DST de meia hora.
  Corrigido e coberto com Australia/Lord_Howe; preservados limites e calendário local.
- Segundo achado de revisão: rótulos grandes cortados no celular. Fechado com notação compacta
  apenas nos eixos, margem e transformação do cursor consistentes; detalhe/tabela mantêm valores
  completos. Regressão geométrica usa `999,9 mil h`; revisão independente confirmou a correção.
- Fonte original e cópia local conferem após normalizar CRLF/LF e newline final. Hash do anexo
  não deve ser confundido com hash da cópia: ver `docs/source-prompts/README.md`.

### Build Windows e reprodução

`EPERM` no build antigo foi contornado sem apagar diretórios do usuário. `CHOQUE_NEXT_DIST_DIR`
permite saída isolada; produção continua usando `.next` quando a variável está ausente.
O E2E padrão usa `.next/analytics-e2e`; não executar build padrão no diretório pai simultaneamente.
`CHOQUE_E2E_REUSE_BUILD=1` só serve para repetir teste sobre o mesmo build já compilado, nunca
para certificar código-fonte novo. A validação final usa **build novo**, sem esse atalho:

```powershell
Set-Location 'C:\Users\mateu\OneDrive\Documentos\ChatGPT\Discord\CHOQUE-BGR\web'
$env:CHOQUE_NEXT_DIST_DIR = '.next/analytics-accepted'
npm run test:e2e -- --project=desktop-chromium --grep 'analytics global'
```

## Limite e próxima dependência

Este corte entrega horas medidas/ajustadas, contagens distintas de militares/sessões, filtros,
comparação e as métricas dos §§19/20. A duração de uma sessão é a soma dos segmentos válidos intersectados
com o recorte; pausas não contam, sessões abertas usam o instante do snapshot e faixas são semiabertas
(<1h, 1–2h, 2–4h, 4–6h, 6–8h, 8h+). §20 usa `joined_at` como entrada do funil e soma segmentos
válidos desde o cadastro; 5h/10h são marcos acumulados no recorte e “após 30 dias” exige atividade
depois do aniversário de 30 dias. §21 compara conjuntos distintos de membros com segmento válido em
meses consecutivos; o último mês fica sem base até existir o seguinte. Não entrega todas as métricas
do §14 nem encerra §§13/14.
Transferências/S2 exigem conciliação das regras registradas; heatmap/QA geral/performance geral e
demais exclusões permanecem como na matriz. Promoção/deploy são outro gate.

## Gate Hardness final do corte

**PASS_WITH_NOTES.** Contrato local, integração, falhas previsíveis, regressões, segurança e
evidência atendidos; achados de revisão corrigidos. Notas: o mestre inteiro permanece parcial,
validação externa/humana não foi executada e não houve publicação. Consulta é bounded, sem nova
dependência ou schema. Dois agentes auxiliares limitaram-se a auditoria, revisão e QA independente.

## Gate de promoção solicitado em 28/08/2026

Proprietário autorizou `main` se os gates passarem. Commit em `Desenvolvimento`, PR para `main`,
Security gate e CodeQL obrigatórios, merge condicionado ao SHA testado. Sem deploy manual da API.
Adicionado fallback HTTP 404 e teste para frontend novo/backend anterior: aviso honesto de API
indisponível, acesso a `/reports`, sem dados inventados ou confusão com ausência de atividade.
