# ExecPlan — Banco difícil de recrutamento

## Objetivo

Substituir o formulário curto de recrutamento por um banco canônico de 40 questões
baseadas na Wiki oficial do BGR, sorteando 30 por nova candidatura. A avaliação deve
ser difícil, rastreável e justa: alternativas embaralhadas por candidatura, respostas
esperadas e critérios de correção mantidos somente no servidor, e perguntas discursivas
com resposta substancial.

## Escopo

- `choque/recruitment_question_bank.py`: banco revisionado, fontes, grupos, pesos,
  critérios, respostas esperadas e questões eliminatórias.
- `choque/recruitment.py`: revisão 4, persistência dos metadados e snapshot com
  alternativas embaralhadas.
- `tests/test_recruitment.py` e `tests/test_recruitment_question_bank.py`: distribuição,
  imutabilidade de candidaturas antigas, tamanho, rastreabilidade e embaralhamento.

## Contrato de dados

- Banco canônico: 40 questões ativas.
- Nova candidatura: 30 questões, conforme quotas por grupo.
- Candidatura já iniciada: mantém o snapshot original e não é reescrita pela revisão 4.
- `expected_answer` e `evaluation_criteria` nunca entram no payload público do candidato.
- Todas as questões desta revisão são `HARD`, `STRICT`, temporizadas e sem voltar.

## Fontes normativas

- Regras básicas: https://wiki.brasilgamingrealista.com/regras/basicas
- Regras do Discord: https://wiki.brasilgamingrealista.com/regras/dc-forum
- Regras específicas/organizações: https://wiki.brasilgamingrealista.com/regras/organizacoes
- Punições e responsabilidade: https://wiki.brasilgamingrealista.com/regras/punicoes

## Gate de conclusão

1. Testes focados e suíte completa verdes.
2. Ruff, compilação, `main.py --check`, scanner de segredos e `git diff --check` verdes.
3. Commit e push apenas no repositório privado de desenvolvimento.
4. Sem deploy na Discloud até autorização explícita e smoke real aprovado.
