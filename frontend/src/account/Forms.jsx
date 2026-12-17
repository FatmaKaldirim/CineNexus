import { useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router'
import { ArrowRight, Eye, EyeOff } from 'lucide-react'

function Password({ creating }) {
  const [visible, setVisible] = useState(false)
  return <div>
    <label htmlFor="password">Parola</label>
    <div className="relative">
      <input id="password" name="password" type={visible ? 'text' : 'password'}
        autoComplete={creating ? 'new-password' : 'current-password'} className="field pr-14"
        minLength={creating ? 15 : 1} maxLength={128} required />
      <button type="button" aria-label={visible ? 'Parolayı gizle' : 'Parolayı göster'}
        className="reveal" onClick={() => setVisible(v => !v)}>
        {visible ? <EyeOff size={19} /> : <Eye size={19} />}
      </button>
    </div>
    {creating && <p className="hint mt-1">15–128 karakter kullan.</p>}
  </div>
}

export function AccountForm({ create, signIn }) {
  const navigate = useNavigate()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const creating = !!create
  const location = useLocation()
  async function submit(event) {
    event.preventDefault()
    if (busy) return
    const input = Object.fromEntries(new FormData(event.currentTarget))
    setBusy(true)
    setError('')
    try {
      if (creating) {
        await create(input)
        navigate('/giris', { replace: true, state: { created: true } })
      } else {
        await signIn(input)
        navigate('/profil', { replace: true })
      }
    } catch (issue) {
      setError(issue.message)
    } finally {
      setBusy(false)
    }
  }
  return <div className="account-stage">
    <div className="wrap">
      <section className="account-panel">
        <p className="eyebrow">CineNexus</p>
        <h1>{creating ? 'Hesap oluştur' : 'Giriş yap'}</h1>
        {!creating && location.state?.created && <p className="success" role="status">
          Hesabın oluşturuldu. Şimdi giriş yapabilirsin.
        </p>}
        <form onSubmit={submit} method="post">
          {creating ? <>
          <div>
            <label htmlFor="username">Kullanıcı adı</label>
            <input className="field" name="username" id="username" autoComplete="username"
              minLength={3} maxLength={30} required autoCapitalize="none" />
            <p className="hint mt-1">3–30 karakter. Harf, rakam ve alt çizgi kullanabilirsin.</p>
          </div>
          <div>
            <label htmlFor="email">E-posta</label>
            <input type="email" name="email" id="email" autoComplete="email"
              className="field" maxLength={254} required />
          </div>
          </> : <div>
            <label htmlFor="identifier">Kullanıcı adı veya e-posta</label>
            <input className="field" name="identifier" id="identifier" autoComplete="username"
              maxLength={254} required autoCapitalize="none" />
          </div>}
          <Password creating={creating} />
          {error && <p role="alert">{error}</p>}
          <button className="action" disabled={busy}>
            {busy ? 'Lütfen bekle…' : creating ? 'Hesap oluştur' : 'Giriş yap'} <ArrowRight size={19} />
          </button>
        </form>
        <p className="account-switch">{creating ?
          <>Hesabın var mı? <Link to="/giris">Giriş yap</Link></> :
          <>Hesabın yok mu? <Link to="/kayit">Hesap oluştur</Link></>}</p>
      </section>
    </div>
  </div>
}
