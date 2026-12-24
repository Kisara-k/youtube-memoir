import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ExternalLink, Pin, PinOff } from 'lucide-react'
import { Link, useParams } from 'react-router'
import { api, qs } from '../api/client'
import type { ChannelDetail as Detail, ChannelRow } from '../api/types'
import { ActivityChart } from '../components/charts'
import { FilterBar, PageHead } from '../components/layout'
import { LibrarySearch, LibraryTable, type TableColumn } from '../components/LibraryTable'
import { AccountMarks } from '../components/lists'
import { AccountSplit, Availability, Avatar, Changed, CountSplit, ErrorBox, LoadingRows, Ph, Thumb } from '../components/ui'
import { blobUrl, fmtAgo, fmtDate, fmtNumber } from '../lib/format'
import { useFilters, useFilterSearch, useParam, useSort } from '../state/filters'
import { ImageHistory } from './VideoDetail'
import { usePagedRows, useStartingPage } from '../state/paging'
import { keepSameItem } from '../state/queries'

export function Channels() {
  const [filters] = useFilters()
  const search = useFilterSearch()
  const sorting = useSort('watches')
  const [sort, desc] = sorting
  const [q] = useParam('q', '')
  const page = useStartingPage()
  const paging = usePagedRows<ChannelRow>('/api/channels', filters, { sort, desc, q }, 50, page)
  const columns: TableColumn<ChannelRow>[] = [
    { id: 'channel', label: 'Channel', width: 36, cellClass: 'title-cell', cell: (c) => (
      <Link to={`/channels/${c.channel_id}${search}`} className="cell-video">
        <Avatar name={c.name} src={c.archived?.avatar ? blobUrl(c.archived.avatar) : c.avatar_url} />
        <span className="text"><span className="t">{c.name ?? c.channel_id}</span><span className="c">{c.handle ?? c.channel_id}</span></span>
        <Availability value={c.availability} />
        {c.name_changed && <Changed label="Renamed" />}
        {c.subscribed && <span className="badge mini" data-tooltip="You subscribe to this channel on at least one account">Subscribed</span>}
      </Link>
    ) },
    { id: 'watches', label: 'Watches', width: 12, sort: 'desc', right: true, cellClass: 'num', cell: (c) => <b>{fmtNumber(c.watches)}</b> },
    { id: 'videos', label: 'Videos', width: 10, sort: 'desc', right: true, cellClass: 'num', cell: (c) => fmtNumber(c.videos) },
    { id: 'accounts', label: 'Accounts', width: 12, sort: 'desc', title: 'Accounts that watched it', cell: (c) => (
      <span className="row" style={{ flexWrap: 'nowrap' }}><AccountSplit perAccount={c.per_account} /><span className="num muted">{c.accounts}</span></span>
    ) },
    { id: 'first', label: 'First watched', width: 16, sort: 'desc', cellClass: 'num', cell: (c) => fmtDate(c.first_s) },
    { id: 'last', label: 'Last watched', width: 15, sort: 'desc', cellClass: 'num', cell: (c) => fmtDate(c.last_s) },
  ]
  return (
    <div className="page">
      <PageHead title="Channels" sub={paging.total === undefined ? <Ph width="12em" /> : `${fmtNumber(paging.total)} channels in this selection`} />
      <FilterBar />
      <LibraryTable name="channels" label="Channels" columns={columns} paging={paging} sorting={sorting} rowKey={(c) => c.channel_id}
        emptyTitle="No channels match" emptyText="Some exports carry no channel names. Fetching details can fill them in."
        toolbar={<LibrarySearch label="Search channels" placeholder="Search channel names" />} />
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
  const name = cur.title || d.summary?.name || d.subscription_name || channelId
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
        <div className="row" style={{ gap: 'var(--ui-space-xl)', alignItems: 'flex-start' }}>
          <Avatar name={name} src={avatar} large />
          <div style={{ flex: 1 }}>
            <div className="row" style={{ gap: 'var(--ui-space-sm)' }}>
              <span className="secondary">{cur.handle ?? channelId}</span>
              <Availability value={cur.availability ?? 'unknown'} />
              {new Set(names.map((n) => n.name)).size > 1 && <Changed label="Renamed" />}
              {d.pinned && <span className="badge accent">Pinned</span>}
            </div>
            <dl className="facts">
              {d.subscribed_by.length > 0 && <div><dt>Subscribed on</dt><dd><AccountMarks ids={d.subscribed_by} names /></dd></div>}
              <div><dt>Watches</dt><dd className="num"><CountSplit n={d.summary?.watches ?? 0} perAccount={d.summary?.per_account} none="0" /></dd></div>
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
          <div className="card-head" style={{ padding: 'var(--ui-space-xl) var(--ui-space-xl) 0' }}><h2>Videos watched</h2><span className="hint">{fmtNumber(d.videos.length)}</span></div>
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
                    <td className="r num"><CountSplit n={v.watches} perAccount={v.per_account} /></td>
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
                <span>{n.name}<br /><span className="muted" style={{ fontSize: 'var(--ui-text-sm)' }}>{n.source}</span></span>
                <span className="muted" style={{ fontSize: 'var(--ui-text-sm)' }}>{fmtDate(n.first)}{n.last !== n.first ? ` to ${fmtDate(n.last)}` : ''}</span>
              </div>
            ))}
          </div>
          <div className="card-head" style={{ marginTop: 'var(--ui-space-xl)' }}><h2>Archived images</h2></div>
          <ImageHistory images={d.images} labels={CHANNEL_SLOTS} />
        </section>
      </div>
    </div>
  )
}
