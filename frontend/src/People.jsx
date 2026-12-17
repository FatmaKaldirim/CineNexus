import { useParams } from 'react-router'
import { UserRound } from 'lucide-react'
import { Back, Item, MovieCard, Shelf } from './Cards.jsx'
import { Notice, Resource, Truncated } from './Resource.jsx'
import { creditLabel, personLink } from './catalogue.js'
import Collection from './Collection.jsx'

const groups = {
  yonetmenler: { path: 'directors', label: 'Yönetmenler', role: 'director', to: '/kisiler/yonetmenler' },
  oyuncular: { path: 'actors', label: 'Oyuncular', role: 'cast', to: '/kisiler/oyuncular' },
}

export default function People() {
  const { group = 'yonetmenler', id } = useParams()
  const choice = group === 'profil' && id ? { path: 'people', label: 'Kişiler', to: '/kisiler' } : groups[group]
  if (!choice?.path) return <Notice title="Kişi grubu bulunamadı" />
  if (!id) return <Collection title="Kişiler" groups={groups} active={group}
    empty={group === 'oyuncular' ? 'Henüz oyuncu kaydı yok' : undefined}>
    {person => <Item key={person.id} title={person.name} icon={UserRound} to={personLink(person, choice.role)} />}
  </Collection>
  return <div className="wrap screen">
    <Back to={choice.to}>{choice.label}</Back>
    <Resource path={choice.path + '/' + id}>
      {person => <>
        <p className="eyebrow mb-4">{choice.role === 'cast' ? 'Oyuncu' : choice.role === 'director' ? 'Yönetmen' : 'Kişi profili'}</p>
        <h1>{person.name}</h1>
        <p className="hint mt-3">{[person.original_name !== person.name && person.original_name,
          person.place_of_birth].filter(Boolean).join(' · ')}</p>
        {person.biography && <p className="body-copy mt-6">{person.biography}</p>}
        <Shelf title={choice.role === 'director' ? 'Yönettiği filmler' : 'Filmografi'}>{person.credits.map((c, index) => (
          <MovieCard key={index} movie={c.movie} detail={creditLabel(c)} />
        ))}</Shelf>
        <Truncated item={person} />
      </>}
    </Resource>
  </div>
}
