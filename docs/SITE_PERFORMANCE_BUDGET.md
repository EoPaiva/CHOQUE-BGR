# Orçamento de performance do portal CHOQUE

## Objetivo

Este orçamento impede regressões mensuráveis nas superfícies públicas antes da introdução de
gráficos, visualizações 3D ou novas rotinas de atualização em segundo plano. Ele é um gate local de
laboratório e não substitui telemetria real por percentil depois de um rollout autorizado.

## Escopo automatizado

O teste `web/e2e/public-performance.spec.ts` abre `/login`, `/recrutamento` e `/access-denied` em
contextos Chromium novos contra um build de produção local. Cada rota precisa respeitar:

| Métrica | Limite | Como é aferida |
| --- | ---: | --- |
| LCP | `<= 2.500 ms` | `PerformanceObserver`, depois de fonte e rede estabilizarem |
| CLS | `<= 0,10` | soma de `layout-shift` sem entrada recente do usuário |
| JavaScript inicial codificado | `<= 250 KiB` | soma de `encodedBodySize` dos scripts da navegação |
| Transferência inicial codificada | `<= 750 KiB` | documento mais todos os sub-recursos carregados |
| Sub-recursos iniciais | `<= 32` | entradas de `PerformanceResourceTiming` |
| Polling público | `0` | nenhuma requisição `fetch`/`xhr` nos `5,5 s` após `networkidle` |

Os limites de LCP e CLS correspondem à faixa considerada boa nos Core Web Vitals. Os limites de
bytes, recursos e polling são contratos internos deliberadamente acima da medição atual para
absorver variação pequena sem permitir crescimento silencioso. O gate usa tamanhos codificados,
portanto não mede custo de parse/execução de JavaScript; charts e 3D exigirão medição adicional de
main thread e GPU antes de serem habilitados.

Referências: [Largest Contentful Paint](https://web.dev/articles/lcp),
[limiares dos Core Web Vitals](https://web.dev/articles/defining-core-web-vitals-thresholds) e
[análise de bundles do Next.js](https://nextjs.org/docs/pages/guides/package-bundling).

## Baseline local de 2026-09-13

| Rota | LCP | CLS | JS inicial | Transferência inicial | Sub-recursos |
| --- | ---: | ---: | ---: | ---: | ---: |
| `/login` | `112 ms` | `0` | `147.668 B` | `~285 KB` | `20` |
| `/recrutamento` | `192 ms` | `0` | `146.326 B` | `~314 KB` | `24` |
| `/access-denied` | `144 ms` | `0` | `141.436 B` | `~276 KB` | `20` |

Durante a criação do gate, `/recrutamento` transferia aproximadamente `2,40 MB`. O skeleton estava
carregando o PNG original de `2,10 MB` diretamente por CSS. A marca do skeleton passou a usar o
otimizador interno `/_next/image`, sem componente cliente, preservando o mesmo arquivo e aparência e
reduzindo a medição para aproximadamente `314 KB` incluindo o documento HTML.

## Critério para gráficos e 3D

Nenhuma visualização pesada entra apenas porque cabe no limite restante. Cada corte deve provar:

1. carregamento sob demanda e ausência no JavaScript inicial das rotas que não usam a visualização;
2. paridade funcional 2D e fallback quando WebGL/GPU ou reduced motion impedirem a experiência;
3. manutenção dos limites públicos acima;
4. orçamento específico de main thread, memória e GPU registrado antes do rollout;
5. medição de campo em p75 para mobile e desktop depois de autorização de produção.
