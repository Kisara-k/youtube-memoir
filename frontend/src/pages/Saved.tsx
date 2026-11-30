import type { SavedRow } from '../api/types'
import { FilterBar, PageHead } from '../components/layout'
import { LibrarySearch, LibraryTable, type TableColumn } from '../components/LibraryTable'
import { AccountMarks, ListVideoCell } from '../components/lists'
import { Ph } from '../components/ui'
import { clipStart, fmtDate, fmtDuration, fmtNumber, plural } from '../lib/format'
import { useFilters, useFilterSearch, useParam, useSort } from '../state/filters'
import { usePagedRows, useStartingPage } from '../state/paging'

const VIEWS = [
  { kind: 'clip', label: 'Clips', noun: 'clip', sort: 'time', desc: true },
  { kind: 'music', label: 'Music library', noun: 'library song', sort: 'title', desc: false },
  { kind: 'upload', label: 'Uploads', noun: 'uploaded video', sort: 'time', desc: true },
] as const

function Watches({ row }: { row: SavedRow }) {
  return row.watches ? <b>{fmtNumber(row.watches)}</b> : <span className="muted">Not watched</span>
}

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
  const video = (r: SavedRow, sub?: string | null) => r.video_id
    ? <ListVideoCell videoId={r.video_id} title={r.video_title} channel={r.video_channel_name} availability={r.availability}
      titleChanged={r.title_changed} archived={r.archived} search={search} sub={sub} />
    : <span className="muted">No video</span>
  const accounts: TableColumn<SavedRow> = { id: 'accounts', label: 'Account', width: 12, cell: (r) => <AccountMarks ids={r.account_ids} names /> }
  const columns: Record<string, TableColumn<SavedRow>[]> = {
    clip: [
      { id: 'title', label: 'Clip', width: 24, sort: 'asc', cell: (r) => r.video_id
        ? <a href={`https://www.youtube.com/clip/${r.item_id}`} target="_blank" rel="noreferrer noopener" data-tooltip={r.title ?? undefined}>{r.title ?? 'Untitled clip'}</a>
        : <span data-tooltip={r.title ?? undefined}>{r.title ?? 'Untitled clip'}</span> },
      { id: 'video', label: 'From video', width: 34, sort: 'asc', cellClass: 'title-cell', cell: (r) => video(r) },
      { id: 'part', label: 'Part', width: 16, cellClass: 'num', title: 'Where the clip starts, and its length',
        cell: (r) => r.start_s == null ? <span className="muted">Unknown</span>
          : <span>{clipStart(r.start_s)}{r.duration_s != null ? ` for ${fmtDuration(Math.round(r.duration_s))}` : ''}</span> },
      { id: 'time', label: 'Made', width: 14, sort: 'desc', cellClass: 'num', cell: (r) => fmtDate(r.time_s) },
      accounts,
    ],
    music: [
      { id: 'title', label: 'Song', width: 22, sort: 'asc', cell: (r) => <b title={r.title ?? undefined}>{r.title ?? 'Untitled'}</b> },
      { id: 'artist', label: 'Artist and album', width: 22, cell: (r) => <span className="secondary">{[...(r.artists ?? []), r.album].filter(Boolean).join(', ') || 'Unknown'}</span> },
      { id: 'video', label: 'Video', width: 32, sort: 'asc', cellClass: 'title-cell', cell: (r) => video(r) },
      { id: 'watches', label: 'Watches', width: 12, sort: 'desc', right: true, cellClass: 'num', cell: (r) => <Watches row={r} /> },
      accounts,
    ],
    upload: [
      { id: 'video', label: 'Video', width: 46, sort: 'asc', cellClass: 'title-cell', cell: (r) => video(r, [r.category, r.privacy].filter(Boolean).join(', ')) },
      { id: 'length', label: 'Length', width: 10, right: true, cellClass: 'num', cell: (r) => fmtDuration(r.duration_s) || 'Unknown' },
      { id: 'time', label: 'Published', width: 15, sort: 'desc', cellClass: 'num', cell: (r) => fmtDate(r.time_s) },
      { id: 'watches', label: 'Your watches', width: 15, sort: 'desc', right: true, cellClass: 'num', cell: (r) => <Watches row={r} /> },
      accounts,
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
