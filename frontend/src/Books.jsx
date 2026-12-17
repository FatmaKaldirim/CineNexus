import { Link, useParams } from 'react-router'
import { ArrowUpRight, BookOpen, Feather, Library } from 'lucide-react'
import { Back, Heading, Item, MovieGrid, Shelf } from './Cards.jsx'
import { Resource, Truncated } from './Resource.jsx'
import Collection from './Collection.jsx'

const groups = {
  books: { path: 'books', label: 'Kitaplar', to: '/kitaplar' },
  authors: { path: 'authors', label: 'Yazarlar', to: '/kitaplar/yazarlar' },
}

function BookCard({ book }) {
  return <Link className="tile book" to={'/kitaplar/' + book.id}>
    <span className="binding" aria-hidden="true"><BookOpen size={26} strokeWidth={1.35} /></span>
    <span className="flex-1">
      <strong>{book.title}</strong>
      {book.first_publish_year && <span className="block hint mt-1">İlk baskı · {book.first_publish_year}</span>}
    </span>
    <ArrowUpRight className="text-muted" size={18} />
  </Link>
}

export function Adaptations() {
  return <section className="section">
    <Heading to="/kitaplar">Kitaptan perdeye</Heading>
    <Resource path="books" params={{ page_size: 3 }}>
      {data => data.items.length ? <div className="catalog-grid">
        {data.items.map(book => <BookCard key={book.id} book={book} />)}
      </div> : <p className="hint">Henüz kitap kaydı yok.</p>}
    </Resource>
  </section>
}

function BookDetail({ book }) {
  return <>
    <p className="eyebrow mb-4">Kitap</p>
    <h1>{book.title}</h1>
    {book.first_publish_year && <p className="hint mt-4">İlk yayın yılı · {book.first_publish_year}</p>}
    <Shelf title="Yazarlar">{book.authors.map(person =>
      <Item key={person.id} icon={Feather} title={person.name} to={'/kitaplar/yazarlar/' + person.id} />)}</Shelf>
    <section className="section">
      <Heading>Film uyarlamaları</Heading>
      {book.movies.length ? <MovieGrid movies={book.movies} /> : <p className="hint">Henüz uyarlama kaydı yok.</p>}
    </section>
    {book.editions.length > 0 && <Shelf title="Baskılar">{book.editions.map(e =>
      <Item key={e.id} icon={Library} title={e.title}
        note={[e.published_date, ...e.isbn13].filter(Boolean).join(' · ')} />)}</Shelf>}
    <Truncated item={book} />
  </>
}

export default function Books() {
  const { id, authorId } = useParams()
  const authors = !!authorId || id === 'yazarlar'
  const group = authors ? 'authors' : 'books'
  const current = groups[group]
  if (authors ? !authorId : !id) return <Collection title="Kitap uyarlamaları" groups={groups} active={group}>
    {record => authors ? <Item key={record.id} title={record.name} icon={Feather}
      to={current.to + '/' + record.id} /> : <BookCard key={record.id} book={record} />}
  </Collection>
  return <div className="wrap screen">
    <Back to={current.to}>{current.label}</Back>
    <Resource path={current.path + '/' + (authorId || id)}>
      {record => authors ? <>
        <p className="eyebrow mb-4">Yazar</p>
        <h1>{record.name}</h1>
        <Shelf title="Kitapları">{record.books.map(b => <BookCard key={b.id} book={b} />)}</Shelf>
        <Truncated item={record} />
      </> : <BookDetail book={record} />}
    </Resource>
  </div>
}
