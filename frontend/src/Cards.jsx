import { Link } from 'react-router'
import { ArrowRight, ArrowUpRight, Film } from 'lucide-react'
import { artPath } from './catalogue.js'

export function Heading({ children, to }) {
  return <div className="section-head">
    <h2>{children}</h2>
    {to && <Link to={to} className="text-link" aria-label={children + ' · Tümünü gör'}>
      Tümünü gör <ArrowRight size={17} />
    </Link>}
  </div>
}

export function MovieCard({ movie, detail }) {
  const path = artPath(movie, true)
  const seed = [...movie.title].reduce((n, c) => (31 * n + c.codePointAt(0)) % 360, 0)
  const rating = movie.ratings?.imdb_rating
  const subtitle = detail || [movie.release_year, ...(movie.genres ?? [])].filter(Boolean).join(' · ')
  return (
    <Link className={path ? 'movie-card' : 'movie-card title-card'}
      style={path ? undefined : { '--tone': seed }} to={'/filmler/' + movie.id}>
      {path ? <img src={path} alt="" loading="lazy" /> :
        <Film className="reel" size={54} />}
      {rating != null && <span className="card-score">IMDb {rating.toFixed(1)}</span>}
      <div className="card-caption">
        <h3>{movie.title}</h3>
        {subtitle && <p>{subtitle}</p>}
      </div>
      <ArrowUpRight size={23} />
    </Link>
  )
}

export function MovieGrid({ movies }) {
  return <div className="catalog-grid">
    {movies.map(movie => <MovieCard movie={movie} key={movie.id} />)}
  </div>
}

export function Shelf({ title, children, empty }) {
  return <section className="section">
    <Heading>{title}</Heading>
    {children?.length ? <div className="catalog-grid">{children}</div> :
      <p className="hint">{empty || 'Bu bölümde henüz kayıt yok.'}</p>}
  </section>
}

export function Item({ to, icon: Icon, title, note }) {
  const row = <>
    {Icon && <span className="tile-icon"><Icon size={22} /></span>}
    <span className="flex-1 min-w-0">
      <strong>{title}</strong>
      {note && <span className="block hint mt-1">{note}</span>}
    </span>
    {to && <ArrowUpRight className="text-muted" size={18} />}
  </>
  return to ? <Link className="tile" to={to}>{row}</Link> : <div className="tile">{row}</div>
}

export function Back({ to, children }) {
  return <Link className="text-link mb-8" to={to}><ArrowRight size={17} className="rotate-180" />{children}</Link>
}
