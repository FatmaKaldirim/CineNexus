import { Link, useParams } from 'react-router'
import { ArrowUpRight, Disc3, Mic2, Music2 } from 'lucide-react'
import { Back, Heading, Item, MovieCard, Shelf } from './Cards.jsx'
import { Resource, Truncated } from './Resource.jsx'
import Collection from './Collection.jsx'

const groups = {
  soundtracks: { path: 'soundtracks', label: 'Albümler', to: '/muzikler' },
  artists: { path: 'artists', label: 'Sanatçılar', to: '/muzikler/sanatcilar' },
}

function AlbumCard({ album }) {
  return <Link className="tile album" to={'/muzikler/' + album.id}>
    <span className="vinyl" aria-hidden="true" />
    <strong className="flex-1">{album.title}</strong>
    <ArrowUpRight className="text-muted" size={18} />
  </Link>
}

export function Albums() {
  return <section className="section">
    <Heading to="/muzikler">Film müzikleri</Heading>
    <Resource path="soundtracks" params={{ page_size: 3 }}>
      {data => data.items.length ? <div className="catalog-grid">
        {data.items.map(album => <AlbumCard key={album.id} album={album} />)}
      </div> : <p className="hint">Henüz albüm kaydı yok.</p>}
    </Resource>
  </section>
}

function duration(recording) {
  if (recording.duration_ms == null) return null
  const time = Math.floor(recording.duration_ms / 1000)
  return Math.floor(time / 60) + ':' + String(time % 60).padStart(2, '0')
}

function MusicDetail({ record, group }) {
  const films = record.movies ?? record.composed_for
  const title = { soundtracks: 'Film müziği albümü', releases: 'Albüm baskısı', artists: 'Sanatçı' }
  return <>
    <p className="eyebrow mb-4">{title[group]}</p>
    <h1>{record.name || record.title}</h1>
    {record.release_date && <p className="hint mt-4">{record.release_date}</p>}
    {films && <Shelf title={group === 'artists' ? 'Müziklerini yaptığı filmler' : 'İlgili filmler'}>
      {films.map(movie => <MovieCard key={movie.id} movie={movie} />)}
    </Shelf>}
    {record.releases && <Shelf title="Albüm baskıları" empty="Bu albüm için henüz baskı kaydı yok.">
      {record.releases.map(r => <Item key={r.id} title={r.title} icon={Disc3} note={r.release_date}
        to={'/muzikler/baskilar/' + r.id} />)}
    </Shelf>}
    {record.recordings?.length > 0 && <Shelf title="Kayıtlar">{record.recordings.map(r =>
      <Item key={r.id} title={r.title} icon={Music2} note={duration(r)} />)}</Shelf>}
    {record.tracks && <section className="section">
      <Heading>Parçalar</Heading>
      {!record.tracks.length && <p className="hint">Henüz parça kaydı yok.</p>}
      <ol>{record.tracks.map(t => <li key={t.sequence} className="flex gap-4 py-4 border-b border-line">
        <span className="text-flare">{t.disc_number && t.disc_number + '.'}{t.track_number ?? t.sequence}</span>
        <span className="flex-1">{t.recording.title}</span>
        <span className="hint">{duration(t.recording)}</span>
      </li>)}</ol>
    </section>}
    <Truncated item={record} />
  </>
}

export default function Music() {
  const { id, artistId, releaseId } = useParams()
  const artists = !!artistId || id === 'sanatcilar'
  const group = releaseId ? 'releases' : artists ? 'artists' : 'soundtracks'
  const current = groups[group] || groups.soundtracks
  const key = releaseId || artistId || (!artists && id)
  if (!key) return <Collection title="Film müzikleri" groups={groups} active={group}>
    {r => artists ? <Item key={r.id} icon={Mic2} title={r.name} to={current.to + '/' + r.id} /> :
      <AlbumCard key={r.id} album={r} />}
  </Collection>
  return <div className="wrap screen">
    <Back to={current.to}>{current.label}</Back>
    <Resource path={group + '/' + key}>{r => <MusicDetail group={group} record={r} />}</Resource>
  </div>
}
