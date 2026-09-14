# Contrato de experiência — superfícies públicas

## Contexto e fontes

- Candidatos e visitantes brasileiros usam a landing, a candidatura e o acompanhamento em desktop e celular; idioma `pt-BR`.
- Aparência e tokens: [DESIGN.md](DESIGN.md), com `web/src/app/globals.css` como fonte runtime. A referência visual UX Lab é uma simulação: imagens e composição podem ser aproveitadas, mas seus números, decisões e formulários não são fonte de dados.
- Autoria, privacidade e decisão: [ADR 008](docs/adr/008-recruitment-integrity-boundary.md) e [ADR 011](docs/adr/011-recruitment-discord-identity.md). O backend é a autoridade de campanha, elegibilidade, questões, temporização, estado e decisão.
- Este contrato cobre a experiência pública; não altera permissões administrativas, retenção ou operações financeiras.

## Navegação pública

| Ação | Resultado | Estado e foco |
|---|---|---|
| Botões Início/Sobre/Requisitos/Processo/Contato | Trocam a única tela de conteúdo ativo da landing, sem rolar até seções empilhadas. | `#sobre`, `#requisitos`, `#processo` e `#contato` são endereçáveis; voltar/avançar restauram a tela; foco vai ao título após troca. |
| Iniciar candidatura | Abre `/recrutamento`, a identificação real. | Nenhuma ficha é criada no clique: criação ocorre somente no envio validado do formulário. |
| Consultar candidatura | Abre `/minha-candidatura`. | A identidade de retomada é a sessão do servidor; não inferir login a partir de ID digitado. |

No desktop, cada tela deve caber preferencialmente no viewport, com navegação fixa visível. No telefone, zoom ou viewport baixo, a tela ativa pode rolar internamente para preservar todo conteúdo e ações; a troca de telas não depende de gesto de scroll. A barra de navegação horizontal no telefone é rolável e continua operável por teclado.

## Candidatura e avaliação

| Fluxo | Estado canônico | Falha e recuperação |
|---|---|---|
| Identificação | Formulário público envia a `startRecruitmentApplication`; sessão guest assinada ou Discord existente. | API indisponível bloqueia início sem mutação; mensagem com referência quando disponível. |
| Requisitos | Rota `/recrutamento/requisitos` lê campanha e ficha; dados da campanha determinam critérios. | Erro de leitura mantém rota recuperável; sem identidade volta ao início. |
| Avaliação | `/recrutamento/avaliacao` usa questões da API e `CandidateQuestion`; tipos, cronômetro e autosave permanecem no servidor. | Estado de salvamento/erro explícito, retry, resposta preservada quando possível, nenhum item demonstrativo. |
| Revisão e envio | `/recrutamento/revisao` mostra dados reais; confirmação específica antes de submeter. | Falha não presume envio; `/recrutamento/enviado` é mostrado somente após estado confirmado. |

O trilho `RecruitmentProgress` é o componente canônico de etapas. Campos e labels reais não devem ser substituídos por dados fictícios do UX Lab. Formulário de identificação conserva validação nativa até migração integral de validação, conforme DESIGN.md; não usar validação parcial inventada. Links e botões mantêm nomes acessíveis, foco visível e estados de carregamento. Animações de troca respeitam `prefers-reduced-motion`.

## Evidência

- Unidade: `web/src/app/page.test.tsx`, `web/src/app/recrutamento/page.test.tsx`, `web/src/components/candidate-question.test.tsx`.
- Navegação e responsive: `web/e2e/landing-navigation.spec.ts`, `web/e2e/phase58-visual.spec.ts`.
- Jornada real contra backend local isolado: `web/e2e/recruitment.spec.ts`.
- Não publicar o UX Lab mock nem transferir sua lógica para a produção.
