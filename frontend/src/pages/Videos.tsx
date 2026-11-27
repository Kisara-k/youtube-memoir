import { Music2 } from 'lucide-react'
import { Link } from 'react-router'
import type { VideoRow } from '../api/types'
import { FilterBar, PageHead } from '../components/layout'
import { LibrarySearch, LibraryTable, type TableColumn } from '../components/LibraryTable'
import { AccountSplit, Availability, Changed, Ph, Thumb, YearBars } from '../components/ui'
import { fmtDate, fmtDuration, fmtNumber } from '../lib/format'
import { useFilters, useFilterSearch, useParam, useSort } from '../state/filters'
import { usePagedRows, useStartingPage } from '../state/paging'

export function Videos() {
  const [filters] = useFilters()
  const search = useFilterSearch()
  const sorting = useSort('watches')
  const [sort, desc] = sorting
  const [q] = useParam('q', '')
  const [minimum, setMinimum] = useParam('min_watches', '')
  const minWatches = /^\d+$/.test(minimum) && Number.isSafeInteger(Number(minimum)) && Number(minimum) > 0
    ? Number(minimum) : undefined
  const page = useStartingPage()
  const paging = usePagedRows<VideoRow>('/api/videos', filters, { sort, desc, q, min_watches: minWatches }, 50, page)
  const activeYears = paging.rows?.flatMap((row) => Object.keys(row.per_year).map(Number)) ?? []
  const firstYear = activeYears.reduce((min, year) => Math.min(min, year), Infinity)
  const lastYear = activeYears.reduce((max, year) => Math.max(max, year), -Infinity)
  const years = activeYears.length ? Array.from({ length: lastYear - firstYear + 1 }, (_, index) => String(firstYear + index)) : []
  const columns: TableColumn<VideoRow>[] = [
    { id: 'video', label: 'Video', width: 38, sort: 'asc', title: 'Sort by title', cellClass: 'title-cell', cell: (v) => (
      <Link to={`/videos/${v.video_id}${search}`} className="cell-video">
        <Thumb videoId={v.video_id} archived={v.archived} />
        <span className="text">
          <span className="t" title={v.title ?? undefined}>{v.title ?? <span className="muted">Title unknown ({v.video_id})</span>}</span>
          <span className="c">
            <span className="c-text">{v.channel_name ?? 'Channel unknown'}{v.duration_s ? `, ${fmtDuration(v.duration_s)}` : ''}</span>
            {v.music && <span className="badge mini" title="Music video: played on YouTube Music at least once"><Music2 aria-hidden="true" />Music</span>}
            <Availability value={v.availability} />
            {v.title_changed && <Changed label="Title changed" />}
          </span>
        </span>
      </Link>
    ) },
    { id: 'watches', label: 'Watches', width: 12, sort: 'desc', right: true, cellClass: 'num', cell: (v) => <b>{fmtNumber(v.watches)}</b> },
    { id: 'accounts', label: 'Accounts', width: 12, sort: 'desc', title: 'Accounts that watched it', cell: (v) => (
      <span className="row" style={{ flexWrap: 'nowrap' }}><AccountSplit perAccount={v.per_account} /><span className="num muted">{v.accounts}</span></span>
    ) },
    { id: 'first', label: 'First watched', width: 15, sort: 'desc', cellClass: 'num', cell: (v) => fmtDate(v.first_s) },
    { id: 'last', label: 'Last watched', width: 15, sort: 'desc', cellClass: 'num', cell: (v) => fmtDate(v.last_s) },
    { id: 'years', label: 'Per year', width: 8, title: years.length ? `${years[0]} to ${years.at(-1)}` : undefined, cell: (v) => <YearBars perYear={v.per_year} years={years} /> },
  ]

  return <div className="page">
    <PageHead title="Videos" sub={paging.total === undefined ? <Ph width="12em" /> : `${fmtNumber(paging.total)} videos in this selection`} />
    <FilterBar />
    <LibraryTable name="videos" label="Videos" columns={columns} paging={paging} sorting={sorting} rowKey={(v) => v.video_id}
      emptyTitle="No videos match" emptyText="Try changing your filters or search."
      toolbar={<>
        <LibrarySearch label="Search videos" placeholder="Search titles, channels or IDs" />
        <label className="row">
          <span className="secondary">Min. watches</span>
          <input className="input num" inputMode="numeric" placeholder="Any" value={minWatches ? minimum : ''}
            style={{ width: '7ch' }} onChange={(event) => {
              const value = event.target.value
              if (/^\d*$/.test(value) && Number.isSafeInteger(Number(value))) setMinimum(Number(value) > 0 ? value : '')
            }} />
        </label>
      </>} />
  </div>
}
