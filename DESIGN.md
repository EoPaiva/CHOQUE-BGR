---
version: alpha
name: "CHOQUE BGR"
description: "Centro institucional de operacoes para alistamento, efetivo e comando da CHOQUE BGR."
colors:
  background: "#080f12"
  background-secondary: "#11181b"
  surface: "#1a2126"
  surface-elevated: "#2a3138"
  surface-solid: "#0d110e"
  text: "#f6f6f6"
  text-muted: "#a0a7b1"
  text-dim: "#8d98a2"
  action: "#2ecc71"
  action-strong: "#185b38"
  action-deep: "#0f3d29"
  warning: "#d3a64d"
  danger: "#cf5b55"
  info: "#6f9fbd"
  on-action: "#06120b"
typography:
  title:
    fontFamily: "Rajdhani, sans-serif"
  body:
    fontFamily: "Inter, sans-serif"
  mono:
    fontFamily: "IBM Plex Mono, monospace"
rounded:
  control: "2px"
  module: "4px"
  panel: "6px"
spacing:
  1: "4px"
  2: "8px"
  3: "12px"
  4: "16px"
  5: "24px"
  6: "32px"
  7: "48px"
  8: "64px"
components:
  button: { }
  input: { }
  panel: { }
  progress: { }
  stepper: { }
---

# CHOQUE BGR Design System

## Overview

### Creative North Star

Um posto de comando institucional contemporaneo: paineis tecnicos precisos, materiais escuros,
linhas de separacao e sinalizacao operacional controlada. A interface deve transmitir disciplina,
hierarquia e confiabilidade sem simular um jogo ou um terminal de ficcao.

### Product context and register

- **Audience and primary job:** candidatos realizam e acompanham o alistamento; membros e Comando
  administram efetivo, cursos, disciplina e operacoes com rastreabilidade.
- **Target market(s) and evidence:** comunidade brasileira CHOQUE BGR, conforme idioma, fluxos e
  dominio existentes no produto.
- **Locale(s) and language policy:** portugues do Brasil em toda a interface; termos tecnicos e
  siglas preservam o vocabulario oficial do sistema.
- **Usage scene:** desktop e celular, com tarefas operacionais frequentes, diferentes niveis de
  urgencia e alta densidade de informacao nas areas administrativas.
- **Register:** hibrido; institucional na area publica e utilitario nas superficies internas.
- **Memorable signature:** trilhos operacionais numerados e continuos mostram posicao, estado e
  proxima acao sem depender somente de cor.
- **Restraint:** formularios, tabelas, alertas e confirmacoes priorizam familiaridade, legibilidade
  e previsibilidade.
- **Anti-references:** nao usar neon, glassmorphism, cyberpunk, camuflagem decorativa, caveiras,
  armas como ornamento, HUD de jogo ou cartoes genericos de SaaS.
- **Token ownership/runtime mapping:** este documento espelha os tokens canonicos de
  `web/src/app/globals.css` (modelo runtime-first). Mudancas devem atualizar ambos e passar pelos
  gates de lint, typecheck, build, E2E e auditoria visual.

## Colors

O fundo e as superficies usam grafite quase preto, com contraste construido por tons e bordas.
Verde identifica acao e estado operacional; amarelo indica atencao; vermelho queimado, risco;
azul acinzentado, informacao. Texto principal, secundario e discreto usam respectivamente `text`,
`text-muted` e `text-dim`. Foco visivel e selecao nunca podem ser removidos.

## Typography

Rajdhani e reservado para titulos, numeros de destaque e rotulos institucionais. Inter e a familia
de leitura e controles. IBM Plex Mono identifica protocolos, estados, metadados e dados tecnicos.
Caixa alta e espacamento de letras ficam restritos a titulos curtos e rotulos, nunca a paragrafos.

## Layout

O ritmo segue a escala de 4 a 64 pixels registrada no frontmatter. Paginas publicas usam faixas
largas com uma acao dominante; paineis internos usam grade densa e divisores. A composicao deve
funcionar em 320, 390, 768, 1024 e 1440 pixels, sem scroll horizontal acidental nem mudanca de
geometria ao carregar ou entrar em estado ocupado.

A landing publica apresenta uma tela de conteudo por vez, com navegacao por botoes visiveis, sem
faixas empilhadas para scroll como mecanismo principal. Em telefone, zoom ou viewport curto, a
tela ativa pode rolar internamente para manter todos os controles acessiveis. A foto dos tres
operadores e uma referencia institucional do UX Lab restrita ao hero e ao alistamento; os dados
do portal nunca podem ser substituidos pelos numeros demonstrativos da referencia.

## Elevation & Depth

Hierarquia vem primeiro de tonalidade, linha, numeracao e densidade. `surface`,
`surface-elevated` e a sombra de painel existente podem separar camadas permanentes. Blur,
transparencia de vidro e sombras luminosas sao proibidos. Overlays devem manter contraste e foco.

## Shapes

Controles usam 2px, modulos 4px e paineis 6px. Bordas retas e cantos baixos reforcam a linguagem
operacional. Circulos ficam reservados para emblemas, avatares, indicadores e estados compactos.

## Components

### Foundational visual states

Todo componente interativo deve definir padrao, hover, foco visivel, pressionado, selecionado,
desabilitado, somente leitura e ocupado. Sucesso, alerta e erro combinam cor com texto ou icone.
Carregamento preserva o espaco do conteudo; skeleton so aparece quando reproduz a geometria final.

### Buttons and actions

Existe uma acao primaria por contexto. Secundarias usam borda; destrutivas ficam separadas e usam
vermelho. Icones acompanham rotulo textual, exceto controles universais com nome acessivel. Estado
ocupado desabilita repeticao sem alterar largura ou altura.

### Navigation and data display

Navegacao global permanece previsivel. Trilhos de etapa informam concluido, atual e a seguir em
texto. Tabelas preservam cabecalho, alinhamento numerico e alternativa responsiva legivel. Badges
nunca comunicam significado apenas pela cor.

### Forms and overlays

Campos possuem label persistente e validacao inline orientada a acao. `noValidate` e obrigatorio
quando o formulario possui validacao integral do produto; formularios ainda nao migrados mantem a
validacao nativa como proprietaria explicita ate receberem o contrato completo. Alertas, dialogs e
toasts pertencem ao aplicativo; `alert`, `confirm` e `prompt` nativos nao fazem parte do sistema.
Acoes irreversiveis exigem resumo e confirmacao separada.

### Iconography

Lucide e a familia canonica, com traco uniforme e tamanhos normalmente entre 14 e 24 pixels.
Icones decorativos usam `aria-hidden`; acoes incomuns preservam rotulo textual.

### Motion

Feedback usa 160ms e transicoes de conteudo 220ms. Movimento comunica mudanca de estado, aceita
interrupcao e respeita `prefers-reduced-motion`; nunca decora rotinas ou atrasa a proxima acao.

### Content and data visualization

A voz e direta, profissional e em portugues do Brasil. Protocolos e estados usam texto tecnico;
datas, percentuais e numeros usam formato local. Graficos so mostram dados canonicos e sempre
oferecem resumo ou tabela acessivel.

## Do's and Don'ts

- **Do:** usar linhas, numeracao e contraste para comunicar hierarquia operacional.
- **Do:** manter dados, permissoes e mensagens alinhados ao estado canonico do backend.
- **Don't:** transformar a interface em HUD de jogo, vitrine cyberpunk ou painel generico de SaaS.
- **Don't:** inventar metricas, etapas, prazos ou estados para preencher o layout.
