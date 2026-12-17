const messages = {
  401: 'Kullanıcı adı, e-posta veya parola hatalı.',
  403: 'Bu işlem için yetkin yok.',
  409: 'Bu kullanıcı adı veya e-posta zaten kullanılıyor.',
  422: 'Alanları kontrol et. Kullanıcı adın harf veya rakamla başlamalı.',
  429: 'Çok fazla deneme yaptın. Bir dakika sonra tekrar dene.',
}

export async function accountRequest(path, method = 'GET', body) {
  try {
    const request = {
      method, credentials: 'same-origin', redirect: 'error', cache: 'no-store',
      signal: AbortSignal.timeout(12000),
    }
    if (method !== 'GET') {
      request.headers = { 'Content-Type': 'application/json', 'X-CineNexus': 'web' }
      request.body = JSON.stringify(body ?? {})
    }
    const response = await fetch('/api/v1/auth/' + path, request)
    if (!response.ok) throw Object.assign(new Error(), { status: response.status })
    return response.status === 204 ? null : await response.json()
  } catch (error) {
    const message = messages[error.status] || 'Üyelik hizmetine ulaşılamadı. Lütfen yeniden dene.'
    throw Object.assign(new Error(message), { status: error.status })
  }
}
