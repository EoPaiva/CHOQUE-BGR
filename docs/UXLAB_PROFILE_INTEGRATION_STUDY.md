# Perfil UXLAB — identidade e dossiê factuais

## Fontes canônicas

A identidade, patente, funções e acesso vêm de `/v1/me`. Atividade, patrulhas, qualificações,
medidas disciplinares e movimentações vêm do dossiê do próprio membro em `/v1/members/{discord_id}`.
Não existe fixture no runtime real.

## Avatar

O avatar é obtido da sessão OAuth Discord atual e só é utilizado quando o ID da sessão coincide com
o ID retornado pelo contexto funcional. A otimização de imagem aceita somente os caminhos de avatar
do CDN oficial. Se a sessão não trouxer imagem, a interface usa um ícone neutro.

## Composição

O perfil separa identidade militar, funções, acesso, indicadores de atividade, cursos, histórico
disciplinar e linha funcional. Todas as informações são somente leitura nesta superfície.

## Evidência local

- dois testes Web, incluindo correspondência do avatar e histórico disciplinar;
- cinco viewports E2E, incluindo escala equivalente a 125%;
- baselines desktop/mobile atualizados e comparados novamente;
- ESLint, typecheck e build aprovados.

Este corte permanece em `Desenvolvimento`. Não houve promoção para `main` nem publicação.
