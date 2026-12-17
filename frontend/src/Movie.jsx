import { useParams } from 'react-router'
import { BookOpen, Disc3, UserRound } from 'lucide-react'
import { Back, Shelf, Item } from './Cards.jsx'
import { Resource, Truncated } from './Resource.jsx'
import { artPath, creditLabel, feature, personLink } from './catalogue.js'
import { Facts } from './Home.jsx'

function MusicCredit({ link }) {
  const { soundtrack, artist, person, recording, composer_qid } = link
  if (soundtrack) return <Item icon={Disc3} title={soundtrack.title}
    note="Film müziği albümü" to={'/muzikler/' + soundtrack.id} />
  if (artist) return <Item icon={UserRound} title={artist.name}
    note={link.relation_type === 'composer' ? 'Besteci' : 'Sanatçı'} to={'/muzikler/sanatcilar/' + artist.id} />
  if (person) return <Item icon={UserRound} title={person.name} note="Ekip" to={personLink(person)} />
  return <Item icon={Disc3} title={recording?.title || composer_qid || 'Müzik kaydı'} />
}

function Film({ movie }) {
  const art = artPath(movie)
  const intro = movie.overview || feature(movie)?.intro
  const metadata = [
    movie.release_year, movie.runtime_minutes ? movie.runtime_minutes + ' dk' : '',
    ...movie.genres, movie.original_language?.toUpperCase(), ...movie.production_countries,
    ...['imdb', 'tmdb'].flatMap(key => {
      const score = movie.ratings?.[key + '_rating']
      return score == null ? [] : [(key === 'imdb' ? 'IMDb ' : 'TMDb ') + score + '/10']
    }),
  ].filter(Boolean)
  return <>
    <div className="film-cover">
      {art && <img className="hero-art" alt="" src={art} />}
      <div className="wrap py-14">
        <Back to="/filmler">Filmleri keşfet</Back>
        <div className="feature-text">
          <p className="eyebrow">Film</p>
          <h1 className={movie.title.length > 23 ? 'long' : ''}>{movie.title}</h1>
          {movie.original_title && movie.original_title !== movie.title &&
            <p className="text-lg mb-3">{movie.original_title}</p>}
          {metadata.length > 0 && <p className="mb-4">{metadata.join('  ·  ')}</p>}
          <Facts movie={movie} />
          {intro && <p className="intro">{intro}</p>}
        </div>
      </div>
    </div>
    <div className="wrap pb-20">
      <Shelf title="Oyuncular ve ekip">{movie.credits.map((c, i) =>
        <Item key={i} icon={UserRound} title={c.person.name} note={creditLabel(c)}
          to={personLink(c.person, c.role)} />)}</Shelf>
      <Shelf title="Uyarlanan kitaplar">{movie.books.map(b =>
        <Item key={b.id} icon={BookOpen} title={b.title} note={b.first_publish_year}
          to={'/kitaplar/' + b.id} />)}</Shelf>
      <Shelf title="Film müzikleri">{movie.music.map((link, i) =>
        <MusicCredit key={i} link={link} />)}</Shelf>
      <Truncated item={movie} />
    </div>
  </>
}

export default function Movie() {
  const { id } = useParams()
  return <Resource path={'movies/' + id}>{movie => <Film movie={movie} />}</Resource>
}
