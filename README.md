# CHOQUE UI Lab

Frontend independente para validar a experiência visual e os fluxos de produto da
CHOQUE antes de qualquer integração com o sistema principal. O laboratório é
100% local: fixtures, transições, estados e confirmações são simulados em React.

## Executar

```bash
npm install
npm run dev
npm run build
npm run test:e2e
```

## Rotas principais

- `/` — mapa navegável das 46 capacidades descobertas no checkout real;
- `/landing` — landing visual e navegação pública;
- `/recrutamento`, `/avaliacao`, `/recrutamento/enviado` — jornada completa de candidatura;
- `/admin`, `/admin/analytics` — analytics com período, comparação, gráfico, donut e drill-down;
- `/admin/system-map` — grafo de serviços, telemetria, filtros e auto-rotate;
- `/lab/:slug` — superfície especializada para cada capacidade mapeada.

Cada módulo possui assinatura própria. Operação usa roster, mapa, timeline e
calendário; efetivo usa diretório, perfil, matriz, ladder e catálogo; administração
usa kanban, drawers, disciplina e ledger; inteligência usa gráficos e timelines;
sistema usa formulários, postura de segurança, jobs, integridade e recuperação.

## Fronteira mock → real

`src/data/functionMap.ts` documenta a origem de cada superfície. Componentes
consomem apenas fixtures locais e callbacks de notificação; não há OAuth, Discord,
API, banco, fila, pagamentos ou persistência. Para migrar ao site principal, a
camada de dados pode ser substituída por adapters sem alterar os contratos visuais
e de navegação.

## Revisão visual

Nas telas de referência, o toolbar oferece Reference Mode (25/50/75/100%), grid,
outlines e spacing. Atalhos: `R` referência, `G` grid, `O` outlines, `P` spacing e
`D` ocultar/mostrar ferramentas. O Playwright captura renders em
`screenshots/renders/` quando o teste visual é executado.
