import { useEffect, useState } from 'react'
import Auth from './Auth'
import { apiRequest, clearToken, getToken } from './api'
import {
  Area, AreaChart, CartesianGrid, ResponsiveContainer,
  Tooltip, XAxis, YAxis
} from 'recharts'
import {
  Activity, ArrowUpRight, BarChart3, Check, ChevronDown,
  CircleHelp, Copy, ExternalLink, Globe2, Link2, Loader2, LogOut,
  Plus, Search, Settings2, ShieldCheck, Sparkles, Zap
} from 'lucide-react'

type DailyClick = {
  date: string
  clicks: number
}

type ShortLink = {
  short_code: string
  short_url: string
  long_url: string
  clicks: number
}

function App() {
  const [longUrl, setLongUrl] = useState('')
  const [customCode, setCustomCode] = useState('')
  const [links, setLinks] = useState<ShortLink[]>([])
  const [authenticated, setAuthenticated] = useState(false)
  const [authChecking, setAuthChecking] = useState(true)
  const [userEmail, setUserEmail] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [createdUrl, setCreatedUrl] = useState('')
  const [copied, setCopied] = useState(false)
  const [activePage, setActivePage] = useState('Overview')
  const [search, setSearch] = useState('')
  const [refreshing, setRefreshing] = useState(false)
  const [analyticsError, setAnalyticsError] = useState('')
  const [periodDays, setPeriodDays] = useState(7)
  const [dailyClicks, setDailyClicks] = useState<DailyClick[]>([])

  async function createLink(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError('')
    setCreatedUrl('')
    setLoading(true)

    try {
      const payload: { long_url: string; custom_code?: string } = {
        long_url: longUrl,
      }

      if (customCode.trim()) payload.custom_code = customCode.trim()

      const response = await apiRequest('/shorten', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      })

      const data = await response.json()

      if (response.status === 401) {
        clearToken()
        setAuthenticated(false)
        throw new Error('Your session expired. Please sign in again.')
      }

      if (!response.ok) {
        throw new Error(data.detail || 'Unable to create your short link.')
      }

      const newLink: ShortLink = {
        short_code: data.short_code,
        short_url: data.short_url,
        long_url: longUrl,
        clicks: 0,
      }

      setLinks((current) => [newLink, ...current])
      setCreatedUrl(data.short_url)
      setLongUrl('')
      setCustomCode('')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Something went wrong.')
    } finally {
      setLoading(false)
    }
  }

  async function refreshAnalytics() {
    if (links.length === 0) {
      setAnalyticsError('Create a link first to view its analytics.')
      setDailyClicks([])
      return
    }

    setRefreshing(true)
    setAnalyticsError('')

    try {
      const results = await Promise.all(
        links.map(async (link) => {
          const [statsResponse, analyticsResponse] = await Promise.all([
            apiRequest(`/stats/${encodeURIComponent(link.short_code)}`),
            apiRequest(`/analytics/${encodeURIComponent(link.short_code)}?days=${periodDays}`),
          ])

          if (statsResponse.status === 401 || analyticsResponse.status === 401) {
            clearToken()
            setAuthenticated(false)
            throw new Error('Your session expired. Please sign in again.')
          }

          if (!statsResponse.ok || !analyticsResponse.ok) {
            throw new Error(`Unable to load analytics for ${link.short_code}`)
          }

          const stats = await statsResponse.json()
          const analytics = await analyticsResponse.json()

          return {
            updatedLink: {
              ...link,
              long_url: stats.long_url || link.long_url,
              clicks: Number(stats.clicks ?? 0),
            },
            dailyClicks: analytics.daily_clicks as DailyClick[],
          }
        })
      )

      setLinks(results.map((result) => result.updatedLink))

      const totals = new Map<string, number>()

      results.forEach((result) => {
        result.dailyClicks.forEach((item) => {
          totals.set(item.date, (totals.get(item.date) ?? 0) + item.clicks)
        })
      })

      setDailyClicks(
        Array.from(totals.entries())
          .sort(([dateA], [dateB]) => dateA.localeCompare(dateB))
          .map(([date, clicks]) => ({ date, clicks }))
      )
    } catch (err) {
      setAnalyticsError(
        err instanceof Error ? err.message : 'Unable to load analytics.'
      )
    } finally {
      setRefreshing(false)
    }
  }

  useEffect(() => {
    let active = true

    async function verifySession() {
      if (!getToken()) {
        setAuthChecking(false)
        return
      }

      try {
        const response = await apiRequest('/auth/me')
        if (!response.ok) throw new Error('Invalid session')

        const user = await response.json()

        if (active) {
          setUserEmail(user.email)
          setAuthenticated(true)
        }
      } catch {
        clearToken()
        if (active) {
          setAuthenticated(false)
          setUserEmail('')
        }
      } finally {
        if (active) setAuthChecking(false)
      }
    }

    void verifySession()
    return () => { active = false }
  }, [])

  useEffect(() => {
    if (!authenticated) return

    let active = true

    async function loadLinks() {
      try {
        const response = await apiRequest('/links')

        if (response.status === 401) {
          clearToken()
          if (active) {
            setAuthenticated(false)
            setUserEmail('')
          }
          return
        }

        if (!response.ok) throw new Error('Unable to load your saved links.')

        const data = await response.json()
        if (active) setLinks(data.links as ShortLink[])
      } catch (err) {
        if (active) {
          setError(err instanceof Error ? err.message : 'Unable to load your links.')
        }
      }
    }

    void loadLinks()
    return () => { active = false }
  }, [authenticated])

  useEffect(() => {
    if (authenticated && links.length > 0) {
      void refreshAnalytics()
    } else if (links.length === 0) {
      setDailyClicks([])
    }
  }, [authenticated, links.length, periodDays])

  function handleLogout() {
    clearToken()
    setAuthenticated(false)
    setUserEmail('')
    setLinks([])
    setDailyClicks([])
    setCreatedUrl('')
    setError('')
    setAnalyticsError('')
    setActivePage('Overview')
  }

  async function copyLink(url: string) {
    try {
      await navigator.clipboard.writeText(url)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 1800)
    } catch {
      setError('Clipboard access failed. Please copy the URL manually.')
    }
  }

  if (authChecking) {
    return (
      <main className="auth-page">
        <div className="auth-card" style={{ textAlign: 'center', color: '#c9c3df' }}>
          <Loader2 className="spin" size={24} />
          <p>Checking your session...</p>
        </div>
      </main>
    )
  }

  if (!authenticated) {
    return (
      <Auth
        onAuthenticated={(email) => {
          setUserEmail(email)
          setAuthenticated(true)
          setLinks([])
        }}
      />
    )
  }

  const totalClicks = links.reduce(
    (total, link) => total + link.clicks,
    0
  )

  const filteredLinks = links.filter((link) =>
    `${link.short_code} ${link.long_url}`.toLowerCase().includes(search.toLowerCase())
  )

  const navigation = [
    { name: 'Overview', icon: BarChart3 },
    { name: 'My links', icon: Link2 },
    { name: 'Analytics', icon: Activity },
  ]

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <a className="brand" href="#" onClick={() => setActivePage('Overview')}>
          <span className="brand-mark"><Link2 size={21} /></span>
          <span>link<span className="brand-light">forge</span></span>
        </a>

        <div className="workspace-label">WORKSPACE</div>
        <button className="workspace-switch">
          <span className="workspace-avatar">K</span>
          <span className="workspace-name">
            <strong>Personal workspace</strong>
            <small>Free plan</small>
          </span>
          <ChevronDown size={15} />
        </button>

        <div className="nav-label">MENU</div>
        <nav className="side-nav">
          {navigation.map(({ name, icon: Icon }) => (
            <button
              key={name}
              className={`nav-item ${activePage === name ? 'active' : ''}`}
              onClick={() => setActivePage(name)}
            >
              <Icon size={18} />
              <span>{name}</span>
              {name === 'My links' && links.length > 0 && (
                <span className="nav-count">{links.length}</span>
              )}
            </button>
          ))}
        </nav>

        <div className="sidebar-bottom">
          <div className="upgrade-card">
            <span className="upgrade-icon"><Sparkles size={17} /></span>
            <strong>Make every link count.</strong>
            <p>Build a smarter way to manage your links.</p>
            <span className="upgrade-caption">More features coming soon</span>
          </div>
          <button className="nav-item"><Settings2 size={18} /><span>Settings</span></button>
          <button className="nav-item"><CircleHelp size={18} /><span>Help & support</span></button>
          <div className="profile-row">
            <div className="profile-avatar">K</div>
            <div className="profile-info">
              <strong>My account</strong>
              <small>{userEmail}</small>
            </div>
            <button className="signout-button" onClick={handleLogout} title="Sign out">
              <LogOut size={15} />
              <span>Sign out</span>
            </button>
          </div>
        </div>
      </aside>

      <main className="main-content">
        <header className="topbar">
          <div className="breadcrumb">Workspace <span>/</span> <strong>{activePage}</strong></div>
          <div className="topbar-right">
            <span className="system-status"><span className="status-dot" /> Local environment</span>
            <button className="icon-button" aria-label="Help"><CircleHelp size={18} /></button>
            <div className="top-avatar">{userEmail.charAt(0).toUpperCase() || 'U'}</div>
          </div>
        </header>

        <div className="page-content">
          <section className="welcome-row">
            <div>
              <div className="eyebrow"><Sparkles size={13} /> YOUR LINK WORKSPACE</div>
              <h1>{activePage === 'Overview' ? 'Good things start with a link.' : activePage}</h1>
              <p className="page-subtitle">
                {activePage === 'Overview'
                  ? 'Create, organize and keep track of your short links.'
                  : activePage === 'My links'
                    ? 'All the short links saved to your account.'
                    : 'Understand how your links are performing.'}
              </p>
            </div>
            <div className="date-chip"><Globe2 size={15} /> Your workspace</div>
          </section>

          <section className="stats-grid">
            <article className="stat-card">
              <div className="stat-top"><span>Total links</span><span className="stat-icon purple"><Link2 size={17} /></span></div>
              <div className="stat-value">{links.length}</div>
              <div className="stat-foot">Saved to your account</div>
            </article>
            <article className="stat-card">
              <div className="stat-top"><span>Total clicks</span><span className="stat-icon blue"><Activity size={17} /></span></div>
              <div className="stat-value">{totalClicks.toLocaleString()}</div>
              <div className="stat-foot">Actual clicks recorded by your backend</div>
              <button className="view-all" onClick={refreshAnalytics} disabled={refreshing} style={{ marginTop: "12px" }}>
                {refreshing ? "Refreshing..." : "Refresh analytics"}
              </button>
            </article>
            <article className="stat-card">
              <div className="stat-top"><span>Link reliability</span><span className="stat-icon green"><ShieldCheck size={17} /></span></div>
              <div className="stat-value">API</div>
              <div className="stat-foot">Backend API connected</div>
            </article>
          </section>

          {analyticsError && <div className="message error-message">{analyticsError}</div>}

          <section className="create-card">
            <div className="create-heading">
              <div className="create-icon"><Zap size={19} /></div>
              <div>
                <h2>Create a short link</h2>
                <p>Turn a long URL into something easy to share.</p>
              </div>
              <span className="instant-tag">QUICK CREATE</span>
            </div>

            <form onSubmit={createLink}>
              <label htmlFor="long-url">Destination URL</label>
              <div className="url-input-wrap">
                <Globe2 size={18} />
                <input
                  id="long-url"
                  type="url"
                  placeholder="https://example.com/your/very/long/url"
                  value={longUrl}
                  onChange={(event) => setLongUrl(event.target.value)}
                  required
                />
              </div>

              <div className="form-bottom">
                <div className="alias-field">
                  <label htmlFor="custom-code">Custom alias <span>(optional)</span></label>
                  <div className="alias-input-wrap">
                    <span>linkforge /</span>
                    <input
                      id="custom-code"
                      type="text"
                      placeholder="my-link"
                      value={customCode}
                      onChange={(event) => setCustomCode(event.target.value)}
                      minLength={3}
                      maxLength={30}
                      pattern="[A-Za-z0-9_-]+"
                      title="Use letters, numbers, underscores or hyphens."
                    />
                  </div>
                </div>
                <button className="create-button" type="submit" disabled={loading}>
                  {loading ? <Loader2 className="spin" size={17} /> : <Plus size={18} />}
                  {loading ? 'Creating...' : 'Create short link'}
                  {!loading && <ArrowUpRight size={16} />}
                </button>
              </div>
            </form>

            {error && <div className="message error-message">{error}</div>}
            {createdUrl && (
              <div className="message success-message">
                <div><Check size={17} /><span><strong>Your link is ready</strong><small>{createdUrl}</small></span></div>
                <button onClick={() => copyLink(createdUrl)} className="copy-result">
                  {copied ? <Check size={16} /> : <Copy size={16} />}
                  {copied ? 'Copied' : 'Copy link'}
                </button>
              </div>
            )}
          </section>

          <section className="links-section">
            <div className="section-heading">
              <div>
                <h2>{activePage === 'Analytics' ? 'Activity overview' : 'Your recent links'}</h2>
                <p>{activePage === 'Analytics' ? 'Daily click activity across your links.' : 'Manage the links you have created.'}</p>
              </div>
              <button className="view-all" onClick={() => setActivePage('My links')}>
                View all links <ArrowUpRight size={15} />
              </button>
            </div>

            {activePage === 'Analytics' && (
              <div style={{
                background: '#fff',
                border: '1px solid #e8e8ef',
                borderRadius: '14px',
                padding: '20px',
                marginBottom: '24px',
              }}>
                <div style={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  gap: '12px',
                  flexWrap: 'wrap',
                  marginBottom: '20px',
                }}>
                  <div>
                    <h3 style={{ margin: 0 }}>Daily clicks</h3>
                    <p style={{ margin: '5px 0 0', color: '#777' }}>
                      Recorded redirect events
                    </p>
                  </div>
                  <div style={{ display: 'flex', gap: '8px' }}>
                    <select
                      value={periodDays}
                      onChange={(event) => setPeriodDays(Number(event.target.value))}
                      style={{
                        padding: '8px 12px',
                        border: '1px solid #ddd',
                        borderRadius: '8px',
                        background: '#fff',
                      }}
                    >
                      <option value={7}>Last 7 days</option>
                      <option value={30}>Last 30 days</option>
                    </select>
                    <button
                      className="view-all"
                      onClick={refreshAnalytics}
                      disabled={refreshing || links.length === 0}
                    >
                      {refreshing ? 'Loading...' : 'Refresh'}
                    </button>
                  </div>
                </div>

                {dailyClicks.length > 0 ? (
                  <div style={{ width: '100%', height: 280 }}>
                    <ResponsiveContainer width="100%" height="100%">
                      <AreaChart data={dailyClicks}>
                        <defs>
                          <linearGradient id="clickGradient" x1="0" y1="0" x2="0" y2="1">
                            <stop offset="5%" stopColor="#7966e8" stopOpacity={0.3} />
                            <stop offset="95%" stopColor="#7966e8" stopOpacity={0.02} />
                          </linearGradient>
                        </defs>
                        <CartesianGrid strokeDasharray="3 3" stroke="#ececf2" />
                        <XAxis
                          dataKey="date"
                          tickFormatter={(value: string) => value.slice(5)}
                          tick={{ fontSize: 12 }}
                        />
                        <YAxis allowDecimals={false} tick={{ fontSize: 12 }} />
                        <Tooltip
                          labelFormatter={(value) => `Date: ${value}`}
                          formatter={(value) => [value, 'Clicks']}
                        />
                        <Area
                          type="monotone"
                          dataKey="clicks"
                          stroke="#7966e8"
                          strokeWidth={2}
                          fill="url(#clickGradient)"
                        />
                      </AreaChart>
                    </ResponsiveContainer>
                  </div>
                ) : (
                  <div className="empty-state">
                    <strong>No analytics loaded yet</strong>
                    <p>Create a link, then select Refresh to load its recorded clicks.</p>
                  </div>
                )}
              </div>
            )}

            <div className="table-toolbar">
              <div className="search-box">
                <Search size={16} />
                <input
                  value={search}
                  onChange={(event) => setSearch(event.target.value)}
                  placeholder="Search your links..."
                />
              </div>
              <span className="results-count">{filteredLinks.length} links</span>
            </div>

            <div className="links-table">
              <div className="table-header">
                <span>SHORT LINK</span><span>DESTINATION</span><span>CLICKS</span><span>ACTION</span>
              </div>
              {filteredLinks.length === 0 ? (
                <div className="empty-state">
                  <div className="empty-icon"><Link2 size={23} /></div>
                  <strong>No links yet</strong>
                  <p>Your created links will appear here. Start by shortening your first URL above.</p>
                </div>
              ) : (
                filteredLinks.map((link) => (
                  <div className="table-row" key={link.short_code}>
                    <div className="short-cell">
                      <span className="link-symbol"><Link2 size={15} /></span>
                      <strong>{link.short_code}</strong>
                    </div>
                    <div className="destination-cell" title={link.long_url}>{link.long_url}</div>
                    <div className="click-cell">{link.clicks}</div>
                    <div className="action-cell">
                      <button title="Copy short link" onClick={() => copyLink(link.short_url)}><Copy size={15} /></button>
                      <a title="Open short link" href={link.short_url} target="_blank" rel="noreferrer"><ExternalLink size={15} /></a>
                    </div>
                  </div>
                ))
              )}
            </div>
          </section>

          <footer className="footer">
            <span>© 2026 LinkForge</span>
            <span>Built with care for reliable links <span className="footer-heart">✦</span></span>
          </footer>
        </div>
      </main>
    </div>
  )
}

export default App
