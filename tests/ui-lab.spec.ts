import { expect, test } from '@playwright/test'

async function settle(page: import('@playwright/test').Page) {
  await page.addStyleTag({ content: '* { animation: none !important; transition: none !important; }' })
  await page.evaluate(async () => { await document.fonts?.ready; await Promise.all([...document.images].map((image) => image.complete ? Promise.resolve() : new Promise<void>((resolve) => { image.addEventListener('load', () => resolve(), { once: true }); image.addEventListener('error', () => resolve(), { once: true }) }))) })
}

test('rotas do prompt carregam superfícies distintas', async ({ page }) => {
  const routes: Array<[string, RegExp]> = [
    ['/landing', /Landing Page/i], ['/recrutamento', /Processo de recrutamento/i],
    ['/avaliacao', /Avaliação/i], ['/recrutamento/enviado', /Candidatura enviada/i],
    ['/admin', /Visão geral/i], ['/admin/analytics', /Visão geral/i],
    ['/admin/system-map', /System Map/i], ['/system-map', /System Map/i],
  ]
  for (const [route, heading] of routes) {
    await page.goto(route)
    await settle(page)
    const headingLocator = ['/landing', '/recrutamento', '/avaliacao', '/recrutamento/enviado'].includes(route)
      ? page.locator('.reference-toolbar strong').filter({ hasText: heading }).first()
      : page.getByRole('heading', { name: heading }).first()
    await expect(headingLocator).toBeVisible()
    await expect(page).toHaveTitle(/CHOQUE UI Lab/)
  }
})

test('navegação pública percorre todos os destinos', async ({ page }) => {
  await page.goto('/landing')
  for (const [label, destination] of [['SOBRE', '/sobre'], ['REQUISITOS', '/requisitos'], ['PROCESSO', '/processo'], ['CONTATO', '/contato'], ['ENTRAR', '/login']] as const) {
    await page.goto('/landing')
    await page.locator('.landing-nav').getByRole('link', { name: label }).click()
    await expect(page).toHaveURL(new RegExp(`${destination}$`))
  }
  await page.goto('/landing')
  await page.getByRole('link', { name: /INICIAR CANDIDATURA/i }).click()
  await expect(page).toHaveURL(/\/recrutamento$/)
})

test('recrutamento possui validação, rascunho e avanço de etapas', async ({ page }) => {
  await page.goto('/recrutamento')
  await page.getByRole('button', { name: 'PRÓXIMA ETAPA' }).click()
  await expect(page.getByRole('status')).toContainText(/Revise os campos/i)
  await page.getByLabel('Nome Completo').fill('Marina Oliveira')
  await page.getByLabel('Data de Nascimento').fill('25/05/2000')
  await page.getByLabel('Discord ID').fill('marina#0142')
  await page.getByLabel('E-mail').fill('marina@example.com')
  await page.getByRole('button', { name: /SALVAR RASCUNHO/i }).click()
  await expect(page.locator('.draft-status')).toContainText('Rascunho salvo')
  await page.getByRole('button', { name: 'PRÓXIMA ETAPA' }).click()
  await expect(page.getByRole('heading', { name: 'REQUISITOS' })).toBeVisible()
  await expect(page.locator('.requirement-row')).toHaveCount(3)
})

test('avaliação altera questão, progresso e encerra a sessão', async ({ page }) => {
  await page.goto('/avaliacao')
  await expect(page.getByText('12').first()).toBeVisible()
  await page.getByRole('button', { name: /^A / }).click()
  await page.getByRole('button', { name: /Próxima/i }).click()
  await expect(page.getByText('13').first()).toBeVisible()
  await page.getByRole('button', { name: /Anterior/i }).click()
  await expect(page.getByText('12').first()).toBeVisible()
  await page.keyboard.press('r')
  await expect(page.locator('.reference-overlay')).toBeVisible()
  await page.keyboard.press('r')
  await expect(page.locator('.reference-overlay')).toHaveCount(0)
})

test('workspace genérico exerce busca, estados e confirmação mock', async ({ page }) => {
  await page.goto('/lab/discipline')
  await page.getByRole('button', { name: 'Registrar ocorrência' }).first().click()
  await expect(page.getByRole('dialog')).toBeVisible()
  await page.getByRole('dialog').getByRole('button', { name: /Confirmar simulação/i }).click()
  await expect(page.getByRole('status')).toContainText(/Registrar ocorrência/i)
  await page.getByRole('button', { name: 'Testar erro' }).click()
  await expect(page.getByText('Não foi possível atualizar')).toBeVisible()
  await page.getByRole('button', { name: 'Tentar novamente' }).click()
  await expect(page.getByText('Atualizando superfície')).toBeVisible()
  await page.getByLabel('Buscar nesta superfície').fill('sem correspondência')
  await expect(page.getByText(/Nenhum resultado para/i)).toBeVisible()
  await page.getByRole('button', { name: 'Limpar busca' }).click()
  await expect(page.getByRole('button', { name: 'DSP-077', exact: true })).toBeVisible()
})

test('analytics e system map têm drill-down interativo', async ({ page }) => {
  await page.goto('/admin/analytics')
  await page.getByRole('button', { name: /Abrir detalhes de HORAS TOTAIS/i }).click()
  await expect(page.getByRole('dialog')).toBeVisible()
  await page.getByRole('button', { name: 'Fechar painel de detalhes' }).click()
  await page.locator('.admin-period-select select').selectOption('7d')
  await page.getByRole('button', { name: 'COMPARAR' }).click()
  await expect(page.getByText(/período anterior incluído/i)).toBeVisible()
  await page.goto('/admin/system-map')
  await page.locator('.system-node').first().click()
  await expect(page.locator('.system-node-detail .eyebrow')).toContainText('NÓ SELECIONADO')
  await page.getByRole('button', { name: 'DRILL DOWN' }).click()
  await expect(page.getByRole('dialog')).toBeVisible()
})

test('sidebar mobile abre sem ocupar o fluxo nem criar overflow', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 })
  await page.goto('/')
  await expect(page.locator('.sidebar-backdrop')).toHaveCount(0)
  await page.getByRole('button', { name: 'Abrir menu' }).click()
  await expect(page.locator('.sidebar-backdrop')).toBeVisible()
  await page.locator('.sidebar-backdrop').dispatchEvent('click')
  await expect(page.locator('.sidebar-backdrop')).toHaveCount(0)
  const widths = await page.evaluate(() => ({ viewport: window.innerWidth, document: document.documentElement.scrollWidth }))
  expect(widths.document).toBe(widths.viewport)
})
