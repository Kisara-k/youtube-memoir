import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ExternalLink, Pin, PinOff, RefreshCw } from 'lucide-react'
import { Link, useParams } from 'react-router'
import { api, qs } from '../api/client'
import type { ImageVersion, RuleNode, VideoDetail as Detail, VideoLists } from '../api/types'
import { FilterBar, PageHead } from '../components/layout'
import { RichText } from '../components/lists'
import { AccountDot, Availability, Changed, CountSplit, Empty, ErrorBox, LoadingRows, Thumb } from '../components/ui'
import { keepSameItem, useAccounts } from '../state/queries'
import { blobUrl, clipStart, fmtAgo, fmtBytes, fmtDate, fmtDateTime, fmtDuration, fmtNumber } from '../lib/format'
import { useFilters, useFilterSearch } from '../state/filters'

const SLOT_LABEL: Record<string, string> = { main: 'Thumbnail', frame1: 'Frame 1', frame2: 'Frame 2', frame3: 'Frame 3' }
const PREVIEW_SLOTS = ['frame1', 'frame2', 'frame3'] as const

const STATUS_LABEL: Record<string, string> = {
  available: 'Available', private: 'Private', unavailable: 'Unavailable', restricted: 'Restricted', unknown: 'Unknown',
}

export function ImageHistory({ images, labels = SLOT_LABEL }: { images: ImageVersion[]; labels?: Record<string, string> }) {
  if (!images.length) return <p className="muted">No archived images. Images are archived for videos and channels selected on the Archive page.</p>
  const bySlot = new Map<string, ImageVersion[]>()
  images.forEach((i) => bySlot.set(i.slot, [...(bySlot.get(i.slot) ?? []), i]))
  const order = Object.keys(labels)
  const slots = [...bySlot.entries()].sort(([a], [b]) => order.indexOf(a) - order.indexOf(b))
  return (
    <div className="slots">
      {slots.map(([slot, versions]) => (
        <div key={slot} className="slot">
          <div className="row" style={{ marginBottom: 'var(--ui-space-xs)', gap: 'var(--ui-space-sm)' }}>
            <b style={{ fontSize: 'var(--ui-text-md)' }}>{labels[slot] ?? slot}</b>
            {versions.length > 1 && <Changed label={`${versions.length} versions`} />}
            {versions[0].state === 'gone' && <span className="badge danger">Removed from YouTube</span>}
          </div>
          <div className="stack" style={{ gap: 'var(--ui-space-md)' }}>
            {[...versions].reverse().map((v, i) => (
              <figure key={v.sha256 + v.first_seen} className={i === 0 && versions.length > 1 ? 'current' : ''}>
                <div className="thumb" style={slot === 'avatar' ? { aspectRatio: '1', width: 120, borderRadius: '50%' } : undefined}>
                  <img src={blobUrl(v.sha256)} alt={`${labels[slot] ?? slot}, seen from ${fmtDate(v.first_seen)}`} loading="lazy" />
                </div>
                <figcaption>
                  {i === 0 && versions.length > 1 ? 'Current. ' : ''}
                  {v.first_seen === v.last_confirmed || fmtDate(v.first_seen) === fmtDate(v.last_confirmed)
                    ? `Seen ${fmtDate(v.first_seen)}` : `Seen ${fmtDate(v.first_seen)} to ${fmtDate(v.last_confirmed)}`}
                  <br /><span className="muted">{v.width}x{v.height} {v.format.toUpperCase()}, {fmtBytes(v.size)}</span>
                </figcaption>
              </figure>
            ))}
          </div>
        </div>
      ))}
    </div>
  )
}

/** Where the video appears in the user's own lists: playlists, comments, live chat, clips, library, uploads. */
function VideoListsCard({ lists, videoId }: { lists: VideoLists; videoId: string }) {
  const search = useFilterSearch()
  const { labelFor } = useAccounts()
  const messages = [...lists.comments.map((c) => ({ ...c, kind: 'Comment' })), ...lists.live_chats.map((c) => ({ ...c, kind: 'Live chat', is_reply: false }))]
  const any = lists.playlists.length + messages.length + lists.clips.length + lists.music.length + lists.uploads.length
  if (!any) return null
  return (
    <section className="card" aria-label="On your lists">
      <div className="card-head"><h2>On your lists</h2></div>
      <div className="list-facts">
        {lists.playlists.length > 0 && (
          <div><h3>Playlists</h3>
            <ul className="plain">{lists.playlists.map((p) => (
              <li key={`${p.playlist_id}-${p.position}`}>
                <AccountDot id={p.account_id} />
                <Link to={`/playlists/${encodeURIComponent(p.playlist_id)}${search}`}>{p.title ?? 'Untitled playlist'}</Link>
                <span className="muted">position {p.position}{p.time_s ? `, added ${fmtDate(p.time_s)}` : ''}</span>
              </li>
            ))}</ul>
          </div>
        )}
        {lists.uploads.map((u, i) => (
          <div key={`u${i}`}><h3>Your upload</h3><p><AccountDot id={u.account_id} /> Published {fmtDate(u.time_s)} on {labelFor(u.account_id)}{u.privacy ? `, ${u.privacy.toLowerCase()}` : ''}</p></div>
        ))}
        {lists.music.map((m, i) => (
          <div key={`m${i}`}><h3>In your music library</h3><p><AccountDot id={m.account_id} /> {m.title ?? 'Untitled'}{m.artists.length ? ` by ${m.artists.join(', ')}` : ''}{m.album ? `, from ${m.album}` : ''}</p></div>
        ))}
        {lists.clips.length > 0 && (
          <div><h3>Your clips</h3>
            <ul className="plain">{lists.clips.map((c) => (
              <li key={c.item_id}>
                <AccountDot id={c.account_id} />
                <a href={`https://www.youtube.com/watch?v=${videoId}&t=${Math.floor(c.start_s ?? 0)}s`} target="_blank" rel="noreferrer noopener">{c.title ?? 'Untitled clip'}</a>
                <span className="muted">from {clipStart(c.start_s)}{c.duration_s != null ? `, ${c.duration_s} s` : ''}, made {fmtDate(c.time_s)}</span>
              </li>
            ))}</ul>
          </div>
        )}
      </div>
      {messages.length > 0 && (
        <div className="message-list compact">
          <h3>Your comments and chat</h3>
          {messages.map((m) => (
            <article className="message" key={m.item_id}>
              <div className="message-body">
                <div className="message-meta">
                  <AccountDot id={m.account_id} /><span>{labelFor(m.account_id)}</span>
                  <span className="muted num">{fmtDateTime(m.time_s)}</span>
                  <span className="badge">{m.is_reply ? 'Reply' : m.kind}</span>
                </div>
                <p className="message-text"><RichText segments={m.segments} fallback={m.text} /></p>
              </div>
            </article>
          ))}
        </div>
      )}
    </section>
  )
}

export function VideoDetail() {
  const { videoId = '' } = useParams()
  const [filters] = useFilters()
  const search = useFilterSearch()
  const qc = useQueryClient()
  const { labelFor } = useAccounts()
  const key = ['video', videoId, filters]
  const data = useQuery({
    queryKey: key, queryFn: () => api.get<Detail>(`/api/videos/${videoId}${qs(filters)}`),
    placeholderData: (prev, prevQuery) => keepSameItem(prev, prevQuery, key),
  })
  const pin = useMutation({
    mutationFn: (pinned: boolean) => api.post('/api/pins', { entity_type: 'video', entity_id: videoId, pinned }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['video', videoId] }),
  })
  // One-off downloads for this video only; the saved filters on the Downloads page are untouched.
  const only = (channels: RuleNode) => ({ save: false, selection: { videos: { type: 'video', ids: [videoId] }, channels, scope: 'all', days: 0 } })
  const refresh = useMutation({
    mutationFn: () => api.post('/api/downloads/details/start', only({ type: 'has_archived_videos' })),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['jobs'] }),
  })
  const archive = useMutation({
    mutationFn: () => api.post('/api/downloads/images/start', only({ type: 'nothing' })),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['jobs'] }),
  })

  if (data.error) return <div className="page"><PageHead title="Video" /><ErrorBox error={data.error} /></div>
  if (!data.data) return <div className="page"><PageHead title="Video" /><div className="card"><LoadingRows rows={6} /></div></div>
  const d = data.data
  const s = d.summary
  const cur = (d.catalog.current ?? {}) as { title?: string; channel_title?: string; channel_id?: string; published_at?: string; duration_s?: number; view_count?: number; like_count?: number; availability?: string }
  const apiTitles = (d.catalog.versions.title ?? []).map((v) => ({ title: String((v.payload as { title?: string }).title ?? ''), first: v.first_seen, last: v.last_confirmed, source: 'YouTube details' }))
  const takeoutTitles = d.takeout_titles.map((t) => ({ title: t.title, first: t.first_seen, last: t.last_seen, source: 'Takeout export' }))
  const titles = [...takeoutTitles, ...apiTitles].sort((a, b) => a.first - b.first)
  const distinctTitles = new Set(titles.map((t) => t.title))
  const title = cur.title || s?.title || d.meta.title || 'Title unknown'
  const channelId = cur.channel_id || s?.channel_id || d.meta.channel_id
  const channelName = cur.channel_title || s?.channel_name || d.meta.channel_name
  const stats = d.catalog.versions.stats ?? []
  const availability = d.catalog.versions.availability ?? []
  const perAccount = new Map<number, number>()
  d.watches.forEach((w) => perAccount.set(w.account_id, (perAccount.get(w.account_id) ?? 0) + w.multiplicity))

  return (
    <div className="page">
      <PageHead title={title} crumbs={<Link to={`/videos${search}`}>Videos</Link>}
        actions={<>
          <a className="btn ghost" href={`https://www.youtube.com/watch?v=${videoId}`} target="_blank" rel="noreferrer noopener"><ExternalLink />Open on YouTube</a>
          <button className="btn" onClick={() => pin.mutate(!d.pinned)} title="Pinned videos are always archived">{d.pinned ? <><PinOff />Unpin</> : <><Pin />Pin</>}</button>
          <button className="btn" onClick={() => refresh.mutate()} disabled={refresh.isPending}><RefreshCw />Download details</button>
          <button className="btn" onClick={() => archive.mutate()} disabled={archive.isPending}>Archive images</button>
        </>} />
      {(refresh.isSuccess || archive.isSuccess) && <div className="notice">Download started for this video. This page updates when it finishes; progress is on the <Link to={`/downloads${archive.isSuccess ? '?kind=images' : ''}`}>Downloads</Link> page.</div>}
      {(refresh.error || archive.error) && <ErrorBox error={refresh.error || archive.error} />}
      <FilterBar showPlatform={false} />
      <section className="card">
        <div className="detail-hero">
          <Thumb videoId={videoId} archived={d.archived} size="maxresdefault" alt={title} />
          <div className="detail-hero-content">
            <div className="row" style={{ gap: 'var(--ui-space-sm)', marginBottom: 'var(--ui-space-xs)' }}>
              {channelId ? <Link to={`/channels/${channelId}${search}`} className="secondary">{channelName ?? channelId}</Link> : <span className="muted">{channelName ?? 'Channel unknown'}</span>}
              <Availability value={cur.availability ?? 'unknown'} />
              {distinctTitles.size > 1 && <Changed label="Title changed" />}
              {d.pinned && <span className="badge accent">Pinned</span>}
            </div>
            <dl className="facts">
              <div><dt>Watches</dt><dd className="num"><CountSplit n={s?.watches ?? 0} perAccount={Object.fromEntries(perAccount)} none="0" /></dd></div>
              <div><dt>First watched</dt><dd>{fmtDate(s?.first_s)}</dd></div>
              <div><dt>Last watched</dt><dd>{fmtDate(s?.last_s)}</dd></div>
              <div><dt>Accounts</dt><dd>{[...perAccount.entries()].map(([id, n]) => `${labelFor(id)} (${n})`).join(', ') || (s ? 'None in this selection' : 'Never watched')}</dd></div>
              {cur.duration_s != null && <div><dt>Length</dt><dd className="num">{fmtDuration(cur.duration_s)}</dd></div>}
              {cur.published_at && <div><dt>Published</dt><dd>{fmtDate(Date.parse(cur.published_at) / 1000)}</dd></div>}
              {cur.view_count != null && <div><dt>Views on YouTube</dt><dd className="num">{fmtNumber(cur.view_count)}</dd></div>}
              <div><dt>Details fetched</dt><dd>{fmtAgo(d.catalog.entity?.last_fetched)}</dd></div>
            </dl>
            <div className="video-previews" role="group" aria-label="Video preview frames">
              {PREVIEW_SLOTS.map((slot) => (
                <Thumb key={slot} videoId={videoId} archived={d.archived} slot={slot} alt={SLOT_LABEL[slot]} />
              ))}
            </div>
          </div>
        </div>
      </section>
      <VideoListsCard lists={d.lists} videoId={videoId} />
      <div className="grid-2">
        <section className="card" aria-label="Watches">
          <div className="card-head"><h2>Every watch</h2><span className="hint">{fmtNumber(d.watches.length)} in this selection</span></div>
          {!d.watches.length && <Empty title="No watches in this selection" />}
          <div className="timeline-list" style={{ maxHeight: 420, overflowY: 'auto' }}>
            {[...d.watches].reverse().map((w) => (
              <div className="item" key={`${w.account_id}-${w.time_s}`}>
                <AccountDot id={w.account_id} />
                <span>{fmtDateTime(w.time_s, w.time_ms)} <span className="muted">{labelFor(w.account_id)}{w.platform === 'music' ? ', YouTube Music' : ''}{w.is_ad ? ', ad' : ''}</span></span>
                <span className="muted num">{w.multiplicity > 1 ? `x${w.multiplicity}` : ''}</span>
              </div>
            ))}
          </div>
        </section>
        <section className="card" aria-label="Title history">
          <div className="card-head"><h2>Title history</h2><span className="hint">Earlier titles are kept</span></div>
          {!titles.length && <p className="muted">No title recorded. Fetch details with a YouTube API key to fill it in.</p>}
          <div className="timeline-list">
            {titles.map((t, i) => (
              <div className="item" key={i} style={{ gridTemplateColumns: 'minmax(0,1fr) auto' }}>
                <span>{t.title}<br /><span className="muted" style={{ fontSize: 'var(--ui-text-sm)' }}>{t.source}</span></span>
                <span className="muted num" style={{ fontSize: 'var(--ui-text-sm)' }}>{fmtDate(t.first)}{t.last !== t.first ? ` to ${fmtDate(t.last)}` : ''}</span>
              </div>
            ))}
          </div>
          {(stats.length > 0 || availability.length > 0) && (
            <>
              <div className="card-head" style={{ marginTop: 'var(--ui-space-xl)' }}><h2>Recorded changes</h2></div>
              <div className="timeline-list">
                {availability.map((v, i) => (
                  <div className="item" key={`a${i}`} style={{ gridTemplateColumns: 'minmax(0,1fr) auto' }}>
                    <span>{STATUS_LABEL[String((v.payload as { status?: string }).status)] ?? String((v.payload as { status?: string }).status)}</span>
                    <span className="muted" style={{ fontSize: 'var(--ui-text-sm)' }}>{fmtDate(v.first_seen)} to {fmtDate(v.last_confirmed)}</span>
                  </div>
                ))}
                {stats.slice(-5).map((v, i) => (
                  <div className="item" key={`s${i}`} style={{ gridTemplateColumns: 'minmax(0,1fr) auto' }}>
                    <span>{fmtNumber(Number((v.payload as { viewCount?: string }).viewCount ?? 0))} views</span>
                    <span className="muted" style={{ fontSize: 'var(--ui-text-sm)' }}>{fmtDate(v.first_seen)}</span>
                  </div>
                ))}
              </div>
            </>
          )}
        </section>
      </div>
      <section className="card" aria-label="Archived images">
        <div className="card-head"><h2>Archived images</h2><span className="hint">Each version is kept with the dates it was seen</span></div>
        <ImageHistory images={d.images} />
      </section>
    </div>
  )
}
