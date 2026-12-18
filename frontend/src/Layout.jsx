import { useEffect, useRef, useState } from 'react'
import { Link, NavLink, useLocation, useNavigate, useNavigationType } from 'react-router'
import { AccountLink } from './account/Account.jsx'
import { Menu, Search, X } from 'lucide-react'

const sections = [
  ['/', 'Ana Sayfa'], ['/filmler', 'Keşfet'], ['/kisiler', 'Kişiler'],
  ['/kitaplar', 'Kitaplar'], ['/muzikler', 'Film Müzikleri'],
]

function Brand() {
  return (
    <Link to="/" className="brand" aria-label="CineNexus ana sayfa">
      <img src="/nexus.svg" alt="" width="42" height="42" />
      CineNexus
    </Link>
  )
}

function HeaderSearch() {
  const navigate = useNavigate()
  const search = useRef(null)
  useEffect(() => {
    function focusSearch(event) {
      if (event.key !== '/' || event.ctrlKey || event.metaKey || event.altKey ||
          event.target.closest('input, textarea, select, [contenteditable]')) return
      event.preventDefault()
      search.current?.focus()
    }
    window.addEventListener('keydown', focusSearch)
    return () => window.removeEventListener('keydown', focusSearch)
  }, [])
  function submit(event) {
    event.preventDefault()
    const q = search.current.value.trim()
    navigate(q ? '/arama?' + new URLSearchParams({ q }) : '/arama')
    search.current.blur()
    search.current.value = ''
  }
  return (
    <form role="search" aria-label="Katalog" className="top-search" onSubmit={submit}>
      <button aria-label="Ara" className="px-3 self-stretch"><Search size={18} /></button>
      <input ref={search} type="search" maxLength={80} placeholder="Film, kişi, kitap ara…"
        aria-label="Katalogda ara" onKeyDown={e => {
          if (e.key === 'Escape' && !e.currentTarget.value) e.currentTarget.blur()
        }} />
      <kbd aria-hidden="true">/</kbd>
    </form>
  )
}

export default function Layout({ children }) {
  const [open, setOpen] = useState(false)
  const location = useLocation()
  const navType = useNavigationType()
  const toggle = useRef(null)
  const main = useRef(null)
  useEffect(() => {
    setOpen(false)
    if (navType !== 'POP') {
      window.scrollTo(0, 0)
      main.current?.focus({ preventScroll: true })
    }
    const section = sections.find(([path]) => path === '/' ? location.pathname === '/' :
      location.pathname.startsWith(path))
    const accountPage = { '/profil': 'Profilim', '/kayit': 'Hesap oluştur', '/giris': 'Giriş yap' }
    document.title = (section?.[1] || accountPage[location.pathname] || 'Katalog') + ' · CineNexus'
  }, [location, navType])
  return (
    <>
      <a href="#icerik" className="skip">İçeriğe geç</a>
      <header className="mast" onKeyDown={e => {
        if (open && e.key === 'Escape') {
          setOpen(false)
          toggle.current?.focus()
        }
      }}>
        <div className="wrap bar">
          <Brand />
          <button className="menu-button round" aria-label={open ? 'Menüyü kapat' : 'Menüyü aç'}
            aria-expanded={open} aria-controls="menu" ref={toggle} onClick={() => setOpen(!open)}>
            {open ? <X size={20} /> : <Menu size={20} />}
          </button>
          <nav id="menu" aria-label="Ana menü" className={open ? 'expanded' : ''}>
            {sections.map(([url, label]) => <NavLink key={url} to={url}>{label}</NavLink>)}
          </nav>
          <HeaderSearch />
          <Link className="mobile-search round" to="/arama" aria-label="Arama sayfası"><Search size={20} /></Link>
          <AccountLink />
        </div>
      </header>
      <main id="icerik" ref={main} tabIndex={-1}>{children}</main>
      <footer className="wrap flex flex-wrap justify-between items-center gap-5">
        <Brand />
        <p className="text-sm text-muted">Katalog verileri · Wikidata<br />Information courtesy of IMDb (<a href="https://www.imdb.com">https://www.imdb.com</a>). Used with permission.</p>
      </footer>
    </>
  )
}
