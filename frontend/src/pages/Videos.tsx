import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Music2, Search } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { api, qs } from '../api/client'
import type { Page, VideoRow } from '../api/types'
import { FilterBar, PageHead } from '../components/layout'
import { AccountSplit, Availability, Changed, Empty, ErrorBox, LoadingRows, Pager, Ph, SortHeader, Thumb, YearBars } from '../components/ui'
import { fmtDate, fmtDuration, fmtNumber } from '../lib/format'
import { useFilters, useFilterSearch, useParam } from '../state/filters'
import { useDebounced } from '../state/queries'

export function Videos() {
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
  const pageSize = 50
  const data = useQuery({
    queryKey: ['videos', filters, sort, dir, page, q],
    queryFn: () => api.get<Page<VideoRow>>(`/api/videos${qs(filters, { sort, desc: dir === 'desc', page, page_size: pageSize, q })}`),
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
  const onSort = (field: string, desc: boolean) => { setSort(field); setDir(desc ? 'desc' : 'asc') }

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
        </div>
        {data.error && <div style={{ padding: 16 }}><ErrorBox error={data.error} /></div>}
        {!data.data && !data.error && <LoadingRows />}
        {data.data && !data.data.rows.length && <Empty title="No videos match">Try another account, period or search.</Empty>}
        {data.data && data.data.rows.length > 0 && (
          <div className={data.isPlaceholderData ? 'stale' : undefined}>
            <div className="table-wrap">
              <table className="data">
                <thead>
                  <tr>
                    <th>Video</th>
                    <SortHeader label="Watches" field="watches" sort={sort} desc={dir === 'desc'} onSort={onSort} right />
                    <SortHeader label="Accounts" field="accounts" sort={sort} desc={dir === 'desc'} onSort={onSort} title="Accounts that watched it" />
                    <SortHeader label="First watched" field="first" sort={sort} desc={dir === 'desc'} onSort={onSort} />
                    <SortHeader label="Last watched" field="last" sort={sort} desc={dir === 'desc'} onSort={onSort} />
                    <th title={years.length ? `${years[0]} to ${years[years.length - 1]}` : undefined}>Per year</th>
                  </tr>
                </thead>
                <tbody>
                  {data.data.rows.map((v) => (
                    <tr key={v.video_id}>
                      <td className="title-cell">
                        <Link to={`/videos/${v.video_id}${search}`} className="cell-video">
                          <Thumb videoId={v.video_id} archived={v.archived} />
                          <span className="text">
                            <span className="t" title={v.title ?? undefined}>{v.title ?? <span className="muted">Title unknown ({v.video_id})</span>}</span>
                            <span className="c">
                              {v.channel_name ?? 'Channel unknown'}
                              {v.duration_s ? `, ${fmtDuration(v.duration_s)}` : ''}
                            </span>
                          </span>
                        </Link>
                        {(v.music || v.title_changed || !['available', 'unknown'].includes(v.availability)) ? (
                          <span className="row" style={{ marginTop: 2, marginLeft: 82, gap: 6 }}>
                            {v.music ? <span className="badge" title="Music video: played on YouTube Music at least once"><Music2 size={11} />&nbsp;Music</span> : null}
                            <Availability value={v.availability} />
                            {v.title_changed && <Changed label="Title changed" />}
                          </span>
                        ) : null}
                      </td>
                      <td className="r num"><b>{fmtNumber(v.watches)}</b></td>
                      <td><span className="row" style={{ gap: 8, flexWrap: 'nowrap' }}><AccountSplit perAccount={v.per_account} /><span className="num muted">{v.accounts}</span></span></td>
                      <td className="num">{fmtDate(v.first_s)}</td>
                      <td className="num">{fmtDate(v.last_s)}</td>
                      <td><YearBars perYear={v.per_year} years={years} /></td>
                    </tr>
                  ))}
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
