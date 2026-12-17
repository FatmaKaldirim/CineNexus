import { accountRequest } from './client.js'
import { useEffect, useState } from 'react'
import { CalendarDays, Globe2, Mail, UserRound, Pencil, Check, LogOut } from 'lucide-react'

const roles = { user: 'Üye', moderator: 'Moderatör', admin: 'Yönetici' }
const date = new Intl.DateTimeFormat('tr-TR', { dateStyle: 'long' })

function Editor({ user, save, close }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [bio, setBio] = useState(user.bio)
  async function submit(event) {
    event.preventDefault()
    if (busy) return
    const input = Object.fromEntries(new FormData(event.currentTarget))
    input.preferred_language = input.preferred_language.toLowerCase()
    input.preferred_region = input.preferred_region.toUpperCase()
    setBusy(true)
    setError('')
    try {
      await save(input)
      close(true)
    } catch (issue) {
      setError(issue.status === 422 ? 'Adını, biyografini ve iki harfli kodları kontrol et.' : issue.message)
      setBusy(false)
    }
  }
  return <form className="account-editor" onSubmit={submit} method="post">
    <div>
      <label htmlFor="display-name">Görünen ad</label>
      <input id="display-name" name="display_name" className="field" defaultValue={user.display_name}
        placeholder={user.username} maxLength={60} autoComplete="nickname" />
    </div>
    <div>
      <label htmlFor="bio">Biyografi</label>
      <textarea className="field" id="bio" name="bio" maxLength={300} rows={4}
        value={bio} onChange={event => setBio(event.target.value)} />
      <p className="hint text-right">{bio.length} / 300</p>
    </div>
    <div className="grid grid-cols-2 gap-4">
      <div>
        <label htmlFor="language">Dil kodu</label>
        <input id="language" name="preferred_language" required className="field"
          defaultValue={user.preferred_language} pattern="[a-zA-Z]{2}" maxLength={2} placeholder="tr" />
      </div>
      <div>
        <label htmlFor="region">Bölge kodu</label>
        <input id="region" name="preferred_region" required className="field"
          defaultValue={user.preferred_region} pattern="[a-zA-Z]{2}" maxLength={2} placeholder="TR" />
      </div>
    </div>
    <p className="hint">Dil ve bölge tercihleri profilinde saklanır. Arayüz dili Türkçedir.</p>
    {error && <p role="alert">{error}</p>}
    <div className="flex gap-3 flex-wrap">
      <button className="action" disabled={busy}><Check size={17} />Kaydet</button>
      <button className="quiet" type="button" disabled={busy} onClick={() => close(false)}>Vazgeç</button>
    </div>
  </form>
}

function AdminSummary() {
  const [stats, setStats] = useState(null)
  useEffect(() => {
    let active = true
    accountRequest('admin/summary').then(data => {
      if (active) setStats(data)
    }).catch(() => {
      if (active) setStats(false)
    })
    return () => { active = false }
  }, [])
  return <section className="mt-9">
    <h2 className="mb-3">Üyelik özeti</h2>
    {stats ? <p>Toplam {stats.total} üye · {stats.active} etkin hesap</p> :
      <p className="hint">{stats === null ? 'Yükleniyor…' : 'Özet alınamadı.'}</p>}
  </section>
}

export default function Profile({ user, save, signOut }) {
  const [leaving, setLeaving] = useState(false)
  const [failed, setFailed] = useState(false)
  async function leave() {
    setLeaving(true)
    setFailed(false)
    try {
      await signOut()
    } catch {
      setFailed(true)
      setLeaving(false)
    }
  }
  const [editing, setEditing] = useState(false)
  const [saved, setSaved] = useState(false)
  const title = user.display_name || user.username
  return <div className="wrap screen member">
    <section className="member-banner">
      <div className="monogram" aria-hidden="true">{title.charAt(0).toLocaleUpperCase('tr')}</div>
      <div className="min-w-0">
        <p className="eyebrow">{roles[user.role] || 'Üye'}</p>
        <h1>{title}</h1>
        <p className="handle">@{user.username}</p>
      </div>
    </section>
    <div className="member-body">
      <div className="section-head">
        <h2>{editing ? 'Profili düzenle' : 'Profilim'}</h2>
        {!editing && <button className="quiet" onClick={() => { setEditing(true); setSaved(false) }}>
          <Pencil size={16} />Düzenle
        </button>}
      </div>
      {saved && <p className="success" role="status">Profilin güncellendi.</p>}
      {editing && <Editor user={user} save={save} close={ok => {
        setEditing(false)
        setSaved(ok)
      }} />}
      {!editing && user.bio && <p className="body-copy whitespace-pre-line mb-7">{user.bio}</p>}
      <dl className="account-details mt-7">
        <div><dt><Mail />E-posta</dt><dd>{user.email}</dd></div>
        <div><dt><UserRound />Kullanıcı adı</dt><dd>{user.username}</dd></div>
        <div><dt><CalendarDays />Katılım tarihi</dt><dd>{date.format(new Date(user.created_at))}</dd></div>
        <div><dt><Globe2 />Dil ve bölge</dt>
          <dd>{user.preferred_language.toUpperCase()} · {user.preferred_region}</dd></div>
      </dl>
      {user.role === 'admin' && <AdminSummary />}
      <button className="quiet mt-8" disabled={leaving} onClick={leave}>
        <LogOut size={18} />{leaving ? 'Çıkış yapılıyor…' : 'Çıkış yap'}
      </button>
      {failed && <p className="mt-3" role="alert">Oturum kapatılamadı. Lütfen yeniden dene.</p>}
    </div>
  </div>
}
