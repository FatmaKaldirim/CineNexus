const endpoint = /^(?:search|(?:movies|people|actors|directors|authors|books|soundtracks|artists|releases)(?:\/[A-Za-z0-9]+)?)$/

function failure(status) {
  return Object.assign(new Error('Katalog isteği tamamlanamadı.'), { status })
}

export async function readCatalogue(path, params, signal) {
  if (!endpoint.test(path)) throw failure(422)
  const filter = new URLSearchParams(params || {})
  const url = '/api/v1/' + path + (filter.size ? '?' + filter : '')
  const timeout = AbortSignal.timeout(12000)
  const response = await fetch(url, {
    signal: signal ? AbortSignal.any([signal, timeout]) : timeout,
    headers: { Accept: 'application/json' },
    credentials: 'omit',
    redirect: 'error',
  })
  if (!response.ok) throw failure(response.status)
  if (!response.headers.get('content-type')?.includes('application/json')) throw failure(502)
  const data = await response.json()
  if (path.includes('/') ? !data?.id : !Array.isArray(data?.items)) throw failure(502)
  return data
}
