// Run only through the Python fixture that owns and removes this test account.
import { randomBytes } from 'node:crypto'
import { chromium, expect } from '@playwright/test'

const username = process.argv[2]
if (process.env.CINENEXUS_ACCOUNTS_TEST !== '1' || !/^cncheck_[a-f0-9]{20}$/.test(username)) {
  throw new Error('Run the opt-in accounts_local fixture.')
}
const password = randomBytes(30).toString('base64url')
const email = username + '@example.org'
const origin = 'http://127.0.0.1:5173'
const browser = await chromium.launch({ channel: 'chrome' })
let step = 0
try {
  const ctx = await browser.newContext({ baseURL: origin, serviceWorkers: 'block' })
  await ctx.route('**/*', route => {
    const url = new URL(route.request().url())
    return url.origin === origin ? route.continue() : route.abort()
  })
  const page = await ctx.newPage()
  page.setDefaultTimeout(5500)
  const field = label => page.getByLabel(label, { exact: true })
  const button = name => page.getByRole('button', { name, exact: true })
  const title = name => page.getByRole('heading', { name, exact: true })
  step = 1
  await page.goto('/profil')
  await expect(title('Giriş yap')).toBeVisible()
  await page.getByRole('link', { name: 'Hesap oluştur' }).click()
  step = 2
  await field('Kullanıcı adı').fill(username)
  await field('E-posta').fill(email)
  await field('Parola').fill(password)
  await button('Hesap oluştur').click()
  await expect(page.getByText(/Hesabın oluşturuldu/)).toBeVisible()
  step = 3
  await field('Kullanıcı adı veya e-posta').fill(email.toUpperCase())
  await field('Parola').fill(password)
  await button('Giriş yap').click()
  await expect(title('Profilim')).toBeVisible()
  const cookies = await ctx.cookies()
  if (!cookies.some(c => c.httpOnly && c.sameSite === 'Strict' && c.path === '/api/v1/')) {
    throw new Error('Missing protected cookie.')
  }
  step = 4
  await page.reload()
  await expect(title('Profilim')).toBeVisible()
  const denied = await ctx.request.get('/api/v1/auth/admin/summary')
  if (denied.status() !== 403) throw new Error('Incorrect role check.')
  await page.setViewportSize({ width: 375, height: 812 })
  await button('Düzenle').click()
  await field('Görünen ad').fill('Deniz')
  await field('Biyografi').fill('Örnek sinema notu.')
  await button('Kaydet').click()
  await expect(title('Deniz')).toBeVisible()
  step = 5
  await page.reload()
  await expect(page.getByText('Örnek sinema notu.')).toBeVisible()
  const peer = await ctx.newPage()
  await peer.goto('/profil')
  await expect(peer.getByRole('heading', { name: 'Deniz' })).toBeVisible()
  step = 6
  await button('Çıkış yap').click()
  await expect(title('Giriş yap')).toBeVisible()
  await expect(peer.getByRole('heading', { name: 'Giriş yap' })).toBeVisible()
  const owner = await ctx.request.get('/api/v1/auth/me')
  if (owner.status() !== 401) throw new Error('Session not revoked.')
  step = 7
  await field('Kullanıcı adı veya e-posta').fill(username)
  await field('Parola').fill(password)
  await button('Giriş yap').click()
  await expect(title('Deniz')).toBeVisible()
  await button('Çıkış yap').click()
  await expect(title('Giriş yap')).toBeVisible()
} catch {
  // Never emit Playwright request details, form values, cookies or response bodies.
  process.stdout.write(String(step))
  process.exitCode = 1
} finally {
  await browser.close()
}
