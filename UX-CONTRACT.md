# CHOQUE UI Lab — Contrato de comportamento

- A sidebar agrupa capacidades por domínio: Público, Operação, Efetivo,
  Administração, Inteligência e Sistema.
- O mapa inicial mostra todas as capacidades mapeadas e permite filtrar por domínio.
- Cada card abre uma superfície de teste com fontes do sistema, ações mockadas e
  estados `loading`, `empty`, `error`, `success` e `permission` documentados.
- Feedback de ação aparece em uma região de status acessível; não são usados
  `alert`, `confirm` ou diálogos nativos do navegador.
- Navegação entre telas usa links reais e ações usam `button` semânticos.
- Integrações externas são representadas por fixtures locais e jamais executadas.
- O laboratório não substitui autorização, validação ou regra de negócio do sistema
  real; ele documenta e exercita a experiência de frontend.

