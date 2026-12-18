import { useEffect, useState } from 'react'
import { SlidersHorizontal } from 'lucide-react'
import { Resource } from './Resource.jsx'
import { SearchField } from './Search.jsx'
import { movieFilters, selection, yearError } from './catalogue.js'

function PersonPicker({ label, path, name, value }) {
  const [text, setText] = useState('')
  const [term, setTerm] = useState('')
  const [selected, setSelected] = useState(value || '')
  useEffect(() => {
    const timer = setTimeout(() => setTerm(text.trim()), 350)
    return () => clearTimeout(timer)
  }, [text])
  return <div>
    <label>{label} ara
      <input className="field" type="search" maxLength={80} placeholder="Adını yaz…"
        value={text} onChange={e => { setText(e.target.value); setSelected('') }} />
    </label>
    <input type="hidden" name={name} value={selected} />
    <Resource path={path} params={{ page_size: 100, q: term || undefined }}>
      {data => <div>
        <select aria-label={label} className="field" value={selected}
          onChange={e => setSelected(e.target.value)} disabled={!data.total && !selected}>
          <option value="">{data.total ? 'Tümü' : 'Kayıt yok'}</option>
          {selected && !data.items.some(p => p.id === selected) &&
            <option value={selected}>Seçili kişi</option>}
          {data.items.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}
        </select>
        {data.has_next && <small>İlk 100 sonuç gösteriliyor. Adla daraltabilirsin.</small>}
      </div>}
    </Resource>
  </div>
}

export default function Filters({ query, change }) {
  const [open, setOpen] = useState(movieFilters.slice(1, -2).some(key => query[key]))
  // Keep loaded pickers mounted when the panel is collapsed before submitting.
  const [loadPeople, setLoadPeople] = useState(open)
  const [error, setError] = useState(yearError(query))
  function submit(event) {
    event.preventDefault()
    const next = selection(new FormData(event.currentTarget), movieFilters)
    const issue = yearError(next)
    setError(issue)
    if (issue) return
    change(next)
  }
  return <form onSubmit={submit} className="filters mt-8">
    <div className="filter-bar">
      <SearchField label="Film adı" placeholder="Film adı ara…" value={query.q} />
      <select aria-label="Sıralama ölçütü" className="field" name="sort" defaultValue={query.sort}>
        <option value="imdb_vote_count">IMDb oy sayısı</option>
        <option value="title">Film adı</option>
        <option value="release_year">Vizyon yılı</option>
        <option value="runtime_minutes">Süre</option>
        <option value="imdb_rating">IMDb puanı</option>
        <option value="tmdb_rating">TMDb puanı</option>
      </select>
      <select aria-label="Sıralama yönü" className="field" name="order" defaultValue={query.order}>
        <option value="asc">Artan</option><option value="desc">Azalan</option>
      </select>
      <button type="button" className="quiet" aria-controls="options" aria-expanded={open}
        onClick={() => {
          setLoadPeople(true)
          setOpen(v => !v)
        }}><SlidersHorizontal size={17} />Filtreler</button>
      <button className="action">Uygula</button>
    </div>
    <div className="more-filters" id="options" hidden={!open} onInvalid={() => setOpen(true)}>
      <label>Tür<input className="field" name="genre" defaultValue={query.genre} placeholder="Drama" maxLength={80} /></label>
      <label>Başlangıç yılı<input className="field" name="min_year" type="number" min="1" max="9999" defaultValue={query.min_year} /></label>
      <label>Bitiş yılı<input className="field" name="max_year" type="number" min="1" max="9999" defaultValue={query.max_year} /></label>
      <label>En düşük IMDb puanı<input className="field" name="min_rating" type="number" min="0" max="10" step="0.1" defaultValue={query.min_rating} /></label>
      <label>Dil kodu<input className="field" name="language" placeholder="tr" pattern="[A-Za-z]{2,3}" defaultValue={query.language} /></label>
      <label>Ülke kodu<input className="field" name="country" placeholder="TR" pattern="[A-Za-z]{2}" defaultValue={query.country} /></label>
      {loadPeople && <PersonPicker label="Yönetmen" path="directors" name="director_id" value={query.director_id} />}
      {loadPeople && <PersonPicker label="Oyuncu" path="actors" name="actor_id" value={query.actor_id} />}
    </div>
    {error && <p role="alert" className="mt-4 text-flare">{error}</p>}
    {(open || movieFilters.some(key => query[key])) &&
      <button type="button" className="text-link mt-5" onClick={() => change({})}>Filtreleri temizle</button>}
  </form>
}
