import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Music2, Search } from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'
import { Link } from 'react-router'
import { api, qs } from '../api/client'
import type { Page, VideoRow } from '../api/types'
import { FilterBar, PageHead } from '../components/layout'
import { AccountSplit, Availability, Changed, Empty, ErrorBox, LoadingRows, Pager, Ph, SortHeader, Thumb, YearBars } from '../components/ui'
import { useColumnLayout } from '../lib/columns'
import { fmtDate, fmtDuration, fmtNumber } from '../lib/format'
import { useFilters, useFilterSearch, useParam, useSort } from '../state/filters'
import { useDebounced } from '../state/queries'

type Col = 'video' | 'watches' | 'accounts' | 'first' | 'last' | 'years'
const COLUMNS: readonly Col[] = ['video', 'watches', 'accounts', 'first', 'last', 'years']

export function Videos() {
  const [filters] = useFilters()
  const search = useFilterSearch()
  const [sort, desc, onSort] = useSort('watches')
  const [pageS, setPage] = useParam('page', '1')
  const [q, setQ] = useParam('q', '')
  const [text, setText] = useState(q)
  const debounced = useDebounced(text)
  useEffect(() => { if (debounced !== q) setQ(debounced) }, [debounced, q, setQ])
  const columns = useColumnLayout('videos', COLUMNS)
  const page = Number(pageS) || 1
  const pageSize = 50
  const data = useQuery({
    queryKey: ['videos', filters, sort, desc, page, q],
    queryFn: () => api.get<Page<VideoRow>>(`/api/videos${qs(filters, { sort, desc, page, page_size: pageSize, q })}`),
    placeholderData: keepPreviousData,
  })
  const years = (() => {
    const set = new Set<string>()
    data.data?.rows.forEach((r) => Object.keys(r.per_year).forEach((y) => set.add(y)))
    const list = [...set].sort()
    if (!list.length) return []
    const out = []
    for (let y = Number(list[0]); y <= Number(list[list.length - 1]); y++) out.push(String(y))
    return out
  })()

  const sortable = (id: Col, label: string, extra: { right?: boolean; title?: string; firstDesc?: boolean } = {}) => (
    <SortHeader key={id} label={label} field={id} sort={sort} desc={desc} onSort={onSort} thProps={columns.headerProps(id)} {...extra}>
      {columns.resizer(id)}
    </SortHeader>
  )
  const head: Record<Col, ReactNode> = {
    video: sortable('video', 'Video', { firstDesc: false, title: 'Sort by title' }),
    watches: sortable('watches', 'Watches', { right: true }),
    accounts: sortable('accounts', 'Accounts', { title: 'Accounts that watched it' }),
    first: sortable('first', 'First watched'),
    last: sortable('last', 'Last watched'),
    years: (
      <th key="years" {...columns.headerProps('years')} tabIndex={0} title={years.length ? `${years[0]} to ${years[years.length - 1]}` : undefined}>Per year{columns.resizer('years')}</th>
    ),
  }
  const cell = (id: Col, v: VideoRow): ReactNode => {
    switch (id) {
      case 'video': return (
        <td key={id} className="title-cell">
          <Link to={`/videos/${v.video_id}${search}`} className="cell-video">
            <Thumb videoId={v.video_id} archived={v.archived} />
            <span className="text">
              <span className="t" title={v.title ?? undefined}>{v.title ?? <span className="muted">Title unknown ({v.video_id})</span>}</span>
              {/* Marks sit on the channel line, so every row has the same two lines and height. */}
              <span className="c">
                <span className="c-text">{v.channel_name ?? 'Channel unknown'}{v.duration_s ? `, ${fmtDuration(v.duration_s)}` : ''}</span>
                {v.music && <span className="badge mini" title="Music video: played on YouTube Music at least once"><Music2 aria-hidden="true" />Music</span>}
                <Availability value={v.availability} />
                {v.title_changed && <Changed label="Title changed" />}
              </span>
            </span>
          </Link>
        </td>
      )
      case 'watches': return <td key={id} className="r num"><b>{fmtNumber(v.watches)}</b></td>
      case 'accounts': return <td key={id}><span className="row" style={{ gap: 8, flexWrap: 'nowrap' }}><AccountSplit perAccount={v.per_account} /><span className="num muted">{v.accounts}</span></span></td>
      case 'first': return <td key={id} className="num">{fmtDate(v.first_s)}</td>
      case 'last': return <td key={id} className="num">{fmtDate(v.last_s)}</td>
      case 'years': return <td key={id}><YearBars perYear={v.per_year} years={years} /></td>
    }
  }

  return (
    <div className="page">
      <PageHead title="Videos" sub={data.data ? `${fmtNumber(data.data.total)} videos in this selection` : <Ph width="12em" />} />
      <FilterBar />
      <section className="card flush" aria-label="Videos">
        <div className="toolbar">
          <div className="row" style={{ position: 'relative' }}>
            <Search size={15} className="muted" style={{ position: 'absolute', left: 9 }} aria-hidden="true" />
            <input className="input search" style={{ paddingLeft: 30 }} placeholder="Search titles, channels or IDs" value={text}
              onChange={(e) => setText(e.target.value)} aria-label="Search videos" />
          </div>
          <span className="spacer" />
          {data.isFetching && <span className="muted" style={{ fontSize: 12 }}>Updating</span>}
          {columns.customized && <button className="btn ghost small" onClick={columns.reset} title="Restore the default column order and widths">Reset columns</button>}
        </div>
        {data.error && <div style={{ padding: 16 }}><ErrorBox error={data.error} /></div>}
        {!data.data && !data.error && <LoadingRows />}
        {data.data && !data.data.rows.length && <Empty title="No videos match">Try another account, period or search.</Empty>}
        {data.data && data.data.rows.length > 0 && (
          <div className={data.isPlaceholderData ? 'stale' : undefined}>
            <div className="table-wrap">
              <table {...columns.tableProps('data')}>
                <thead><tr>{columns.order.map((id) => head[id])}</tr></thead>
                <tbody>
                  {data.data.rows.map((v) => <tr key={v.video_id}>{columns.order.map((id) => cell(id, v))}</tr>)}
                </tbody>
              </table>
            </div>
            <Pager page={page} pageSize={pageSize} total={data.data.total} onPage={(p) => setPage(String(p))} noun="videos" />
          </div>
        )}
      </section>
    </div>
  )
}
