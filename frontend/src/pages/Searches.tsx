import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Search } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api, qs } from '../api/client'
import type { Page, SearchRow, SeriesPoint } from '../api/types'
import { ActivityChart, type Granularity } from '../components/charts'
import { FilterBar, PageHead } from '../components/layout'
import { AccountDot, Empty, ErrorBox, LoadingRows, Pager, Ph, SortHeader } from '../components/ui'
import { fmtDate, fmtDateTime, fmtNumber } from '../lib/format'
import { useFilters, useParam } from '../state/filters'
import { useAccounts, useDebounced } from '../state/queries'

interface ActivityRow { id: number; account_id: number; item_key: string; time_s: number; time_ms: number | null }

export function Searches() {
  const [filters] = useFilters()
  const [view, setView] = useParam('view', 'terms')
  const [sort, setSort] = useParam('sort', 'count')
  const [dir, setDir] = useParam('dir', 'desc')
  const [pageS, setPage] = useParam('page', '1')
  const [q, setQ] = useParam('q', '')
  const [text, setText] = useState(q)
  const debounced = useDebounced(text)
  useEffect(() => { if (debounced !== q) setQ(debounced) }, [debounced, q, setQ])
  const [granularity, setGranularity] = useState<Granularity>('month')
  const page = Number(pageS) || 1
  const { labelFor } = useAccounts()
  const terms = useQuery({
    queryKey: ['searches', filters, sort, dir, page, q],
    queryFn: () => api.get<Page<SearchRow>>(`/api/searches${qs(filters, { sort, desc: dir === 'desc', page, q })}`),
    enabled: view === 'terms', placeholderData: keepPreviousData,
  })
  const list = useQuery({
    queryKey: ['activity', 'search', filters, page, q],
    queryFn: () => api.get<Page<ActivityRow>>(`/api/activity${qs(filters, { kind: 'search', page, q })}`),
    enabled: view === 'list', placeholderData: keepPreviousData,
  })
  const series = useQuery({
    queryKey: ['timeline', filters, 'search', granularity],
    queryFn: () => api.get<SeriesPoint[]>(`/api/timeline${qs(filters, { kind: 'search', granularity })}`),
    placeholderData: keepPreviousData,
  })
  const onSort = (field: string, desc: boolean) => { setSort(field); setDir(desc ? 'desc' : 'asc') }
  const active = view === 'terms' ? terms : list

  return (
    <div className="page">
      <PageHead title="Searches" sub={!active.data ? <Ph width="12em" /> : view === 'terms' && terms.data
        ? `${fmtNumber(terms.data.total)} distinct search terms` : `${fmtNumber(list.data?.total ?? 0)} searches`} />
      <FilterBar showPlatform={false} />
      <section className="card" aria-label="Searches over time">
        <div className="card-head">
          <h2>Searches over time</h2>
          <div className="seg" role="group" aria-label="Granularity">
            {(['day', 'week', 'month', 'year'] as Granularity[]).map((g) => (
              <button key={g} aria-pressed={granularity === g} onClick={() => setGranularity(g)}>{g[0].toUpperCase() + g.slice(1)}</button>
            ))}
          </div>
        </div>
        <div className={series.isPlaceholderData ? 'stale' : undefined}>
          <ActivityChart data={series.data} granularity={granularity} height={180} unit="searches" />
        </div>
      </section>
      <section className="card flush" aria-label="Search terms">
        <div className="toolbar">
          <div className="seg" role="group" aria-label="View">
            <button aria-pressed={view === 'terms'} onClick={() => setView('terms')}>Top terms</button>
            <button aria-pressed={view === 'list'} onClick={() => setView('list')}>Every search</button>
          </div>
          <div className="row" style={{ position: 'relative' }}>
            <Search size={15} className="muted" style={{ position: 'absolute', left: 9 }} aria-hidden="true" />
            <input className="input search" style={{ paddingLeft: 30 }} placeholder="Filter search terms" value={text} onChange={(e) => setText(e.target.value)} aria-label="Filter search terms" />
          </div>
        </div>
        {active.error && <div style={{ padding: 16 }}><ErrorBox error={active.error} /></div>}
        {!active.data && !active.error && <LoadingRows />}
        {view === 'terms' && terms.data && (terms.data.rows.length ? (
          <>
            <div className="table-wrap">
              <table className="data">
                <thead>
                  <tr>
                    <SortHeader label="Term" field="term" sort={sort} desc={dir === 'desc'} onSort={onSort} />
                    <SortHeader label="Times" field="count" sort={sort} desc={dir === 'desc'} onSort={onSort} right />
                    <th>Accounts</th>
                    <SortHeader label="First searched" field="first" sort={sort} desc={dir === 'desc'} onSort={onSort} />
                    <SortHeader label="Last searched" field="last" sort={sort} desc={dir === 'desc'} onSort={onSort} />
                  </tr>
                </thead>
                <tbody>
                  {terms.data.rows.map((r) => (
                    <tr key={r.term}>
                      <td style={{ width: '45%' }}><a href={`https://www.youtube.com/results?search_query=${encodeURIComponent(r.term)}`} target="_blank" rel="noreferrer noopener">{r.term}</a></td>
                      <td className="r num"><b>{fmtNumber(r.count)}</b></td>
                      <td><span className="row" style={{ gap: 4 }} title={r.account_ids.map(labelFor).join(', ')}>{r.account_ids.map((id) => <AccountDot key={id} id={id} />)}</span></td>
                      <td className="num">{fmtDate(r.first_s)}</td>
                      <td className="num">{fmtDate(r.last_s)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pager page={page} pageSize={terms.data.page_size} total={terms.data.total} onPage={(p) => setPage(String(p))} noun="terms" />
          </>
        ) : <Empty title="No searches match" />)}
        {view === 'list' && list.data && (list.data.rows.length ? (
          <>
            <div className="table-wrap">
              <table className="data">
                <thead><tr><th>When</th><th>Search</th><th>Account</th></tr></thead>
                <tbody>
                  {list.data.rows.map((r) => (
                    <tr key={r.id}>
                      <td className="num" style={{ width: 200 }}>{fmtDateTime(r.time_s, r.time_ms)}</td>
                      <td>{r.item_key}</td>
                      <td><span className="row" style={{ gap: 6 }}><AccountDot id={r.account_id} />{labelFor(r.account_id)}</span></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pager page={page} pageSize={list.data.page_size} total={list.data.total} onPage={(p) => setPage(String(p))} noun="searches" />
          </>
        ) : <Empty title="No searches match" />)}
      </section>
    </div>
  )
}
