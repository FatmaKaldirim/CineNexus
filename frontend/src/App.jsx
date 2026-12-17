import { Link, Route, Routes } from 'react-router'
import { AccountPage } from './account/Account.jsx'
import Home from "./Home.jsx"
import Discover from "./Discover.jsx"
import Movie from "./Movie.jsx"
import People from "./People.jsx"
import Books from "./Books.jsx"
import Music from "./Music.jsx"
import Search from "./Search.jsx"
import Layout from './Layout.jsx'

export default function App() {
  return (
    <Layout>
      <Routes>
        <Route path="/kayit" element={<AccountPage mode="register" />} />
        <Route path="/giris" element={<AccountPage mode="login" />} />
        <Route path="/profil" element={<AccountPage mode="profile" />} />
        <Route path="/" element={<Home />} />
        <Route path="/filmler" element={<Discover />} />
        <Route path="/filmler/:id" element={<Movie />} />
        <Route path="/kisiler" element={<People />} />
        <Route path="/kisiler/:group" element={<People />} />
        <Route path="/kisiler/:group/:id" element={<People />} />
        <Route path="/kitaplar" element={<Books />} />
        <Route path="/kitaplar/:id" element={<Books />} />
        <Route path="/kitaplar/yazarlar/:authorId" element={<Books />} />
        <Route path="/muzikler" element={<Music />} />
        <Route path="/muzikler/:id" element={<Music />} />
        <Route path="/muzikler/sanatcilar/:artistId" element={<Music />} />
        <Route path="/muzikler/baskilar/:releaseId" element={<Music />} />
        <Route path="/arama" element={<Search />} />
        <Route path="*" element={<div className="wrap screen">
          <h1>Sayfa bulunamadı</h1>
          <Link className="action mt-8" to="/">Ana sayfaya dön</Link>
        </div>} />
      </Routes>
    </Layout>
  )
}
