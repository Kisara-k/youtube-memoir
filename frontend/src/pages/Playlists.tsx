import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ExternalLink, ListFilter, RefreshCw } from 'lucide-react'
import { useCallback, useEffect, useId, useRef, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router'
import { api, qs } from '../api/client'
import type { Page, PlaylistEntry, PlaylistInfo, PlaylistRow, RuleNode, UnionRow } from '../api/types'
import { FilterBar, PageHead } from '../components/layout'
import { LibrarySearch, LibraryTable, type TableColumn } from '../components/LibraryTable'
import { AccountMarks } from '../components/lists'
import { ListVideo } from '../components/VideoCell'
import { AccountDot, CountSplit, ErrorBox, LoadingRows, Ph, Thumb } from '../components/ui'
import { Notice } from '../theme-kit/ui/Notice'
import { fmtDate, fmtNumber, plural } from '../lib/format'
import { useFilters, useFilterSearch, useParam, useSort } from '../state/filters'
import { usePagedRows, useStartingPage } from '../state/paging'
import { useAccounts } from '../state/queries'
import { SearchField } from '../theme-kit/ui/SearchField'
import { ToggleBar } from '../theme-kit/ui/ToggleBar'

/** How much of a playlist was watched, as a count and a thin proportional bar. */
function WatchedShare({ watched, total }: { watched: number; total: number }) {
  const share = total ? watched / total : 0
  return (
    <span className="share" data-tooltip={`${fmtNumber(watched)} of ${plural(total, 'video')} watched`}>
      <span className="num">{fmtNumber(watched)}</span>
      <span className="progress-bar share-bar" aria-hidden="true"><span style={{ width: `${Math.round(share * 100)}%` }} /></span>
    </span>
  )
}

function visibilityLabel(value: string | null) {
  return value ? <span className="badge mini">{value}</span> : null
}

/** The playlists chosen for the combined view, in the URL as `pl` (absent: every playlist; `none`: none). */
function usePlaylistChoice(): [string[] | null, (ids: string[] | null) => void] {
  const [raw, setRaw] = useParam('pl', '')
  const chosen = raw === '' ? null : raw === 'none' ? [] : raw.split(',')
  const set = useCallback((ids: string[] | null) => setRaw(ids === null ? null : ids.length ? ids.join(',') : 'none'), [setRaw])
  return [chosen, set]
}

/** One URL update that switches the view and drops the other view's sort and search. Videos is the default. */
function useView(): [View, (view: View) => void] {
  const [params, setParams] = useSearchParams()
  const raw = params.get('view')
  const view: View = raw === 'playlists' || raw === 'lists' ? 'playlists' : 'videos'
  const set = useCallback((next: View) => setParams((prev) => {
    const p = new URLSearchParams(prev)
    if (next === 'videos') p.delete('view')
    else p.set('view', next)
    for (const k of ['sort', 'dir', 'page', 'q', 'several']) p.delete(k)
    return p
  }, { replace: true }), [setParams])
  return [view, set]
}

type View = 'videos' | 'playlists'

function ViewSwitch({ view, setView }: { view: View; setView: (v: View) => void }) {
  return (
    <ToggleBar aria-label="View" value={view} onChange={setView}
      options={[{ value: 'videos', label: 'Videos' }, { value: 'playlists', label: 'Playlists' }]} />
  )
}

export function Playlists() {
  const [view, setView] = useView()
  const [chosen, setChosen] = usePlaylistChoice()
  return view === 'videos'
    ? <PlaylistVideos view={view} setView={setView} chosen={chosen} setChosen={setChosen} />
    : <PlaylistTable view={view} setView={setView} chosen={chosen} setChosen={setChosen} />
}

interface ViewProps { view: View; setView: (v: View) => void; chosen: string[] | null; setChosen: (ids: string[] | null) => void }

/** Header checkbox: ticks every listed row, or clears the selection when any row is ticked. */
function SelectAll({ count, total, onChange }: { count: number; total: number; onChange: () => void }) {
  const ref = useRef<HTMLInputElement>(null)
  useEffect(() => { if (ref.current) ref.current.indeterminate = count > 0 && count < total }, [count, total])
  return <input ref={ref} type="checkbox" className="row-pick" checked={total > 0 && count === total} onChange={onChange}
    aria-label={count ? 'Clear the selection' : 'Select every listed playlist'} />
}

function PlaylistTable({ view, setView, chosen, setChosen }: ViewProps) {
  const [filters] = useFilters()
  const search = useFilterSearch()
  const sorting = useSort('updated')
  const [sort, desc] = sorting
  const [q] = useParam('q', '')
  const page = useStartingPage()
  const paging = usePagedRows<PlaylistRow>('/api/playlists', filters, { sort, desc, q }, 200, page)
  // No explicit choice (every playlist) shows no ticks: the table selects, the Videos view falls back to all.
  const picked = new Set(chosen ?? [])
  const listed = paging.rows?.map((p) => p.playlist_id) ?? []
  const pickedListed = listed.filter((pid) => picked.has(pid)).length
  const toggle = (pid: string) => {
    const next = new Set(picked)
    if (next.has(pid)) next.delete(pid)
    else next.add(pid)
    setChosen(next.size ? [...next] : null)
  }
  const columns: TableColumn<PlaylistRow>[] = [
    { id: 'select', label: 'Select', width: 5,
      header: <SelectAll count={pickedListed} total={listed.length} onChange={() => setChosen(picked.size ? null : listed)} />,
      cell: (p) => (
        <input type="checkbox" className="row-pick" checked={picked.has(p.playlist_id)} onChange={() => toggle(p.playlist_id)}
          aria-label={`Select ${p.title ?? 'this playlist'}`} />
      ) },
    { id: 'title', label: 'Playlist', width: 39, sort: 'asc', cellClass: 'title-cell', cell: (p) => (
      <Link to={`/playlists/${encodeURIComponent(p.playlist_id)}${search}`} className="cell-video">
        <Thumb videoId={p.cover_video_id ?? ''} archived={p.archived} />
        <span className="text"><span className="t truncate">{p.title ?? 'Untitled playlist'}</span>
          <span className="c">
            <span className="c-text truncate">{p.from_file_only ? 'Only its video file was in the archive' : p.order === 'Manual' ? 'Manual order' : p.order ?? ''}</span>
            {visibilityLabel(p.visibility)}
          </span>
        </span>
      </Link>
    ) },
    { id: 'videos', label: 'Videos', width: 9, sort: 'desc', right: true, cellClass: 'num', cell: (p) => <b>{fmtNumber(p.videos)}</b> },
    { id: 'watched', label: 'Watched', width: 12, sort: 'desc', title: 'Videos in the playlist watched at least once, by any account',
      cell: (p) => <WatchedShare watched={p.watched} total={p.videos} /> },
    { id: 'account', label: 'Account', width: 11, sort: 'asc', cell: (p) => <AccountMarks ids={[p.account_id]} names /> },
    { id: 'created', label: 'Created', width: 12, sort: 'desc', cellClass: 'num', cell: (p) => fmtDate(p.created_s) },
    { id: 'updated', label: 'Updated', width: 12, sort: 'desc', cellClass: 'num', cell: (p) => fmtDate(p.updated_s) },
  ]
  return (
    <div className="page">
      <PageHead title="Playlists" sub={paging.total === undefined ? <Ph width="12em" /> : `${plural(paging.total, 'playlist')}, Watch later included, as of each account's newest export`} />
      <FilterBar showPlatform={false} showPeriod={false} showAds={false} />
      <LibraryTable name="playlists" label="Playlists" columns={columns} paging={paging} sorting={sorting} rowKey={(p) => p.playlist_id}
        rowSelected={(p) => picked.has(p.playlist_id)}
        emptyTitle="No playlists" emptyText="Playlists come from Takeout archives that include YouTube playlists. Archives imported earlier can be read again on the Imports page."
        toolbar={<>
          <ViewSwitch view={view} setView={setView} />
          <LibrarySearch label="Search playlists" placeholder="Search playlist names" />
          {picked.size > 0 && <div className="selection-bar" role="group" aria-label="Selection">
            <span className="num">{fmtNumber(picked.size)} selected</span>
            <button className="btn primary" onClick={() => setView('videos')}>Show their videos</button>
            <button className="btn ghost" onClick={() => setChosen(null)}>Clear</button>
          </div>}
        </>} />
    </div>
  )
}

/** Choose which playlists the combined view includes; grouped by account, with a name filter. */
function PlaylistPicker({ all, chosen, setChosen }: { all: PlaylistRow[]; chosen: string[] | null; setChosen: (ids: string[] | null) => void }) {
  const id = useId().replace(/:/g, '')
  const anchor = `--pick-${id}`
  const [text, setText] = useState('')
  const { accounts, labelFor } = useAccounts()
  const picked = new Set(chosen ?? all.map((p) => p.playlist_id))
  const toggle = (pid: string) => {
    const next = new Set(picked)
    if (next.has(pid)) next.delete(pid)
    else next.add(pid)
    setChosen(next.size === all.length ? null : [...next])
  }
  const shown = all.filter((p) => !text || (p.title ?? '').toLowerCase().includes(text.toLowerCase()))
  const groups = accounts.map((a) => ({ account: a.id, items: shown.filter((p) => p.account_id === a.id) })).filter((g) => g.items.length)
  const label = chosen === null ? 'All playlists' : `${fmtNumber(chosen.length)} of ${fmtNumber(all.length)} playlists`
  return (
    <>
      <button type="button" className="btn" popoverTarget={`pick-${id}`} style={{ anchorName: anchor }}>
        <ListFilter />{label}
      </button>
      <div id={`pick-${id}`} popover="auto" className="popover playlist-picker" role="group" aria-label="Playlists to include"
        style={{ positionAnchor: anchor }}>
        <div className="picker-head">
          <SearchField label="Filter playlists" value={text} onChange={setText} />
          <button className="btn small ghost" type="button" onClick={() => setChosen(null)}>All</button>
          <button className="btn small ghost" type="button" onClick={() => setChosen([])}>None</button>
        </div>
        <div className="picker-list">
          {groups.map((g) => (
            <div key={g.account} role="group" aria-label={labelFor(g.account)}>
              <div className="picker-group"><AccountMarks ids={[g.account]} names /></div>
              {g.items.map((p) => (
                <label key={p.playlist_id} className="check pressable picker-item">
                  <input type="checkbox" checked={picked.has(p.playlist_id)} onChange={() => toggle(p.playlist_id)} />
                  <span className="name truncate">{p.title ?? 'Untitled playlist'}</span>
                  <span className="muted num">{fmtNumber(p.videos)}</span>
                </label>
              ))}
            </div>
          ))}
          {!groups.length && <p className="muted picker-none">No playlist matches.</p>}
        </div>
      </div>
    </>
  )
}

type UnionPlaylist = UnionRow['playlists'][number]

/** A video's playlists as tags; the first is where it was added first. More than two fold into "+N". */
function PlaylistTags({ playlists, search }: { playlists: UnionPlaylist[]; search: string }) {
  const seen = new Map<string, UnionPlaylist>()
  playlists.forEach((p) => { if (!seen.has(p.playlist_id)) seen.set(p.playlist_id, p) })
  const tags = [...seen.values()]
  const rest = tags.slice(2)
  const describe = (p: UnionPlaylist) => `${p.title ?? 'Untitled'}${p.added_s ? `, added ${fmtDate(p.added_s)}` : ''}`
  return (
    <span className="tag-row">
      {tags.slice(0, 2).map((p) => (
        <Link key={p.playlist_id} to={`/playlists/${encodeURIComponent(p.playlist_id)}${search}`} className="pressable tag" data-tooltip={describe(p)}>
          <AccountDot id={p.account_id} /><span className="truncate">{p.title ?? 'Untitled'}</span>
        </Link>
      ))}
      {rest.length > 0 && <span className="tag more" tabIndex={0} data-tooltip={rest.map(describe).join(', ')}>+{rest.length}</span>}
    </span>
  )
}

function PlaylistVideos({ view, setView, chosen, setChosen }: ViewProps) {
  const [filters] = useFilters()
  const search = useFilterSearch()
  const sorting = useSort('added')
  const [sort, desc] = sorting
  const [q] = useParam('q', '')
  const [several, setSeveral] = useParam('several', '')
  const page = useStartingPage()
  const all = useQuery({
    queryKey: ['playlists-all', filters.accounts, filters.none],
    queryFn: () => api.get<Page<PlaylistRow>>(`/api/playlists${qs(filters, { sort: 'title', desc: false, page_size: 500 })}`),
  })
  const ids = chosen === null ? null : chosen.length ? chosen.join(',') : '-'
  const paging = usePagedRows<UnionRow>('/api/playlist-videos', filters, { ids, sort, desc, q, min_playlists: several ? 2 : null }, 100, page)
  const first = paging.data?.pages[0] as (Page<UnionRow> & { entries: number; in_several: number }) | undefined
  const count = chosen === null ? all.data?.total : chosen.length
  const columns: TableColumn<UnionRow>[] = [
    { id: 'title', label: 'Video', width: 38, sort: 'asc', cellClass: 'title-cell', cell: (v) => <ListVideo row={v} search={search} /> },
    { id: 'playlists', label: 'Playlists', width: 23, sort: 'desc', title: 'The chosen playlists that hold the video, the one it was added to first leading',
      cell: (v) => <PlaylistTags playlists={v.playlists} search={search} /> },
    { id: 'watches', label: 'Watches', width: 13, sort: 'desc', right: true, cellClass: 'num', cell: (v) => <CountSplit n={v.watches} perAccount={v.per_account} /> },
    { id: 'added', label: 'First added', width: 13, sort: 'desc', cellClass: 'num', title: 'The earliest date it was added to any of these playlists',
      cell: (v) => fmtDate(v.first_added_s) },
    { id: 'last', label: 'Last watched', width: 13, sort: 'desc', cellClass: 'num', cell: (v) => fmtDate(v.last_watch_s) },
  ]
  const sub = !first || count === undefined ? <Ph width="16em" />
    : `${plural(first.total, 'video')} from ${plural(count, 'playlist')}, ${fmtNumber(first.in_several)} in more than one`
  return (
    <div className="page">
      <PageHead title="Playlists" sub={sub} />
      <FilterBar showPlatform={false} showPeriod={false} showAds={false} />
      <LibraryTable name="playlist-union" label="Videos of the chosen playlists" columns={columns} paging={paging} sorting={sorting} rowKey={(v) => v.video_id}
        emptyTitle={chosen?.length === 0 ? 'No playlists chosen' : several ? 'No video is in more than one of these playlists' : 'No videos match'}
        emptyText={chosen?.length === 0 ? 'Choose playlists to see their videos together.' : undefined}
        toolbar={<>
          <ViewSwitch view={view} setView={setView} />
          <PlaylistPicker all={all.data?.rows ?? []} chosen={chosen} setChosen={setChosen} />
          <label className="check"><input type="checkbox" checked={!!several} onChange={(e) => setSeveral(e.target.checked ? '1' : null)} />In more than one</label>
          <LibrarySearch label="Search these videos" placeholder="Search titles and channels" />
        </>} />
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
  const listUrl = `/playlists${search}${search ? '&' : '?'}view=playlists`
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
    { id: 'title', label: 'Video', width: 50, sort: 'asc', cellClass: 'title-cell', cell: (v) => <ListVideo row={v} search={search} /> },
    { id: 'watches', label: 'Watches', width: 12, sort: 'desc', right: true, cellClass: 'num', cell: (v) => <CountSplit n={v.watches} perAccount={v.per_account} /> },
    { id: 'added', label: 'Added', width: 15, sort: 'desc', cellClass: 'num', cell: (v) => fmtDate(v.time_s) },
    { id: 'last', label: 'Last watched', width: 17, sort: 'desc', cellClass: 'num', cell: (v) => fmtDate(v.last_watch_s) },
  ]
  if (info.error) return <div className="page"><PageHead title="Playlist" crumbs={<Link to={listUrl}>Playlists</Link>} /><ErrorBox error={info.error} /></div>
  const p = info.data?.playlist
  const started = details.isSuccess || images.isSuccess
  return (
    <div className="page">
      <PageHead title={p ? p.title ?? 'Untitled playlist' : 'Playlist'} crumbs={<Link to={listUrl}>Playlists</Link>}
        actions={p && <>
          {!p.from_file_only && <a className="btn ghost" href={`https://www.youtube.com/playlist?list=${id}`} target="_blank" rel="noreferrer noopener"><ExternalLink />Open on YouTube</a>}
          <button className="btn" onClick={() => details.mutate()} disabled={details.isPending}
            data-tooltip="Titles, channels and availability for this playlist's videos not downloaded yet"><RefreshCw />Download details</button>
          <button className="btn" onClick={() => images.mutate()} disabled={images.isPending}
            data-tooltip="Thumbnails for this playlist's videos not archived yet">Archive images</button>
        </>} />
      {started && <Notice>Download started for this playlist. Progress is on the <Link to={`/downloads${images.isSuccess ? '?kind=images' : ''}`}>Downloads</Link> page.</Notice>}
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
          <p className="secondary" style={{ marginTop: 'var(--ui-space-lg)', marginBottom: 0 }}>
            {plural(p.untitled, 'video has', 'videos have')} no title yet because {p.untitled === 1 ? 'it was' : 'they were'} never watched here. Download details to fill them in.
          </p>
        )}
      </section>
      <LibraryTable name="playlist-videos" label="Playlist videos" columns={columns} paging={paging} sorting={sorting} rowKey={(v) => `${v.position}-${v.video_id}`}
        emptyTitle={q ? 'No videos match' : 'This playlist is empty'} toolbar={<LibrarySearch label="Search this playlist" placeholder="Search titles and channels" />} />
    </div>
  )
}
