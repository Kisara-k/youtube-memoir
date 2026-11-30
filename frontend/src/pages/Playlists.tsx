import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ExternalLink, RefreshCw } from 'lucide-react'
import { Link, useParams } from 'react-router'
import { api } from '../api/client'
import type { PlaylistEntry, PlaylistInfo, PlaylistRow, RuleNode } from '../api/types'
import { FilterBar, PageHead } from '../components/layout'
import { LibrarySearch, LibraryTable, type TableColumn } from '../components/LibraryTable'
import { AccountMarks, ListVideoCell } from '../components/lists'
import { ErrorBox, LoadingRows, Ph, Thumb } from '../components/ui'
import { fmtDate, fmtNumber, plural } from '../lib/format'
import { useFilters, useFilterSearch, useParam, useSort } from '../state/filters'
import { usePagedRows, useStartingPage } from '../state/paging'
import { useAccounts } from '../state/queries'

/** How much of a playlist was watched, as a count and a thin proportional bar. */
function WatchedShare({ watched, total }: { watched: number; total: number }) {
  const share = total ? watched / total : 0
  return (
    <span className="share" data-tooltip={`${fmtNumber(watched)} of ${plural(total, 'video')} watched`}>
      <span className="num">{fmtNumber(watched)}</span>
      <span className="share-bar" aria-hidden="true"><span style={{ width: `${Math.round(share * 100)}%` }} /></span>
    </span>
  )
}

function visibilityLabel(value: string | null) {
  return value ? <span className="badge mini">{value}</span> : null
}

export function Playlists() {
  const [filters] = useFilters()
  const search = useFilterSearch()
  const sorting = useSort('updated')
  const [sort, desc] = sorting
  const [q] = useParam('q', '')
  const page = useStartingPage()
  const paging = usePagedRows<PlaylistRow>('/api/playlists', filters, { sort, desc, q }, 200, page)
  const columns: TableColumn<PlaylistRow>[] = [
    { id: 'title', label: 'Playlist', width: 40, sort: 'asc', cellClass: 'title-cell', cell: (p) => (
      <Link to={`/playlists/${encodeURIComponent(p.playlist_id)}${search}`} className="cell-video">
        {p.cover_video_id ? <Thumb videoId={p.cover_video_id} archived={p.archived} /> : <Thumb videoId="" />}
        <span className="text"><span className="t">{p.title ?? 'Untitled playlist'}</span>
          <span className="c">{p.from_file_only ? 'Only its video file was in the archive' : p.order === 'Manual' ? 'Manual order' : p.order ?? ''}</span></span>
        {visibilityLabel(p.visibility)}
      </Link>
    ) },
    { id: 'account', label: 'Account', width: 10, sort: 'asc', cell: (p) => <AccountMarks ids={[p.account_id]} names /> },
    { id: 'videos', label: 'Videos', width: 10, sort: 'desc', right: true, cellClass: 'num', cell: (p) => <b>{fmtNumber(p.videos)}</b> },
    { id: 'watched', label: 'Watched', width: 14, sort: 'desc', title: 'Videos in the playlist watched at least once, by any account',
      cell: (p) => <WatchedShare watched={p.watched} total={p.videos} /> },
    { id: 'created', label: 'Created', width: 13, sort: 'desc', cellClass: 'num', cell: (p) => fmtDate(p.created_s) },
    { id: 'updated', label: 'Updated', width: 13, sort: 'desc', cellClass: 'num', cell: (p) => fmtDate(p.updated_s) },
  ]
  return (
    <div className="page">
      <PageHead title="Playlists" sub={paging.total === undefined ? <Ph width="12em" /> : `${plural(paging.total, 'playlist')}, Watch later included, as of each account's newest export`} />
      <FilterBar showPlatform={false} showPeriod={false} showAds={false} />
      <LibraryTable name="playlists" label="Playlists" columns={columns} paging={paging} sorting={sorting} rowKey={(p) => p.playlist_id}
        emptyTitle="No playlists" emptyText="Playlists come from Takeout archives that include YouTube playlists. Archives imported earlier can be read again on the Imports page."
        toolbar={<LibrarySearch label="Search playlists" placeholder="Search playlist names" />} />
    </div>
  )
}

export function PlaylistDetail() {
  const { playlistId = '' } = useParams()
  const search = useFilterSearch()
  const qc = useQueryClient()
  const { labelFor } = useAccounts()
  const [filters] = useFilters()
  const sorting = useSort('position', false)
  const [sort, desc] = sorting
  const [q] = useParam('q', '')
  const page = useStartingPage()
  const id = encodeURIComponent(playlistId)
  const info = useQuery({ queryKey: ['playlist', playlistId], queryFn: () => api.get<{ playlist: PlaylistInfo }>(`/api/playlists/${id}`) })
  const paging = usePagedRows<PlaylistEntry>(`/api/playlists/${id}/videos`, { ...filters, accounts: [], none: false, start: null, end: null }, { sort, desc, q }, 100, page)
  // One-off downloads for exactly this playlist's videos; the saved Downloads selections stay as they are.
  const only = (channels: RuleNode) => ({ save: false, selection: { videos: { type: 'playlist', ids: [playlistId] }, channels, scope: 'new', days: 0 } })
  const details = useMutation({
    mutationFn: () => api.post('/api/downloads/details/start', only({ type: 'has_archived_videos' })),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['jobs'] }),
  })
  const images = useMutation({
    mutationFn: () => api.post('/api/downloads/images/start', only({ type: 'nothing' })),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['jobs'] }),
  })
  const columns: TableColumn<PlaylistEntry>[] = [
    { id: 'position', label: '#', width: 6, sort: 'asc', right: true, cellClass: 'num', cell: (v) => v.position },
    { id: 'title', label: 'Video', width: 50, sort: 'asc', cellClass: 'title-cell', cell: (v) => (
      <ListVideoCell videoId={v.video_id} title={v.video_title} channel={v.video_channel_name} availability={v.availability}
        titleChanged={v.title_changed} archived={v.archived} search={search} />
    ) },
    { id: 'added', label: 'Added', width: 15, sort: 'desc', cellClass: 'num', cell: (v) => fmtDate(v.time_s) },
    { id: 'watches', label: 'Watches', width: 12, sort: 'desc', right: true, cellClass: 'num', cell: (v) => v.watches ? <b>{fmtNumber(v.watches)}</b> : <span className="muted">Not watched</span> },
    { id: 'last', label: 'Last watched', width: 17, sort: 'desc', cellClass: 'num', cell: (v) => fmtDate(v.last_watch_s) },
  ]
  if (info.error) return <div className="page"><PageHead title="Playlist" crumbs={<Link to={`/playlists${search}`}>Playlists</Link>} /><ErrorBox error={info.error} /></div>
  const p = info.data?.playlist
  const started = details.isSuccess || images.isSuccess
  return (
    <div className="page">
      <PageHead title={p ? p.title ?? 'Untitled playlist' : 'Playlist'} crumbs={<Link to={`/playlists${search}`}>Playlists</Link>}
        actions={p && <>
          {!p.from_file_only && <a className="btn ghost" href={`https://www.youtube.com/playlist?list=${id}`} target="_blank" rel="noreferrer noopener"><ExternalLink />Open on YouTube</a>}
          <button className="btn" onClick={() => details.mutate()} disabled={details.isPending}
            data-tooltip="Titles, channels and availability for this playlist's videos not downloaded yet"><RefreshCw />Download details</button>
          <button className="btn" onClick={() => images.mutate()} disabled={images.isPending}
            data-tooltip="Thumbnails for this playlist's videos not archived yet">Archive images</button>
        </>} />
      {started && <div className="notice">Download started for this playlist. Progress is on the <Link to={`/downloads${images.isSuccess ? '?kind=images' : ''}`}>Downloads</Link> page.</div>}
      {(details.error || images.error) && <ErrorBox error={details.error || images.error} />}
      <section className="card">
        {!p ? <LoadingRows rows={2} /> : (
          <dl className="facts">
            <div><dt>Account</dt><dd><AccountMarks ids={[p.account_id]} names /></dd></div>
            <div><dt>Visibility</dt><dd>{p.visibility ?? 'Unknown'}</dd></div>
            <div><dt>Videos</dt><dd className="num">{fmtNumber(p.videos)}</dd></div>
            <div><dt>Watched</dt><dd className="num">{fmtNumber(p.watched)} of {fmtNumber(p.videos)}</dd></div>
            <div><dt>Created</dt><dd>{p.created_s ? fmtDate(p.created_s) : 'Unknown'}</dd></div>
            <div><dt>Updated</dt><dd>{p.updated_s ? fmtDate(p.updated_s) : 'Unknown'}</dd></div>
            <div><dt>As exported</dt><dd>{fmtDate(p.export_time)} by {labelFor(p.account_id)}</dd></div>
          </dl>
        )}
        {p && p.untitled > 0 && (
          <p className="secondary" style={{ marginTop: 12, marginBottom: 0 }}>
            {plural(p.untitled, 'video has', 'videos have')} no title yet because {p.untitled === 1 ? 'it was' : 'they were'} never watched here. Download details to fill them in.
          </p>
        )}
      </section>
      <LibraryTable name="playlist-videos" label="Playlist videos" columns={columns} paging={paging} sorting={sorting} rowKey={(v) => `${v.position}-${v.video_id}`}
        emptyTitle={q ? 'No videos match' : 'This playlist is empty'} toolbar={<LibrarySearch label="Search this playlist" placeholder="Search titles and channels" />} />
    </div>
  )
}
