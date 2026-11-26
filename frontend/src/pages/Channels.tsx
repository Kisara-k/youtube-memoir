import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ExternalLink, Pin, PinOff, Search } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router'
import { api, qs } from '../api/client'
import type { ChannelDetail as Detail, ChannelRow, Page } from '../api/types'
import { ActivityChart } from '../components/charts'
import { FilterBar, PageHead } from '../components/layout'
import { Availability, Avatar, Changed, Empty, ErrorBox, LoadingRows, Pager, Ph, SortHeader, Thumb } from '../components/ui'
import { blobUrl, fmtAgo, fmtDate, fmtNumber } from '../lib/format'
import { useFilters, useFilterSearch, useParam } from '../state/filters'
import { ImageHistory } from './VideoDetail'
import { keepSameItem, useDebounced } from '../state/queries'

export function Channels() {
  const [filters] = useFilters()
  const search = useFilterSearch()
  const [sort, setSort] = useParam('sort', 'watches')
  const [dir, setDir] = useParam('dir', 'desc')
  const [pageS, setPage] = useParam('page', '1')
  const [q, setQ] = useParam('q', '')
  const [text, setText] = useState(q)
  const debounced = useDebounced(text)
  useEffect(() => { if (debounced !== q) setQ(debounced) }, [debounced, q, setQ])
  const page = Number(pageS) || 1
  const data = useQuery({
    queryKey: ['channels', filters, sort, dir, page, q],
    queryFn: () => api.get<Page<ChannelRow>>(`/api/channels${qs(filters, { sort, desc: dir === 'desc', page, q })}`),
    placeholderData: keepPreviousData,
  })
  const onSort = (field: string, desc: boolean) => { setSort(field); setDir(desc ? 'desc' : 'asc') }
  return (
    <div className="page">
      <PageHead title="Channels" sub={data.data ? `${fmtNumber(data.data.total)} channels in this selection` : <Ph width="12em" />} />
      <FilterBar />
      <section className="card flush" aria-label="Channels">
        <div className="toolbar">
          <div className="row" style={{ position: 'relative' }}>
            <Search size={15} className="muted" style={{ position: 'absolute', left: 9 }} aria-hidden="true" />
            <input className="input search" style={{ paddingLeft: 30 }} placeholder="Search channel names" value={text} onChange={(e) => setText(e.target.value)} aria-label="Search channels" />
          </div>
        </div>
        {data.error && <div style={{ padding: 16 }}><ErrorBox error={data.error} /></div>}
        {!data.data && !data.error && <LoadingRows />}
        {data.data && !data.data.rows.length && (
          <Empty title="No channels match">Some exports carry no channel names; fetching details with an API key fills them in.</Empty>
        )}
        {data.data && data.data.rows.length > 0 && (
          <div className={data.isPlaceholderData ? 'stale' : undefined}>
            <div className="table-wrap">
              <table className="data">
                <thead>
                  <tr>
                    <th>Channel</th>
                    <SortHeader label="Watches" field="watches" sort={sort} desc={dir === 'desc'} onSort={onSort} right />
                    <SortHeader label="Videos" field="videos" sort={sort} desc={dir === 'desc'} onSort={onSort} right />
                    <th className="r">Accounts</th>
                    <SortHeader label="First watched" field="first" sort={sort} desc={dir === 'desc'} onSort={onSort} />
                    <SortHeader label="Last watched" field="last" sort={sort} desc={dir === 'desc'} onSort={onSort} />
                  </tr>
                </thead>
                <tbody>
                  {data.data.rows.map((c) => (
                    <tr key={c.channel_id}>
                      <td className="title-cell">
                        <Link to={`/channels/${c.channel_id}${search}`} className="cell-video">
                          <Avatar name={c.name} src={c.archived?.avatar ? blobUrl(c.archived.avatar) : c.avatar_url} />
                          <span className="text">
                            <span className="t">{c.name ?? c.channel_id}</span>
                            <span className="c">{c.handle ?? c.channel_id}</span>
                          </span>
                          <Availability value={c.availability} />
                          {c.name_changed && <Changed label="Renamed" />}
                        </Link>
                      </td>
                      <td className="r num"><b>{fmtNumber(c.watches)}</b></td>
                      <td className="r num">{fmtNumber(c.videos)}</td>
                      <td className="r num">{c.accounts}</td>
                      <td className="num">{fmtDate(c.first_s)}</td>
                      <td className="num">{fmtDate(c.last_s)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pager page={page} pageSize={data.data.page_size} total={data.data.total} onPage={(p) => setPage(String(p))} noun="channels" />
          </div>
        )}
      </section>
    </div>
  )
}

const CHANNEL_SLOTS = { avatar: 'Profile picture', banner: 'Banner' }

export function ChannelDetail() {
  const { channelId = '' } = useParams()
  const [filters] = useFilters()
  const search = useFilterSearch()
  const qc = useQueryClient()
  const key = ['channel', channelId, filters]
  const data = useQuery({
    queryKey: key, queryFn: () => api.get<Detail>(`/api/channels/${channelId}${qs(filters)}`),
    placeholderData: (prev, prevQuery) => keepSameItem(prev, prevQuery, key),
  })
  const pin = useMutation({
    mutationFn: (pinned: boolean) => api.post('/api/pins', { entity_type: 'channel', entity_id: channelId, pinned }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['channel', channelId] }),
  })
  if (data.error) return <div className="page"><PageHead title="Channel" /><ErrorBox error={data.error} /></div>
  if (!data.data) return <div className="page"><PageHead title="Channel" /><div className="card"><LoadingRows rows={6} /></div></div>
  const d = data.data
  const cur = (d.catalog.current ?? {}) as { title?: string; handle?: string; subscriber_count?: number; video_count?: number; avatar_url?: string; banner_url?: string; availability?: string }
  const name = cur.title || d.summary?.name || channelId
  const apiNames = (d.catalog.versions.name ?? []).map((v) => ({ name: String((v.payload as { title?: string }).title ?? ''), first: v.first_seen, last: v.last_confirmed, source: 'YouTube details' }))
  const names = [...d.takeout_names.map((n) => ({ name: n.name, first: n.first_seen, last: n.last_seen, source: 'Takeout export' })), ...apiNames].sort((a, b) => a.first - b.first)
  const avatar = d.archived.avatar ? blobUrl(d.archived.avatar) : cur.avatar_url
  return (
    <div className="page">
      <PageHead title={name} crumbs={<Link to={`/channels${search}`}>Channels</Link>}
        actions={<>
          <a className="btn ghost" href={`https://www.youtube.com/channel/${channelId}`} target="_blank" rel="noreferrer noopener"><ExternalLink />Open on YouTube</a>
          <button className="btn" onClick={() => pin.mutate(!d.pinned)} title="Pinned channels and their videos are archived">{d.pinned ? <><PinOff />Unpin</> : <><Pin />Pin</>}</button>
        </>} />
      <FilterBar />
      <section className="card">
        <div className="row" style={{ gap: 16, alignItems: 'flex-start' }}>
          <Avatar name={name} src={avatar} large />
          <div style={{ flex: 1 }}>
            <div className="row" style={{ gap: 8 }}>
              <span className="secondary">{cur.handle ?? channelId}</span>
              <Availability value={cur.availability ?? 'unknown'} />
              {new Set(names.map((n) => n.name)).size > 1 && <Changed label="Renamed" />}
              {d.pinned && <span className="badge accent">Pinned</span>}
            </div>
            <dl className="facts">
              <div><dt>Watches</dt><dd className="num">{fmtNumber(d.summary?.watches ?? 0)}</dd></div>
              <div><dt>Videos watched</dt><dd className="num">{fmtNumber(d.summary?.videos ?? 0)}</dd></div>
              <div><dt>First watched</dt><dd>{fmtDate(d.summary?.first_s)}</dd></div>
              <div><dt>Last watched</dt><dd>{fmtDate(d.summary?.last_s)}</dd></div>
              {cur.subscriber_count != null && <div><dt>Subscribers</dt><dd className="num">{fmtNumber(cur.subscriber_count)}</dd></div>}
              <div><dt>Details fetched</dt><dd>{fmtAgo(d.catalog.entity?.last_fetched)}</dd></div>
            </dl>
          </div>
        </div>
      </section>
      <section className="card" aria-label="Activity">
        <div className="card-head"><h2>Watches per month</h2></div>
        <ActivityChart data={d.timeline} granularity="month" height={180} />
      </section>
      <div className="grid-2">
        <section className="card flush" aria-label="Videos">
          <div className="card-head" style={{ padding: '16px 16px 0' }}><h2>Videos watched</h2><span className="hint">{fmtNumber(d.videos.length)}</span></div>
          <div className="table-wrap" style={{ maxHeight: 520, overflowY: 'auto' }}>
            <table className="data">
              <thead><tr><th>Video</th><th className="r">Watches</th><th>Last watched</th></tr></thead>
              <tbody>
                {d.videos.map((v) => (
                  <tr key={v.video_id}>
                    <td className="title-cell" style={{ width: '70%' }}>
                      <Link to={`/videos/${v.video_id}${search}`} className="cell-video">
                        <Thumb videoId={v.video_id} archived={v.archived} />
                        <span className="text"><span className="t">{v.title ?? v.video_id}</span></span>
                      </Link>
                    </td>
                    <td className="r num">{fmtNumber(v.watches)}</td>
                    <td className="num">{fmtDate(v.last_s)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
        <section className="card" aria-label="Name history">
          <div className="card-head"><h2>Name history</h2><span className="hint">Earlier names are kept</span></div>
          {!names.length && <p className="muted">No name recorded yet.</p>}
          <div className="timeline-list">
            {names.map((n, i) => (
              <div className="item" key={i} style={{ gridTemplateColumns: 'minmax(0,1fr) auto' }}>
                <span>{n.name}<br /><span className="muted" style={{ fontSize: 12 }}>{n.source}</span></span>
                <span className="muted" style={{ fontSize: 12 }}>{fmtDate(n.first)}{n.last !== n.first ? ` to ${fmtDate(n.last)}` : ''}</span>
              </div>
            ))}
          </div>
          <div className="card-head" style={{ marginTop: 16 }}><h2>Archived images</h2></div>
          <ImageHistory images={d.images} labels={CHANNEL_SLOTS} />
        </section>
      </div>
    </div>
  )
}
