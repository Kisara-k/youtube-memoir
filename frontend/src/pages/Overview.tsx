import { useQuery } from '@tanstack/react-query'
import { FileInput } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'
import { api, qs } from '../api/client'
import type { ChannelRow, HeatCell, Overview as OverviewData, Page, SearchRow, SeriesPoint, VideoRow } from '../api/types'
import { ActivityChart, Heatmap, type Granularity } from '../components/charts'
import { FilterBar, PageHead } from '../components/layout'
import { Avatar, Empty, ErrorBox, Skeleton } from '../components/ui'
import { useAccounts, useStatus } from '../state/queries'
import { blobUrl, fmtDay, fmtNumber, ytThumb } from '../lib/format'
import { useFilters, useFilterSearch } from '../state/filters'

type Metric = 'watch' | 'search'

export function Overview() {
  const [filters] = useFilters()
  const search = useFilterSearch()
  const status = useStatus()
  const [metric, setMetric] = useState<Metric>('watch')
  const [granularity, setGranularity] = useState<Granularity>('month')
  const overview = useQuery({ queryKey: ['overview', filters], queryFn: () => api.get<OverviewData>(`/api/overview${qs(filters)}`) })
  const series = useQuery({
    queryKey: ['timeline', filters, metric, granularity],
    queryFn: () => api.get<SeriesPoint[]>(`/api/timeline${qs(filters, { kind: metric, granularity })}`),
  })
  const heat = useQuery({ queryKey: ['heatmap', filters, metric], queryFn: () => api.get<HeatCell[]>(`/api/heatmap${qs(filters, { kind: metric })}`) })
  // Top lists load in parallel with the totals (each request runs on its own connection).
  const topVideos = useQuery({ queryKey: ['top-videos', filters], queryFn: () => api.get<Page<VideoRow>>(`/api/videos${qs(filters, { page_size: 10 })}`) })
  const topChannels = useQuery({ queryKey: ['top-channels', filters], queryFn: () => api.get<Page<ChannelRow>>(`/api/channels${qs(filters, { page_size: 10 })}`) })
  const topSearches = useQuery({ queryKey: ['top-searches', filters], queryFn: () => api.get<Page<SearchRow>>(`/api/searches${qs(filters, { page_size: 10 })}`) })
  const tv = topVideos.data?.rows
  const tc = topChannels.data?.rows
  const ts = topSearches.data?.rows
  const { colorFor } = useAccounts()

  if (status.data && status.data.accounts === 0) {
    return (
      <div className="page">
        <PageHead title="Overview" />
        <div className="card">
          <Empty title="No history imported yet" icon={<FileInput />}>
            <p>Import your Google Takeout archives to see your watch and search history here.</p>
            <Link className="btn primary" to="/imports">Import archives</Link>
          </Empty>
        </div>
      </div>
    )
  }

  const t = overview.data?.totals
  const kpis: { key: string; label: string; value: string; note?: string; metric?: Metric }[] = t ? [
    { key: 'w', label: 'Watches', value: fmtNumber(t.watches), note: t.music_watches ? `${fmtNumber(t.music_watches)} on Music` : undefined, metric: 'watch' },
    { key: 'v', label: 'Videos', value: fmtNumber(t.videos), note: `${fmtNumber(t.rewatched_videos)} rewatched` },
    { key: 'c', label: 'Channels', value: fmtNumber(t.channels) },
    { key: 's', label: 'Searches', value: fmtNumber(t.searches), note: `${fmtNumber(t.terms)} distinct terms`, metric: 'search' },
    { key: 'd', label: 'Active days', value: fmtNumber(t.active_days) },
    { key: 'r', label: 'Period', value: t.first_day ? fmtDay(t.first_day).replace(/^\d+ /, '') : 'None', note: t.last_day ? `to ${fmtDay(t.last_day)}` : undefined },
  ] : []

  return (
    <div className="page">
      <PageHead title="Overview" sub={status.data ? `${status.data.accounts} accounts, times in ${status.data.timezone}` : undefined} />
      <FilterBar />
      {overview.error && <ErrorBox error={overview.error} />}
      <section className="card" aria-label="Activity">
        <div className="kpis">
          {!t && Array.from({ length: 6 }, (_, i) => <div key={i} className="kpi"><Skeleton height={14} width="60%" /><div style={{ height: 6 }} /><Skeleton height={24} width="70%" /></div>)}
          {kpis.map((k) => (
            k.metric ? (
              <button key={k.key} className={`kpi${metric === k.metric ? ' on' : ''}`} onClick={() => setMetric(k.metric!)} aria-pressed={metric === k.metric}
                title={`Chart ${k.label.toLowerCase()}`}>
                <div className="label">{k.label}</div><div className="value">{k.value}</div>{k.note && <div className="note">{k.note}</div>}
              </button>
            ) : (
              <div key={k.key} className="kpi"><div className="label">{k.label}</div><div className="value">{k.value}</div>{k.note && <div className="note">{k.note}</div>}</div>
            )
          ))}
        </div>
        <div className="card-head">
          <h2>{metric === 'watch' ? 'Watches' : 'Searches'} over time</h2>
          <div className="seg" role="group" aria-label="Granularity">
            {(['day', 'week', 'month', 'year'] as Granularity[]).map((g) => (
              <button key={g} aria-pressed={granularity === g} onClick={() => setGranularity(g)}>{g[0].toUpperCase() + g.slice(1)}</button>
            ))}
          </div>
        </div>
        {series.data ? <ActivityChart data={series.data} granularity={granularity} unit={metric === 'watch' ? 'watches' : 'searches'} /> : <Skeleton height={240} />}
      </section>

      <div className="grid-2">
        <section className="card" aria-label="Top videos">
          <div className="card-head"><h2>Most watched videos</h2><Link className="hint" to={`/videos${search}`}>All videos</Link></div>
          <div className="rank">
            <div className="rank-head"><span>Video</span><span>Watches</span></div>
            {!tv && <Skeleton height={200} />}
            {tv?.map((v) => (
              <Link key={v.video_id} to={`/videos/${v.video_id}${search}`} className="rank-row">
                <span className="fill" style={{ width: `${(v.watches / tv[0].watches) * 100}%` }} />
                <img className="thumb-xs" src={v.archived?.main ? blobUrl(v.archived.main) : ytThumb(v.video_id)} alt="" loading="lazy" />
                <span className="label" title={v.title ?? v.video_id}>{v.title ?? v.video_id}</span>
                <span className="value">{fmtNumber(v.watches)}</span>
              </Link>
            ))}
            {tv && !tv.length && <div className="muted">No watches in this selection.</div>}
          </div>
        </section>
        <section className="card" aria-label="Top channels">
          <div className="card-head"><h2>Most watched channels</h2><Link className="hint" to={`/channels${search}`}>All channels</Link></div>
          <div className="rank">
            <div className="rank-head"><span>Channel</span><span>Watches</span></div>
            {!tc && <Skeleton height={200} />}
            {tc?.map((c) => (
              <Link key={c.channel_id} to={`/channels/${c.channel_id}${search}`} className="rank-row">
                <span className="fill" style={{ width: `${(c.watches / tc[0].watches) * 100}%` }} />
                <Avatar name={c.name} src={c.archived?.avatar ? blobUrl(c.archived.avatar) : c.avatar_url} />
                <span className="label">{c.name ?? c.channel_id}</span>
                <span className="muted num" style={{ fontSize: 12 }}>{fmtNumber(c.videos)} videos</span>
                <span className="value">{fmtNumber(c.watches)}</span>
              </Link>
            ))}
            {tc && !tc.length && <div className="muted">No channel information in this selection.</div>}
          </div>
        </section>
        <section className="card" aria-label="Top searches">
          <div className="card-head"><h2>Top searches</h2><Link className="hint" to={`/searches${search}`}>All searches</Link></div>
          <div className="rank">
            <div className="rank-head"><span>Search term</span><span>Times</span></div>
            {!ts && <Skeleton height={200} />}
            {ts?.map((s) => (
              <Link key={s.term} to={`/searches?q=${encodeURIComponent(s.term)}`} className="rank-row">
                <span className="fill" style={{ width: `${(s.count / ts[0].count) * 100}%` }} />
                <span className="label">{s.term}</span>
                <span className="value">{fmtNumber(s.count)}</span>
              </Link>
            ))}
            {ts && !ts.length && <div className="muted">No searches in this selection.</div>}
          </div>
        </section>
        <section className="card" aria-label="Accounts">
          <div className="card-head"><h2>Accounts</h2><span className="hint">Watches and searches in this selection</span></div>
          <div className="rank">
            <div className="rank-head"><span>Account</span><span>Watches</span></div>
            {overview.data?.per_account.map((a) => {
              const max = Math.max(...overview.data!.per_account.map((x) => x.watches), 1)
              return (
                <div key={a.account_id} className="rank-row">
                  <span className="fill" style={{ width: `${(a.watches / max) * 100}%` }} />
                  <span className="dot" style={{ background: colorFor(a.account_id) }} />
                  <span className="label">{a.label}</span>
                  <span className="muted num" style={{ fontSize: 12 }}>{fmtNumber(a.searches)} searches, {fmtDay(a.first_day)} to {fmtDay(a.last_day)}</span>
                  <span className="value">{fmtNumber(a.watches)}</span>
                </div>
              )
            })}
          </div>
        </section>
      </div>
      <section className="card" aria-label="Weekday and hour">
        <div className="card-head"><h2>When you {metric === 'watch' ? 'watch' : 'search'}</h2><span className="hint">Weekday by hour, {status.data?.timezone}</span></div>
        {heat.data ? <Heatmap cells={heat.data} unit={metric === 'watch' ? 'watches' : 'searches'} /> : <Skeleton height={200} />}
      </section>
    </div>
  )
}
