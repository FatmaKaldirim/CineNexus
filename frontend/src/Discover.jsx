import { Link, useLocation, useSearchParams } from 'react-router'
import { MovieGrid } from './Cards.jsx'
import { Notice, Pagination, Resource } from './Resource.jsx'
import Filters from './Filters.jsx'
import { pageNumber, movieFilters, selection, yearError } from './catalogue.js'

export default function Discover() {
  const { key } = useLocation()
  const [params, change] = useSearchParams()
  const query = { sort: 'imdb_vote_count', order: 'desc', ...selection(params, movieFilters), page: pageNumber(params), page_size: 12 }
  return <div className="wrap screen">
    <h1>Filmleri keşfet</h1>
    <Filters key={key} query={query} change={change} />
    {!yearError(query) && <Resource path="movies" params={query}>
      {data => <>
        <p className="hint mt-8 mb-5" aria-live="polite">{data.total} film</p>
        {data.items.length ? <MovieGrid movies={data.items} /> :
          <Notice title="Bu seçimde film bulunamadı">
            <Link to="/filmler" className="text-link">Tüm filmlere dön</Link>
          </Notice>}
        <Pagination data={data} />
      </>}
    </Resource>}
  </div>
}
