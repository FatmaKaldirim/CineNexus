// Editorial artwork and short introductions are separate from catalogue metadata.
const features = new Map([
  [438631, {
    art: 'arrakis', still: 'kum',
    intro: 'Paul Atreides, evrenin en değerli kaynağı uğruna verilen mücadelede ailesinin ve halkının geleceği için Arrakis’in uçsuz bucaksız çöllerine adım atar.',
  }],
  [120, {
    art: 'ortaDunya',
    intro: 'Küçük bir yüzük, Orta Dünya’nın kaderini değiştirebilir. Frodo ve yol arkadaşları, yüzüğü yok etmek için uzun bir yolculuğa çıkar.',
  }],
  [238, {
    art: 'corleone',
    intro: 'New York’ta güç el değiştirirken Michael Corleone, uzak durmaya çalıştığı aile işlerinin içine çekilir.',
  }],
])

export function feature(movie) {
  return features.get(movie.tmdb_id)
}

export function artPath(movie, small = false) {
  const f = feature(movie)
  if (!f) return null
  return '/art/' + (small && f.still ? f.still : f.art) + '.webp'
}

export function highlights(movies) {
  const picks = [...features.keys()].map(id => movies.find(m => id === m.tmdb_id))
  return [...picks.filter(Boolean), ...movies.filter(m => !feature(m))].slice(0, 3)
}

export function pageNumber(params) {
  const number = Number(params.get('page'))
  return Number.isInteger(number) && number > 0 && number <= 10000 ? number : 1
}

export function movieFacts(movie) {
  const director = movie.credits?.find(c => c.role === 'director')?.person
  const album = movie.music?.find(c => c.soundtrack)?.soundtrack
  const composer = movie.music?.find(c => c.relation_type === 'composer' && c.artist)?.artist
  return { director, album, composer }
}

export function personLink(person, role) {
  const group = role === 'cast' ? 'oyuncular' : role === 'director' ? 'yonetmenler' : 'profil'
  return '/kisiler/' + group + '/' + person.id
}

export function creditLabel(credit) {
  if (credit.role === 'cast') return credit.character || 'Oyuncu'
  if (credit.role === 'director') return 'Yönetmen'
  return credit.job || credit.department || 'Ekip'
}

export const categories = {
  movies: ['Filmler', '/filmler/'], people: ['Kişiler', '/kisiler/profil/'],
  books: ['Kitaplar', '/kitaplar/'], authors: ['Yazarlar', '/kitaplar/yazarlar/'],
  soundtracks: ['Albümler', '/muzikler/'], artists: ['Sanatçılar', '/muzikler/sanatcilar/'],
}

export function selection(params, names) {
  return Object.fromEntries(names.flatMap(name => {
    const value = params.get(name)?.trim()
    return value ? [[name, value]] : []
  }))
}

export const movieFilters = ['q', 'genre', 'min_year', 'max_year', 'min_rating',
  'language', 'country', 'director_id', 'actor_id', 'sort', 'order']

export function yearError({ min_year, max_year }) {
  return min_year && max_year && Number(min_year) > Number(max_year)
    ? 'Başlangıç yılı bitiş yılından büyük olamaz.' : ''
}
