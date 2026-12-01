import type { SavedRow } from '../api/types'
import { FilterBar, PageHead } from '../components/layout'
import { LibrarySearch, LibraryTable, type TableColumn } from '../components/LibraryTable'
import { AccountMarks } from '../components/lists'
import { CountSplit, Ph } from '../components/ui'
import { ListVideo } from '../components/VideoCell'
import { clipStart, fmtDate, fmtDuration, plural } from '../lib/format'
import { useFilters, useFilterSearch, useParam, useSort } from '../state/filters'
import { usePagedRows, useStartingPage } from '../state/paging'

const VIEWS = [
  { kind: 'clip', label: 'Clips', noun: 'clip', sort: 'time', desc: true },
  { kind: 'music', label: 'Music library', noun: 'library song', sort: 'title', desc: false },
  { kind: 'upload', label: 'Uploads', noun: 'uploaded video', sort: 'time', desc: true },
] as const

export function Saved() {
  const [filters] = useFilters()
  const search = useFilterSearch()
  const [kind, setKind] = useParam('kind', 'clip')
  const view = VIEWS.find((v) => v.kind === kind) ?? VIEWS[0]
  const sorting = useSort(view.sort, view.desc)
  const [sort, desc] = sorting
  const [q] = useParam('q', '')
  const page = useStartingPage()
  const paging = usePagedRows<SavedRow>('/api/saved', filters, { kind: view.kind, sort, desc, q }, 100, page)
  const video: TableColumn<SavedRow> = { id: 'video', label: 'Video', width: 31, sort: 'asc', cellClass: 'title-cell',
    cell: (r) => <ListVideo row={r} search={search} none="Video unknown" /> }
  const watches: TableColumn<SavedRow> = { id: 'watches', label: 'Watches', width: 12, sort: 'desc', right: true, cellClass: 'num',
    title: 'Your watches of the video', cell: (r) => r.video_id ? <CountSplit n={r.watches} perAccount={r.per_account} /> : null }
  const accounts: TableColumn<SavedRow> = { id: 'accounts', label: 'Accounts', width: 12, sort: 'desc', cell: (r) => <AccountMarks ids={r.account_ids} names /> }
  const columns: Record<string, TableColumn<SavedRow>[]> = {
    clip: [
      video,
      { id: 'title', label: 'Clip', width: 20, sort: 'asc', cell: (r) => r.video_id
        ? <a href={`https://www.youtube.com/clip/${r.item_id}`} target="_blank" rel="noreferrer noopener" data-tooltip={r.title ?? undefined}>{r.title ?? 'Untitled clip'}</a>
        : <span data-tooltip={r.title ?? undefined}>{r.title ?? 'Untitled clip'}</span> },
      { id: 'part', label: 'Part', width: 12, sort: 'asc', cellClass: 'num', title: 'Where the clip starts, and its length',
        cell: (r) => r.start_s == null ? <span className="muted">Unknown</span>
          : <span>{clipStart(r.start_s)}{r.duration_s != null ? ` for ${fmtDuration(Math.round(r.duration_s))}` : ''}</span> },
      watches,
      accounts,
      { id: 'time', label: 'Made', width: 13, sort: 'desc', cellClass: 'num', cell: (r) => fmtDate(r.time_s) },
    ],
    music: [
      video,
      { id: 'title', label: 'Song', width: 18, sort: 'asc', cell: (r) => <b data-tooltip={r.title ?? undefined}>{r.title ?? 'Untitled'}</b> },
      { id: 'artist', label: 'Artist and album', width: 18, cell: (r) => <span className="secondary">{[...(r.artists ?? []), r.album].filter(Boolean).join(', ') || 'Unknown'}</span> },
      watches,
      accounts,
      { id: 'last', label: 'Last watched', width: 13, sort: 'desc', cellClass: 'num', cell: (r) => fmtDate(r.last_watch_s) },
    ],
    upload: [
      // Takeout's own metadata names an upload even before its details are downloaded.
      { ...video, width: 44, cell: (r) => <ListVideo row={{ ...r, video_title: r.video_title ?? r.title }} search={search} /> },
      { id: 'privacy', label: 'Visibility', width: 12, sort: 'asc', cell: (r) => (
        <span data-tooltip={r.category ? `Category: ${r.category}` : undefined}>{r.privacy ?? <span className="muted">Unknown</span>}</span>
      ) },
      watches,
      accounts,
      { id: 'time', label: 'Published', width: 13, sort: 'desc', cellClass: 'num', cell: (r) => fmtDate(r.time_s) },
    ],
  }
  return (
    <div className="page">
      <PageHead title="Clips and more" sub={paging.total === undefined ? <Ph width="12em" /> : plural(paging.total, view.noun)} />
      <FilterBar showPlatform={false} showPeriod={false} showAds={false} />
      <LibraryTable key={view.kind} name={`saved-${view.kind}`} label={view.label} columns={columns[view.kind]} paging={paging} sorting={sorting}
        rowKey={(r) => r.item_id} emptyTitle={q ? 'Nothing matches' : `No ${view.noun}s`}
        emptyText="These lists come from Takeout archives that include them."
        toolbar={<>
          <div className="seg" role="group" aria-label="List">
            {VIEWS.map((v) => <button key={v.kind} aria-pressed={view.kind === v.kind} onClick={() => setKind(v.kind)}>{v.label}</button>)}
          </div>
          <LibrarySearch label={`Search ${view.label.toLowerCase()}`} placeholder="Search titles" />
        </>} />
    </div>
  )
}
