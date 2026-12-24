import { BarChart3, Bookmark, Download, FileInput, GitMerge, ListOrdered, ListVideo, MessageSquare, Moon, Search, Settings, Sun, Tv, UserCheck } from 'lucide-react'
import { useEffect, useLayoutEffect, useRef, type ReactNode } from 'react'
import { NavLink, Outlet, useLocation, useNavigationType } from 'react-router'
import type { Platform } from '../api/types'
import { updateAppearance, useResolvedTheme } from '../lib/appearance'
import { accountSelection, useFilters, useSidebarSearch } from '../state/filters'
import { useAccounts, useJobs, useStatus } from '../state/queries'
import { DateField } from './DateField'

/** A running download's percentage, visible from every page. */
function DownloadBadge() {
  const jobs = useJobs()
  const running = (jobs.data ?? []).find((j) => (j.kind === 'details' || j.kind === 'images') && (j.state === 'running' || j.state === 'queued'))
  if (!running) return null
  const value = running.total ? Math.floor((running.done / running.total) * 100) : 0
  return <span className="badge accent num" title={running.message ?? 'Download running'} aria-label={`Download ${value}% done`}>{value}%</span>
}

function NavItem({ to, search, icon, children, badge }: { to: string; search: string; icon: ReactNode; children: ReactNode; badge?: ReactNode }) {
  return (
    <NavLink to={{ pathname: to, search }} end={to === '/'} className={({ isActive }) => `nav-link${isActive ? ' active' : ''}`}>
      {icon}<span>{children}</span>{badge}
    </NavLink>
  )
}

export function Shell() {
  const { pathname } = useLocation()
  const sidebarSearch = useSidebarSearch()
  const navigation = useNavigationType()
  const previousPath = useRef(pathname)
  useLayoutEffect(() => {
    if (previousPath.current !== pathname && navigation !== 'POP') window.scrollTo(0, 0)
    previousPath.current = pathname
  }, [pathname, navigation])
  const theme = useResolvedTheme()
  const toggle = () => void updateAppearance({ settings: { mode: theme === 'dark' ? 'light' : 'dark' } })
  const status = useStatus()
  useEffect(() => {
    if (status.data?.timezone) document.documentElement.dataset.tz = status.data.timezone
  }, [status.data?.timezone])
  const pending = status.data?.pending_pairs ?? 0
  return (
    <div className="shell">
      <aside className="sidebar glide" aria-label="Main navigation">
        <div className="brand">
          <svg viewBox="0 0 32 32" aria-hidden="true" focusable="false">
            <rect width="32" height="32" rx="8" fill="var(--t-accent)" />
            <rect x="7" y="9" width="18" height="14" rx="3" fill="none" stroke="var(--t-on-accent)" strokeWidth="2" />
            <path d="M14 13.2v5.6l4.8-2.8z" fill="var(--t-on-accent)" />
          </svg>
          YouTube Memoir
        </div>
        <nav className="nav-group" aria-label="Insights">
          <div className="nav-title">Insights</div>
          <NavItem to="/" search={sidebarSearch('/', true)} icon={<BarChart3 />}>Overview</NavItem>
          <NavItem to="/videos" search={sidebarSearch('/videos', true)} icon={<ListVideo />}>Videos</NavItem>
          <NavItem to="/channels" search={sidebarSearch('/channels', true)} icon={<Tv />}>Channels</NavItem>
          <NavItem to="/searches" search={sidebarSearch('/searches', true)} icon={<Search />}>Searches</NavItem>
        </nav>
        <nav className="nav-group" aria-label="Your lists">
          <div className="nav-title">Your lists</div>
          <NavItem to="/playlists" search={sidebarSearch('/playlists', true)} icon={<ListOrdered />}>Playlists</NavItem>
          <NavItem to="/subscriptions" search={sidebarSearch('/subscriptions', true)} icon={<UserCheck />}>Subscriptions</NavItem>
          <NavItem to="/comments" search={sidebarSearch('/comments', true)} icon={<MessageSquare />}>Comments</NavItem>
          <NavItem to="/saved" search={sidebarSearch('/saved', true)} icon={<Bookmark />}>Clips and more</NavItem>
        </nav>
        <nav className="nav-group" aria-label="Library">
          <div className="nav-title">Library</div>
          <NavItem to="/imports" search={sidebarSearch('/imports')} icon={<FileInput />}>Imports and accounts</NavItem>
          <NavItem to="/review" search={sidebarSearch('/review')} icon={<GitMerge />} badge={pending ? <span className="badge accent">{pending}</span> : undefined}>Duplicate review</NavItem>
          <NavItem to="/downloads" search={sidebarSearch('/downloads')} icon={<Download />} badge={<DownloadBadge />}>Downloads</NavItem>
          <NavItem to="/settings" search={sidebarSearch('/settings')} icon={<Settings />}>Settings</NavItem>
        </nav>
        <div className="sidebar-foot">
          <button className="btn ghost small" onClick={toggle} aria-label={`Switch to ${theme === 'dark' ? 'light' : 'dark'} mode`}>
            {theme === 'dark' ? <Sun /> : <Moon />}{theme === 'dark' ? 'Light mode' : 'Dark mode'}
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
export function FilterBar({ showPlatform = true, showPeriod = true, showAds = true }: { showPlatform?: boolean; showPeriod?: boolean; showAds?: boolean }) {
  const bar = useRef<HTMLDivElement>(null)
  useLayoutEffect(() => {
    const node = bar.current
    const page = node?.closest<HTMLElement>('.page')
    if (!node || !page) return
    const updateHeight = () => page.style.setProperty('--filterbar-height', `${node.offsetHeight}px`)
    updateHeight()
    const observer = new ResizeObserver(updateHeight)
    observer.observe(node)
    return () => { observer.disconnect(); page.style.removeProperty('--filterbar-height') }
  }, [])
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
  const selection = accountSelection(filters, accounts.map((a) => a.id))
  return (
    <div className="filterbar" ref={bar} role="search" aria-label="Filters">
      <div className="group accounts" role="group" aria-label="Accounts">
        <span className="label">Accounts</span>
        <button className="chip" aria-pressed={selection.all} onClick={() => update(selection.toggleAll())}
          title={selection.all ? 'Deselect every account' : 'Select every account'}>All</button>
        {accounts.map((a) => (
          <button key={a.id} className="chip" aria-pressed={selection.isSelected(a.id)} onClick={() => update(selection.toggle(a.id))}
            data-tooltip={a.label} data-tooltip-color={colorFor(a.id)}>
            <span className="dot" style={{ background: colorFor(a.id) }} />{a.label}
          </button>
        ))}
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
      {showPeriod && (
        <div className="group" role="group" aria-label="Period">
          <span className="label">Period</span>
          <div className="seg">
            {PRESETS.map((p) => <button key={p.label} aria-pressed={presetActive(p.days)} onClick={() => applyPreset(p.days)}>{p.label}</button>)}
          </div>
          <span className="date-range">
            <DateField label="From" boundary="start" value={filters.start ?? ''} onChange={(day) => update({ start: day || null })} />
            <span className="muted" aria-hidden="true">to</span>
            <DateField label="To" boundary="end" value={filters.end ?? ''} onChange={(day) => update({ end: day || null })} />
          </span>
        </div>
      )}
      {showAds && <label className="check"><input type="checkbox" role="switch" className="switch" checked={filters.ads} onChange={(e) => update({ ads: e.target.checked })} />Include ads</label>}
    </div>
  )
}
