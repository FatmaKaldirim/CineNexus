import { createContext, useContext, useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { ChevronLeft, ChevronRight, RefreshCw, SearchX } from 'lucide-react'

export const Catalogue = createContext(null)

export function Notice({ title, children }) {
  return (
    <div className="py-16 px-5 text-center flex flex-col items-center gap-4" role="status">
      <SearchX size={32} className="text-muted" />
      <h2>{title}</h2>
      {children}
    </div>
  )
}

export function Resource({ path, params, children, fallback }) {
  const request = useContext(Catalogue)
  const key = JSON.stringify([path, params])
  const [attempt, setAttempt] = useState(0)
  const [result, setResult] = useState(null)

  useEffect(() => {
    if (!request) return
    const controller = new AbortController()
    request(...JSON.parse(key), controller.signal).then(
      data => {
        if (!controller.signal.aborted) setResult({ key, data })
      },
      error => {
        if (!controller.signal.aborted) setResult({ key, error })
      },
    )
    return () => controller.abort()
  }, [request, key, attempt])

  if (result?.key !== key) {
    return fallback ?? <div role="status" className="loader">Yükleniyor…</div>
  }
  if (result.error) {
    const status = result.error.status
    if (status === 404 || status === 422) {
      return <Notice title={status === 404 ? 'Kayıt bulunamadı' : 'İstek geçersiz'}>
        <Link to="/filmler" className="text-link">Film keşfine dön</Link>
      </Notice>
    }
    return <Notice title="Kataloğa ulaşılamadı">
      <p className="hint">Bağlantıyı kontrol edip yeniden deneyebilirsin.</p>
      <button className="quiet" onClick={() => {
        setResult(null)
        setAttempt(n => n + 1)
      }}><RefreshCw size={16} /> Yeniden dene</button>
    </Notice>
  }
  return children(result.data)
}

export function Pagination({ data }) {
  const [params, setParams] = useSearchParams()
  if (data.pages <= 1 && data.page <= 1) return null
  function go(number) {
    const next = new URLSearchParams(params)
    if (number === 1) next.delete('page')
    else next.set('page', number)
    setParams(next)
  }
  return <nav className="flex gap-5 items-center justify-center mt-10" aria-label="Sayfalar">
    <button className="round" aria-label="Önceki sayfa" disabled={data.page <= 1}
      onClick={() => go(Math.max(1, Math.min(data.pages, data.page - 1)))}><ChevronLeft /></button>
    <span className="hint">{data.page} / {data.pages}</span>
    <button className="round" aria-label="Sonraki sayfa" disabled={!data.has_next || data.page >= 10000}
      onClick={() => go(data.page + 1)}><ChevronRight /></button>
  </nav>
}

export function Truncated({ item }) {
  return item.truncated ? <p className="hint mt-8">Her bölümde ilk 100 bağlantı gösteriliyor.</p> : null
}
