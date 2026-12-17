import { test, expect } from '@playwright/test'

const movie = { id: '11', title: 'Deneme filmi', genres: ['Dram'], production_countries: [] }
const person = { id: '22', name: 'Örnek oyuncu' }
const role = { role: 'cast', character: 'Ada', person }
const paged = items => ({ items, total: items.length, page: 1, pages: 1 })
const fixtures = {
  movies: paged([movie]),
  'movies/11': { ...movie, credits: [role], books: [], music: [], ratings: { imdb_rating: 0 } },
  actors: paged([person]),
  'actors/22': { ...person, credits: [{ ...role, movie }, { ...role, character: 'Ece', movie }] },
  'soundtracks/88': { title: 'Albüm', id: '88', movies: [movie], releases: [{ id: '89', title: 'Baskı' }] },
  'releases/89': { title: 'Baskı', id: '89', tracks: [
    { sequence: 1, track_number: 2, disc_number: 1, recording: { title: 'Parça', duration_ms: 125900 } },
  ] },
}

test.beforeEach(async ({ page }) => {
  await page.route('**/*', route => {
    const url = new URL(route.request().url())
    if (url.origin !== 'http://127.0.0.1:4173') return route.abort()
    if (!url.pathname.startsWith('/api/')) return route.continue()
    const path = url.pathname.slice('/api/v1/'.length)
    if (path === 'auth/session') return route.fulfill({ body: 'null', contentType: 'application/json' })
    const data = fixtures[path]
    return data ? route.fulfill({ json: data }) : route.fulfill({ status: 404, json: {} })
  })
})

test('oyuncu ve çoklu karakterler, eksik alanlar, sıfır puan', async ({ page }) => {
  await page.goto('/kisiler/oyuncular')
  await page.getByText(person.name).click()
  await expect(page.locator('.movie-card')).toHaveCount(2)
  await expect(page.getByText('Ece')).toBeVisible()
  await page.getByText('Ada', { exact: true }).click()
  await expect(page.getByText(/IMDb 0\/10/)).toBeVisible()
  await expect(page.getByText('Bu bölümde henüz kayıt yok.')).toHaveCount(2)
  await expect(page.locator('.hero-art')).toHaveCount(0)
  await page.getByText(person.name).click()
  await expect(page.getByRole('heading', { name: person.name })).toBeVisible()
})

test('albüm baskısındaki sıra ve süre', async ({ page }) => {
  await page.goto('/muzikler/88')
  await page.getByRole('link', { name: 'Baskı' }).click()
  await expect(page.locator('li')).toContainText('1.2')
  await expect(page.locator('li')).toContainText('2:05')
})

test('kesinti, yeniden deneme ve güvenli hata mesajı', async ({ page }) => {
  await page.route('**/api/v1/movies*', route =>
    route.fulfill({ status: 503, body: 'private' }), { times: 1 })
  await page.goto('/filmler')
  await expect(page.getByText('Kataloğa ulaşılamadı')).toBeVisible()
  await expect(page.locator('body')).not.toContainText('private')
  await page.getByRole('button', { name: 'Yeniden dene' }).click()
  await expect(page.getByText(movie.title)).toBeVisible()
  await page.goto('/filmler/777')
  await expect(page.getByText('Kayıt bulunamadı')).toBeVisible()
  await page.goto('/eksik')
  await expect(page.getByText('Sayfa bulunamadı')).toBeVisible()
})

test('filtreli sayfalamayı ve tarayıcı geçmişini korur', async ({ page }) => {
  await page.route('**/api/v1/movies*', route => {
    const query = new URL(route.request().url()).searchParams
    const current = Number(query.get('page'))
    const title = (query.get('q') || 'Film') + ' ' + current
    return route.fulfill({ json: {
      items: [{ ...movie, title }], page: current, pages: 2, total: 13, has_next: current < 2,
    } })
  })
  await page.goto('/filmler')
  await page.getByLabel('Film adı', { exact: true }).fill('İçerik')
  await page.getByRole('button', { name: 'Uygula' }).click()
  await page.getByRole('button', { name: 'Sonraki sayfa' }).click()
  await page.getByText('İçerik 2').click()
  await expect(page.locator('h1')).toHaveText(movie.title)
  await page.goBack()
  await expect(page.getByText('İçerik 2')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Sonraki sayfa' })).toBeDisabled()
  await page.getByRole('button', { name: 'Önceki sayfa' }).click()
  await expect(page.getByText('İçerik 1')).toBeVisible()
})

test('boş sonuç ve geçersiz yıl aralığı', async ({ page }) => {
  await page.route('**/api/v1/movies*', route => route.fulfill({ json: paged([]) }))
  await page.goto('/filmler')
  await expect(page.getByText('Bu seçimde film bulunamadı')).toBeVisible()
  await page.getByRole('button', { name: 'Filtreler', exact: true }).click()
  await page.getByLabel('Başlangıç yılı').fill('2000')
  await page.getByLabel('Bitiş yılı').fill('1995')
  await page.getByText('Uygula').click()
  await expect(page.getByRole('alert')).toContainText('Başlangıç yılı')
  await page.getByText('Filtreleri temizle').click()
  await expect(page.getByRole('alert')).toHaveCount(0)
})

test('uzun başlık, bilinmeyen görsel ve mobil taşma', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 720 })
  await page.route('**/api/v1/movies*', route =>
    route.fulfill({ json: paged([{ ...movie, title: 'Sinemasever'.repeat(12) }]) }))
  await page.goto('/filmler')
  await expect(page.locator('.movie-card')).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(320)
  expect(await page.locator('.movie-card').evaluate(el => el.scrollHeight <= el.clientHeight + 1)).toBe(true)
})

const testProfile = {
  username: 'sinema', email: 'sample@example.org', display_name: 'Örnek Üye',
  bio: '', role: 'user', created_at: '2026-12-17T12:00:00Z',
  preferred_language: 'tr', preferred_region: 'TR',
}

async function mockSession(page, role = 'user', seconds = 3600) {
  await page.route('**/api/v1/auth/session', route => route.fulfill({ json: {
    user: { ...testProfile, role }, expires_at: new Date(Date.now() + seconds * 1000).toISOString(),
  } }))
}

test('ziyaretçi profilden girişe yönlendirilir ve kayıt ekranına geçebilir', async ({ page }) => {
  await page.goto('/profil')
  await expect(page.locator('h1')).toHaveText('Giriş yap')
  await page.getByRole('link', { name: 'Hesap oluştur' }).click()
  await expect(page.locator('h1')).toHaveText('Hesap oluştur')
  const input = page.locator('input[name=password]')
  await expect(input).toHaveAttribute('minlength', '15')
  await page.getByRole('button', { name: 'Parolayı göster' }).click()
  await expect(input).toHaveAttribute('type', 'text')
  await page.getByRole('button', { name: 'Parolayı gizle' }).click()
  await expect(input).toHaveAttribute('type', 'password')
})

test('yönetici özeti role bağlıdır ve kullanıcı verisi barındırmaz', async ({ page }) => {
  await mockSession(page, 'admin')
  await page.route('**/api/v1/auth/admin/summary', route => route.fulfill({ json: { total: 5, active: 4 } }))
  await page.goto('/profil')
  await expect(page.getByText('Toplam 5 üye · 4 etkin hesap')).toBeVisible()
  await mockSession(page, 'user')
  await page.reload()
  await expect(page.locator('h1')).toHaveText(testProfile.display_name)
  await expect(page.getByText('Üyelik özeti')).toHaveCount(0)
})

test('süre dolduğunda açık profil kapanır', async ({ page }) => {
  await page.clock.install()
  await mockSession(page, 'user', 60)
  await page.goto('/profil')
  await expect(page.locator('h1')).toHaveText(testProfile.display_name)
  await page.clock.fastForward(61000)
  await expect(page.locator('h1')).toHaveText('Giriş yap')
})

test('dar ekranda profil düzenleme, iptal ve başarısız çıkış', async ({ page }) => {
  await mockSession(page)
  await page.route('**/api/v1/auth/logout', route => route.fulfill({ status: 503 }))
  await page.setViewportSize({ width: 320, height: 720 })
  await page.goto('/profil')
  await page.getByRole('button', { name: 'Düzenle' }).click()
  await page.getByLabel('Görünen ad').fill('Değişiklik')
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(320)
  await page.getByRole('button', { name: 'Vazgeç' }).click()
  await expect(page.locator('h1')).toHaveText(testProfile.display_name)
  await page.getByRole('button', { name: 'Çıkış yap' }).click()
  await expect(page.getByRole('alert')).toContainText('Oturum kapatılamadı')
  await expect(page.locator('h1')).toHaveText(testProfile.display_name)
})
