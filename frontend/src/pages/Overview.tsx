import { keepPreviousData, useInfiniteQuery, useQuery } from '@tanstack/react-query'
import { FileInput } from 'lucide-react'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { Link } from 'react-router'
import { api, qs } from '../api/client'
import type { ChannelRow, Filters, HeatCell, Overview as OverviewData, Page, SearchRow, SeriesPoint, VideoRow } from '../api/types'
import { ActivityChart, Heatmap, type Granularity } from '../components/charts'
import { FilterBar, PageHead } from '../components/layout'
import { Avatar, Empty, ErrorBox, Ph, Skeleton } from '../components/ui'
import { blobUrl, fmtDay, fmtNumber, ytThumb } from '../lib/format'
import { useFilters, useFilterSearch } from '../state/filters'
import { useAccounts, useStatus } from '../state/queries'

type Metric = 'watch' | 'search'

const RANK_PAGE = 25

/** A ranked list loaded page by page as it scrolls (videos, channels or search terms). */
function useRanked<T>(key: string, path: string, filters: Filters) {
  return useInfiniteQuery({
    queryKey: [key, filters],
    queryFn: ({ pageParam }) => api.get<Page<T>>(`${path}${qs(filters, { page: pageParam, page_size: RANK_PAGE })}`),
    initialPageParam: 1,
    getNextPageParam: (last) => (last.page * last.page_size < last.total ? last.page + 1 : undefined),
    placeholderData: keepPreviousData,
  })
}

/**
 * Fixed-height list that scrolls inside its card (header row stays put) and asks for the next page
 * shortly before the end. Loading, empty and updating states keep the same height.
 */
function RankList({ label, head, value, rows, stale, more, onMore, resetKey, emptyText, children }: {
  label: string; head: string; value: string; rows: number | undefined; stale?: boolean; more?: boolean
  onMore?: () => void; resetKey: string; emptyText: string; children: ReactNode
}) {
  const box = useRef<HTMLDivElement>(null)
  const end = useRef<HTMLDivElement>(null)
  useEffect(() => { box.current?.scrollTo({ top: 0 }) }, [resetKey])
  useEffect(() => {
    if (!more || !onMore || !end.current) return
    const io = new IntersectionObserver(([e]) => { if (e.isIntersecting) onMore() }, { root: box.current, rootMargin: '0px 0px 240px 0px' })
    io.observe(end.current)
    return () => io.disconnect()
  }, [more, onMore])
  return (
    <div className={`rank rank-scroll${stale ? ' stale' : ''}`} ref={box} tabIndex={0} role="region" aria-label={label} aria-busy={rows === undefined || stale}>
      <div className="rank-head"><span>{head}</span><span>{value}</span></div>
      {rows === undefined && Array.from({ length: 10 }, (_, i) => <div key={i} className="rank-row"><Skeleton height={18} /></div>)}
      {children}
      {rows === 0 && <div className="rank-empty muted">{emptyText}</div>}
      {more && <div ref={end} className="rank-more muted">Loading more</div>}
    </div>
  )
}

export function Overview() {
  const [filters] = useFilters()
  const search = useFilterSearch()
  const status = useStatus()
  const [metric, setMetric] = useState<Metric>('watch')
  const [granularity, setGranularity] = useState<Granularity>('month')
  // Every query keeps showing its previous result while a filter change loads, so nothing on the
  // page collapses to a loading state and back.
  const keep = { placeholderData: keepPreviousData }
  const overview = useQuery({ queryKey: ['overview', filters], queryFn: () => api.get<OverviewData>(`/api/overview${qs(filters)}`), ...keep })
  const series = useQuery({
    queryKey: ['timeline', filters, metric, granularity],
    queryFn: () => api.get<SeriesPoint[]>(`/api/timeline${qs(filters, { kind: metric, granularity })}`), ...keep,
  })
  const heat = useQuery({ queryKey: ['heatmap', filters, metric], queryFn: () => api.get<HeatCell[]>(`/api/heatmap${qs(filters, { kind: metric })}`), ...keep })
  // Top lists load in parallel with the totals (each request runs on its own connection).
  const topVideos = useRanked<VideoRow>('top-videos', '/api/videos', filters)
  const topChannels = useRanked<ChannelRow>('top-channels', '/api/channels', filters)
  const topSearches = useRanked<SearchRow>('top-searches', '/api/searches', filters)
  const tv = topVideos.data?.pages.flatMap((p) => p.rows)
  const tc = topChannels.data?.pages.flatMap((p) => p.rows)
  const ts = topSearches.data?.pages.flatMap((p) => p.rows)
  const { colorFor, positionOf } = useAccounts()
  const resetKey = JSON.stringify(filters)
  const nextPage = (q: { isFetchingNextPage: boolean; hasNextPage: boolean; fetchNextPage: () => unknown }) => () => {
    if (q.hasNextPage && !q.isFetchingNextPage) q.fetchNextPage()
  }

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
  // The strip's shape is fixed; only values arrive later. Every tile keeps its note line.
  const kpis: { key: string; label: string; value?: string; note?: string; metric?: Metric }[] = [
    { key: 'w', label: 'Watches', value: t && fmtNumber(t.watches), note: t && (t.music_watches ? `${fmtNumber(t.music_watches)} of music videos` : 'No music videos'), metric: 'watch' },
    { key: 'v', label: 'Videos', value: t && fmtNumber(t.videos), note: t && `${fmtNumber(t.rewatched_videos)} rewatched` },
    { key: 'c', label: 'Channels', value: t && fmtNumber(t.channels), note: '' },
    { key: 's', label: 'Searches', value: t && fmtNumber(t.searches), note: t && `${fmtNumber(t.terms)} distinct terms`, metric: 'search' },
    { key: 'd', label: 'Active days', value: t && fmtNumber(t.active_days), note: '' },
    { key: 'r', label: 'Period', value: t && (t.first_day ? fmtDay(t.first_day).replace(/^\d+ /, '') : 'None'), note: t && (t.last_day ? `to ${fmtDay(t.last_day)}` : '') },
  ]
  const tile = (k: typeof kpis[number]) => (
    <>
      <div className="label">{k.label}</div>
      <div className="value">{k.value ?? <Ph width="4.5em" />}</div>
      <div className="note">{k.note === undefined ? <Ph width="7em" /> : k.note || ' '}</div>
    </>
  )
  const perAccount = overview.data ? [...overview.data.per_account].sort((a, b) => positionOf(a.account_id) - positionOf(b.account_id)) : undefined
  const maxAccount = Math.max(1, ...(perAccount ?? []).map((x) => x.watches))

  return (
    <div className="page">
      <PageHead title="Overview" sub={status.data ? `${status.data.accounts} accounts, times in ${status.data.timezone}` : <Ph width="16em" />} />
      <FilterBar />
      {overview.error && <ErrorBox error={overview.error} />}
      <section className="card" aria-label="Activity">
        <div className={`kpis${overview.isPlaceholderData ? ' stale' : ''}`}>
          {kpis.map((k) => (
            k.metric ? (
              <button key={k.key} className={`kpi${metric === k.metric ? ' on' : ''}`} onClick={() => setMetric(k.metric!)} aria-pressed={metric === k.metric}
                title={`Chart ${k.label.toLowerCase()}`}>{tile(k)}</button>
            ) : (
              <div key={k.key} className="kpi">{tile(k)}</div>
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
        <div className={series.isPlaceholderData ? 'stale' : undefined}>
          <ActivityChart data={series.data} granularity={granularity} unit={metric === 'watch' ? 'watches' : 'searches'} />
        </div>
      </section>

      <div className="grid-2">
        <section className="card" aria-label="Top videos">
          <div className="card-head"><h2>Most watched videos</h2><Link className="hint" to={`/videos${search}`}>All videos</Link></div>
          <RankList label="Most watched videos" head="Video" value="Watches" rows={tv?.length} stale={topVideos.isPlaceholderData}
            more={topVideos.hasNextPage} onMore={nextPage(topVideos)} resetKey={resetKey} emptyText="No watches in this selection.">
            {tv?.map((v) => (
              <Link key={v.video_id} to={`/videos/${v.video_id}${search}`} className="rank-row">
                <span className="fill" style={{ width: `${(v.watches / tv[0].watches) * 100}%` }} />
                <img className="thumb-xs" src={v.archived?.main ? blobUrl(v.archived.main) : ytThumb(v.video_id)} alt="" loading="lazy" />
                <span className="label" title={v.title ?? v.video_id}>{v.title ?? v.video_id}</span>
                <span className="value">{fmtNumber(v.watches)}</span>
              </Link>
            ))}
          </RankList>
        </section>
        <section className="card" aria-label="Top channels">
          <div className="card-head"><h2>Most watched channels</h2><Link className="hint" to={`/channels${search}`}>All channels</Link></div>
          <RankList label="Most watched channels" head="Channel" value="Watches" rows={tc?.length} stale={topChannels.isPlaceholderData}
            more={topChannels.hasNextPage} onMore={nextPage(topChannels)} resetKey={resetKey} emptyText="No channel information in this selection.">
            {tc?.map((c) => (
              <Link key={c.channel_id} to={`/channels/${c.channel_id}${search}`} className="rank-row">
                <span className="fill" style={{ width: `${(c.watches / tc[0].watches) * 100}%` }} />
                <Avatar name={c.name} src={c.archived?.avatar ? blobUrl(c.archived.avatar) : c.avatar_url} />
                <span className="label">{c.name ?? c.channel_id}</span>
                <span className="muted num" style={{ fontSize: 12 }}>{fmtNumber(c.videos)} videos</span>
                <span className="value">{fmtNumber(c.watches)}</span>
              </Link>
            ))}
          </RankList>
        </section>
        <section className="card" aria-label="Top searches">
          <div className="card-head"><h2>Top searches</h2><Link className="hint" to={`/searches${search}`}>All searches</Link></div>
          <RankList label="Top searches" head="Search term" value="Times" rows={ts?.length} stale={topSearches.isPlaceholderData}
            more={topSearches.hasNextPage} onMore={nextPage(topSearches)} resetKey={resetKey} emptyText="No searches in this selection.">
            {ts?.map((s) => (
              <Link key={s.term} to={`/searches?q=${encodeURIComponent(s.term)}`} className="rank-row">
                <span className="fill" style={{ width: `${(s.count / ts[0].count) * 100}%` }} />
                <span className="label">{s.term}</span>
                <span className="value">{fmtNumber(s.count)}</span>
              </Link>
            ))}
          </RankList>
        </section>
        <section className="card" aria-label="Accounts">
          <div className="card-head"><h2>Accounts</h2><span className="hint">Watches and searches in this selection</span></div>
          <RankList label="Accounts" head="Account" value="Watches" rows={perAccount?.length} stale={overview.isPlaceholderData}
            resetKey={resetKey} emptyText="No accounts selected.">
            {perAccount?.map((a) => (
              <div key={a.account_id} className="rank-row">
                <span className="fill" style={{ width: `${(a.watches / maxAccount) * 100}%` }} />
                <span className="dot" style={{ background: colorFor(a.account_id) }} />
                <span className="label">{a.label}</span>
                <span className="muted num" style={{ fontSize: 12 }}>{fmtNumber(a.searches)} searches, {fmtDay(a.first_day)} to {fmtDay(a.last_day)}</span>
                <span className="value">{fmtNumber(a.watches)}</span>
              </div>
            ))}
          </RankList>
        </section>
      </div>
      <section className="card" aria-label="Weekday and hour">
        <div className="card-head"><h2>When you {metric === 'watch' ? 'watch' : 'search'}</h2><span className="hint">Weekday by hour, {status.data?.timezone ?? <Ph width="8em" />}</span></div>
        <div className={heat.isPlaceholderData ? 'stale' : undefined}>
          <Heatmap cells={heat.data} unit={metric === 'watch' ? 'watches' : 'searches'} />
        </div>
      </section>
    </div>
  )
}
