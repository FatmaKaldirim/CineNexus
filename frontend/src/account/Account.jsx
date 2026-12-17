import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react'
import { Link, Navigate } from 'react-router'
import { UserRound } from 'lucide-react'
import { accountRequest } from './client.js'
import { AccountForm } from './Forms.jsx'
import Profile from './Profile.jsx'
import './account.css'

const Membership = createContext(null)

export function AccountProvider({ children }) {
  const [session, setSession] = useState(null)
  const [loading, setLoading] = useState(true)
  const [offline, setOffline] = useState(false)
  const revision = useRef(0)
  const channel = useRef(null)
  const refresh = useCallback(async () => {
    const current = ++revision.current
    try {
      const next = await accountRequest('session')
      if (revision.current !== current) return
      setSession(next)
      setOffline(false)
    } catch {
      if (revision.current !== current) return
      setSession(null)
      setOffline(true)
    } finally {
      if (revision.current === current) setLoading(false)
    }
  }, [])

  useEffect(() => {
    const stream = typeof BroadcastChannel === 'function' ? new BroadcastChannel('cinenexus-account') : null
    channel.current = stream
    if (stream) stream.onmessage = refresh
    const onVisible = () => { if (!document.hidden) refresh() }
    document.addEventListener('visibilitychange', onVisible)
    refresh()
    return () => {
      revision.current++
      stream?.close()
      document.removeEventListener('visibilitychange', onVisible)
    }
  }, [refresh])

  useEffect(() => {
    if (!session) return
    const remaining = new Date(session.expires_at).getTime() - Date.now()
    const timer = setTimeout(() => setSession(null), Math.max(0, remaining))
    return () => clearTimeout(timer)
  }, [session])

  async function signIn(input) {
    const next = await accountRequest('login', 'POST', input)
    revision.current++
    setSession(next)
    channel.current?.postMessage('changed')
    setOffline(false)
    setLoading(false)
  }

  async function save(input) {
    try {
      const user = await accountRequest('me', 'PATCH', input)
      setSession(previous => previous && { ...previous, user })
      channel.current?.postMessage('changed')
    } catch (error) {
      if (error.status === 401) await refresh()
      throw error
    }
  }

  async function signOut() {
    await accountRequest('logout', 'POST')
    revision.current++
    setSession(null)
    setLoading(false)
    channel.current?.postMessage('changed')
  }

  const value = { session, loading, offline, refresh, signIn, save, signOut }
  return <Membership.Provider value={value}>{children}</Membership.Provider>
}

export function AccountLink() {
  const { session } = useContext(Membership)
  const label = session ? 'Profilim' : 'Giriş yap'
  return <Link className="account-link" aria-label={label} to={session ? '/profil' : '/giris'}>
    {session ? <b>{session.user.username.charAt(0).toLocaleUpperCase('tr')}</b> : <UserRound size={18} />}
    <span>{label}</span>
  </Link>
}

export function AccountPage({ mode }) {
  const { session, loading, offline, refresh, signIn, save, signOut } = useContext(Membership)
  if (loading) return <p className="loader" role="status">Oturum kontrol ediliyor…</p>
  if (offline) return <div className="wrap screen">
    <h1>Üyelik hizmetine ulaşılamadı</h1>
    <button className="quiet mt-6" onClick={refresh}>Yeniden dene</button>
  </div>
  if (mode === 'profile') {
    return session ? <Profile key={session.user.username} user={session.user} save={save} signOut={signOut} /> : <Navigate to="/giris" replace />
  }
  if (session) return <Navigate to="/profil" replace />
  return mode === 'register' ?
    <AccountForm key="register" create={input => accountRequest('register', 'POST', input)} /> :
    <AccountForm key="login" signIn={signIn} />
}
