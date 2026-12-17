import { useSearchParams } from 'react-router'
import { BookOpen, Disc3, Feather, Film, Mic2, Search as SearchIcon, UserRound } from 'lucide-react'
import { Notice, Pagination, Resource } from './Resource.jsx'
import { Item } from './Cards.jsx'
import { categories, pageNumber } from './catalogue.js'

const icons = {
  movies: Film, people: UserRound, books: BookOpen, authors: Feather, soundtracks: Disc3, artists: Mic2,
}

export function SearchField({ value, placeholder, label }) {
  return <label className="field flex items-center gap-3 flex-1 focus-within:border-flare">
    <SearchIcon size={19} className="text-muted" />
    <input type="search" aria-label={label} name="q" defaultValue={value || ''}
      maxLength={80} placeholder={placeholder} className="w-full min-w-0 outline-none" />
  </label>
}

export default function Search() {
  const [params, change] = useSearchParams()
  const q = params.get('q')?.trim()
  const kind = Object.hasOwn(categories, params.get('kind')) ? params.get('kind') : ''
  function setSearch(term, category) {
    const next = new URLSearchParams()
    if (term) next.set('q', term)
    if (category) next.set('kind', category)
    change(next)
  }
  return <div className="wrap screen">
    <h1>Katalogda ara</h1>
    <form key={q} className="flex gap-3 mt-8 max-w-3xl" onSubmit={event => {
      event.preventDefault()
      setSearch(new FormData(event.currentTarget).get('q').trim(), kind)
    }}>
      <SearchField value={q} label="Arama terimi" placeholder="Film, kişi, kitap veya müzik…" />
      <button className="action">Ara</button>
    </form>
    <div className="choices my-7" role="group" aria-label="Sonuç türü">
      {[['', ['Tümü']], ...Object.entries(categories)].map(([key, [label]]) =>
        <button key={key} aria-pressed={kind === key} onClick={() => setSearch(q, key)}>{label}</button>)}
    </div>
    {q ? <Resource path="search" params={{ q, kind: kind || undefined, page: pageNumber(params), page_size: 12 }}>
      {data => <>
        <p className="hint mb-4 break-words" aria-live="polite">“{q}” için {data.total} sonuç</p>
        {data.items.length ? <div className="catalog-grid">{data.items.map(hit => {
          const [label, base] = categories[hit.kind]
          return <Item key={hit.kind + hit.id} to={base + hit.id}
            icon={icons[hit.kind]} title={hit.label} note={label} />
        })}</div> : <Notice title="Sonuç bulunamadı">
          <p className="hint">Farklı bir ad veya kategori dene.</p>
        </Notice>}
        <Pagination data={data} />
      </>}
    </Resource> : <p className="hint">Aramak istediğin eserin ya da kişinin adını gir.</p>}
  </div>
}
