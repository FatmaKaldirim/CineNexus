import { Albums } from './Music.jsx'
import { Adaptations } from './Books.jsx'
import { useState } from 'react'
import { Link } from 'react-router'
import { ArrowRight, BookOpen, ChevronLeft, ChevronRight, Clapperboard, Headphones, Music2 } from 'lucide-react'
import { Notice, Resource } from './Resource.jsx'
import { Heading, MovieGrid } from './Cards.jsx'
import { artPath, feature, highlights, movieFacts } from './catalogue.js'

export function Facts({ movie }) {
  const { director, composer } = movieFacts(movie)
  return <div className="facts">
    {director && <Link to={'/kisiler/yonetmenler/' + director.id}>
      <Clapperboard />{director.name}</Link>}
    {movie.books?.length > 0 && <Link to={'/kitaplar/' + movie.books[0].id}>
      <BookOpen />Kitap uyarlaması</Link>}
    {composer && <Link to={'/muzikler/sanatcilar/' + composer.id}>
      <Music2 />{composer.name}</Link>}
  </div>
}

function FeatureText({ movie }) {
  const { album } = movieFacts(movie)
  const intro = movie.overview || feature(movie)?.intro
  return <div className="feature-text">
    <p className="eyebrow">Öne çıkan film</p>
    <h1 className={movie.title.length > 23 ? 'long' : ''}>{movie.title}</h1>
    <Facts movie={movie} />
    {intro && <p className="intro line-clamp-3">{intro}</p>}
    <div className="hero-links">
      <Link className="action" to={'/filmler/' + movie.id}>Filmi incele <ArrowRight size={20} /></Link>
      {album && <Link className="quiet" to={'/muzikler/' + album.id}>
        <Headphones size={19} />Film müziği</Link>}
    </div>
  </div>
}

function Spotlight({ movies }) {
  const [index, setIndex] = useState(0)
  const movie = movies[index] || movies[0]
  const art = artPath(movie)
  const count = movies.length
  const change = offset => setIndex(i => (i + offset + count) % count)
  return (
    <section aria-label="Öne çıkan filmler" className="hero">
      {art && <img key={art} src={art} className="hero-art" alt="" fetchPriority="high" />}
      <div className="wrap hero-body">
        <div aria-live="polite" aria-atomic="true">
          <Resource path={'movies/' + movie.id} fallback={<FeatureText movie={movie} />}>
            {detail => <FeatureText movie={detail} />}
          </Resource>
        </div>
        {count > 1 && <div className="slider-controls">
          <div className="markers">
            {movies.map((m, i) => <button key={m.id} aria-label={m.title + ' filmini öne çıkar'}
              aria-pressed={index === i} onClick={() => setIndex(i)} />)}
          </div>
          <div className="flex gap-3 items-center">
            <span className="slide-number" aria-hidden="true">
              {String(index + 1).padStart(2, '0')} <span>/</span> <span>{String(count).padStart(2, '0')}</span>
            </span>
            <button className="round" aria-label="Önceki film" onClick={() => change(-1)}><ChevronLeft /></button>
            <button className="round" aria-label="Sonraki film" onClick={() => change(1)}><ChevronRight /></button>
          </div>
        </div>}
      </div>
    </section>
  )
}

export default function Home() {
  return (
    <Resource path="movies" params={{ page_size: 6, sort: 'featured' }}>
      {({ items }) => items.length ? <>
        <Spotlight movies={highlights(items)} />
        <div className="wrap home-sections">
          <section>
            <Heading to="/filmler">Filmleri keşfet</Heading>
            <MovieGrid movies={items.length >= 6 ? items.slice(3, 6) : items.slice(0, 3)} />
          </section>
          <Adaptations />
          <Albums />
        </div>
      </> : <Notice title="Katalogda henüz film yok" />}
    </Resource>
  )
}
