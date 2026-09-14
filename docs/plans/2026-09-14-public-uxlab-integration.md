# Integração pública UX Lab — plano de execução

## Resultado e limites

- A landing `/` apresenta Início, Sobre, Requisitos, Processo e Contato como telas trocadas por navegação visível; o conteúdo principal não é uma página longa de âncoras.
- A fotografia dos três operadores do UX Lab é a arte principal. Os quatro indicadores continuam vindo exclusivamente de `/v1/public/landing` e mostram indisponibilidade sem fabricar números.
- A candidatura e avaliação usam a linguagem visual da referência UX Lab, mas preservam as cinco rotas reais, sessão guest/OAuth opcional, server actions, banco de questões, cronômetro, rascunho e revisão do backend. Nenhum mock pode ser importado para produção.
- O servidor, bot, banco e Discord não mudam neste trabalho. Git em `Desenvolvimento`; promoção para `main` e deploy são gates distintos.

## Etapas e evidência

1. [x] Identificar fonte canônica, UX Lab mock, contratos de recrutamento e estados reais; preservar `.serena/` e PR #42 aberta.
2. [x] Implementar landing de telas navegáveis com hash/back-forward, foco, estados ativos, transições reduzíveis e adaptação mobile; revisar DESIGN/UX contract.
3. [x] Integrar estilo de identificação, requisitos, avaliação, revisão e confirmação ao fluxo real sem alterar ações persistentes. Capturas desktop/mobile e jornada real com backend isolado inspecionadas.
4. [x] Unidade 182/182, TypeScript, lint, build, E2E 31 aprovados (25 intencionalmente pulados), screenshots desktop/mobile, reflow, WCAG A/AA, teclado, CSP e orçamento de desempenho. Auditor global premium identificou 127 pendências preexistentes e fora do escopo (inclusive decisões de componentes nativos no avaliador); não foram tratadas como aprovação do projeto inteiro.
5. [x] Revisar diff e indícios de segredos; registrar e enviar o bloco validado em `Desenvolvimento`. Promoção para `main`, deploy e verificação de produção permanecem como gates externos dependentes de autorização explícita.

## Riscos e decisões

- O UX Lab mostra métricas, checklist, respostas e protocolo simulados; não usá-los como dados reais nem como critério de elegibilidade.
- Em viewport curta ou zoom elevado, permitir rolagem do conteúdo da tela ativa para não cortar controles; a navegação entre telas permanece sempre por botões.
- A passagem para `/recrutamento` abre a identificação real, não uma rota de demonstração; `/recrutamento/avaliacao` mantém os tipos de questão e temporização da API.
