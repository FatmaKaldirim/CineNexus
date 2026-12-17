import { SearchField } from './Search.jsx'
import { Link, useSearchParams } from 'react-router'
import { Notice, Pagination, Resource } from './Resource.jsx'
import { pageNumber } from './catalogue.js'

export default function Collection({ title, groups, active, children, empty }) {
  const [params, change] = useSearchParams()
  const current = groups[active]
  if (!current) return <Notice title="Bölüm bulunamadı" />
  const query = { page: pageNumber(params), page_size: 12 }
  const q = params.get('q')?.trim()
  if (q) query.q = q
  return <div className="wrap screen">
    <h1>{title}</h1>
    <nav className="choices my-7" aria-label={title + ' bölümleri'}>
      {Object.entries(groups).map(([key, group]) => (
        <Link key={key} to={group.to} aria-current={key === active ? 'page' : undefined}>
          {group.label}
        </Link>
      ))}
    </nav>
    <form className="flex gap-3 mb-7 max-w-2xl" key={active + q} onSubmit={event => {
      event.preventDefault()
      const term = new FormData(event.currentTarget).get('q').trim()
      change(term ? { q: term } : {})
    }}>
      <SearchField label={current.label + ' içinde ara'} placeholder="Adla ara…" value={q} />
      <button className="quiet">Ara</button>
    </form>
    <Resource path={current.path} params={query}>
      {data => <>
        {data.items.length ? <div className="catalog-grid">{data.items.map(children)}</div> :
          <Notice title={q ? 'Eşleşen kayıt bulunamadı' : empty || 'Bu bölümde henüz kayıt yok'}>
            <Link to={q ? current.to : '/filmler'} className="text-link">
              {q ? 'Aramayı temizle' : 'Filmleri keşfet'}
            </Link>
          </Notice>}
        <Pagination data={data} />
      </>}
    </Resource>
  </div>
}
