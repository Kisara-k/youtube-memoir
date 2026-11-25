import { BarChart3, Download, FileInput, GitMerge, ListVideo, Moon, Search, Settings, Sun, Tv } from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'
import { NavLink, Outlet } from 'react-router'
import type { Platform } from '../api/types'
import { useFilters, useFilterSearch } from '../state/filters'
import { useAccounts, useJobs, useStatus } from '../state/queries'

/** A running download's percentage, visible from every page. */
function DownloadBadge() {
  const jobs = useJobs()
  const running = (jobs.data ?? []).find((j) => (j.kind === 'details' || j.kind === 'images') && (j.state === 'running' || j.state === 'queued'))
  if (!running) return null
  const value = running.total ? Math.floor((running.done / running.total) * 100) : 0
  return <span className="badge accent num" title={running.message ?? 'Download running'} aria-label={`Download ${value}% done`}>{value}%</span>
}

function useTheme(): [string, () => void] {
  const [theme, setTheme] = useState(() => document.documentElement.dataset.theme || 'dark')
  useEffect(() => {
    document.documentElement.dataset.theme = theme
    try { localStorage.setItem('memoir-theme', theme) } catch { /* storage unavailable */ }
  }, [theme])
  return [theme, () => setTheme((t) => (t === 'dark' ? 'light' : 'dark'))]
}

function NavItem({ to, icon, children, badge, keep }: { to: string; icon: ReactNode; children: ReactNode; badge?: ReactNode; keep?: boolean }) {
  const search = useFilterSearch()
  return (
    <NavLink to={keep ? `${to}${search}` : to} end={to === '/'} className={({ isActive }) => `nav-link${isActive ? ' active' : ''}`}>
      {icon}<span>{children}</span>{badge}
    </NavLink>
  )
}

export function Shell() {
  const [theme, toggle] = useTheme()
  const status = useStatus()
  useEffect(() => {
    if (status.data?.timezone) document.documentElement.dataset.tz = status.data.timezone
  }, [status.data?.timezone])
  const pending = status.data?.pending_pairs ?? 0
  return (
    <div className="shell">
      <aside className="sidebar" aria-label="Main navigation">
        <div className="brand"><img src="/favicon.svg" alt="" />YouTube Memoir</div>
        <nav className="nav-group" aria-label="Insights">
          <div className="nav-title">Insights</div>
          <NavItem to="/" icon={<BarChart3 />} keep>Overview</NavItem>
          <NavItem to="/videos" icon={<ListVideo />} keep>Videos</NavItem>
          <NavItem to="/channels" icon={<Tv />} keep>Channels</NavItem>
          <NavItem to="/searches" icon={<Search />} keep>Searches</NavItem>
        </nav>
        <nav className="nav-group" aria-label="Library">
          <div className="nav-title">Library</div>
          <NavItem to="/imports" icon={<FileInput />}>Imports and accounts</NavItem>
          <NavItem to="/review" icon={<GitMerge />} badge={pending ? <span className="badge accent">{pending}</span> : undefined}>Duplicate review</NavItem>
          <NavItem to="/downloads" icon={<Download />} badge={<DownloadBadge />}>Downloads</NavItem>
          <NavItem to="/settings" icon={<Settings />}>Settings</NavItem>
        </nav>
        <div className="sidebar-foot">
          <button className="btn ghost small" onClick={toggle} aria-label={`Switch to ${theme === 'dark' ? 'light' : 'dark'} theme`}>
            {theme === 'dark' ? <Sun /> : <Moon />}{theme === 'dark' ? 'Light theme' : 'Dark theme'}
          </button>
        </div>
      </aside>
      <main className="main"><Outlet /></main>
    </div>
  )
}

export function PageHead({ title, sub, actions, crumbs }: { title: ReactNode; sub?: ReactNode; actions?: ReactNode; crumbs?: ReactNode }) {
  useEffect(() => {
    if (typeof title === 'string') document.title = `${title} | YouTube Memoir`
  }, [title])
  return (
    <header className="page-head">
      <div>
        {crumbs && <div className="crumbs">{crumbs}</div>}
        <h1>{title}</h1>
        {sub && <div className="sub">{sub}</div>}
      </div>
      {actions && <div className="row">{actions}</div>}
    </header>
  )
}

const PRESETS: { label: string; days: number | null }[] = [
  { label: 'All time', days: null },
  { label: '30 days', days: 30 },
  { label: '12 months', days: 365 },
]

/** Shared filters: accounts, period, platform and ads, in one row above the content. */
export function FilterBar({ showPlatform = true }: { showPlatform?: boolean }) {
  const [filters, update] = useFilters()
  const { accounts, colorFor } = useAccounts()
  const status = useStatus()
  const last = status.data?.bounds.last
  const presetActive = (days: number | null) => {
    if (days === null) return !filters.start && !filters.end
    if (!last || filters.end) return false
    const d = new Date(`${last}T00:00:00Z`)
    d.setUTCDate(d.getUTCDate() - days + 1)
    return filters.start === d.toISOString().slice(0, 10)
  }
  const applyPreset = (days: number | null) => {
    if (days === null || !last) return update({ start: null, end: null })
    const d = new Date(`${last}T00:00:00Z`)
    d.setUTCDate(d.getUTCDate() - days + 1)
    update({ start: d.toISOString().slice(0, 10), end: null })
  }
  const toggleAccount = (id: number) => {
    const set = new Set(filters.accounts)
    if (set.has(id)) set.delete(id)
    else set.add(id)
    update({ accounts: [...set] })
  }
  return (
    <div className="filterbar" role="search" aria-label="Filters">
      <div className="group" role="group" aria-label="Accounts">
        <span className="label">Accounts</span>
        <button className="chip" aria-pressed={filters.accounts.length === 0} onClick={() => update({ accounts: [] })}>All</button>
        {accounts.map((a) => (
          <button key={a.id} className="chip" aria-pressed={filters.accounts.includes(a.id)} onClick={() => toggleAccount(a.id)}>
            <span className="dot" style={{ background: colorFor(a.id) }} />{a.label}
          </button>
        ))}
      </div>
      <div className="group" role="group" aria-label="Period">
        <span className="label">Period</span>
        <div className="seg">
          {PRESETS.map((p) => <button key={p.label} aria-pressed={presetActive(p.days)} onClick={() => applyPreset(p.days)}>{p.label}</button>)}
        </div>
        <input className="input date" type="date" aria-label="From" value={filters.start ?? ''} onChange={(e) => update({ start: e.target.value || null })} />
        <span className="muted" aria-hidden="true">to</span>
        <input className="input date" type="date" aria-label="To" value={filters.end ?? ''} onChange={(e) => update({ end: e.target.value || null })} />
      </div>
      {showPlatform && (
        <div className="group" role="group" aria-label="Platform">
          <div className="seg">
            {(['all', 'youtube', 'music'] as Platform[]).map((p) => (
              <button key={p} aria-pressed={filters.platform === p} onClick={() => update({ platform: p })}>
                {p === 'all' ? 'All' : p === 'youtube' ? 'YouTube' : 'Music'}
              </button>
            ))}
          </div>
        </div>
      )}
      <label className="check"><input type="checkbox" checked={filters.ads} onChange={(e) => update({ ads: e.target.checked })} />Include ads</label>
    </div>
  )
}
