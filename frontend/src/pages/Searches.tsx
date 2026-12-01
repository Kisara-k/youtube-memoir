import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { api, qs } from '../api/client'
import type { SearchRow, SeriesPoint } from '../api/types'
import { ActivityChart, type Granularity } from '../components/charts'
import { FilterBar, PageHead } from '../components/layout'
import { LibrarySearch, LibraryTable, type TableColumn } from '../components/LibraryTable'
import { AccountDot, AccountSplit, Ph } from '../components/ui'
import { fmtDate, fmtDateTime, fmtNumber } from '../lib/format'
import { useFilters, useParam, useSort } from '../state/filters'
import { usePagedRows, useStartingPage } from '../state/paging'
import { useAccounts } from '../state/queries'

interface ActivityRow { id: number; account_id: number; item_key: string; time_s: number; time_ms: number | null }

export function Searches() {
  const [filters] = useFilters()
  const [view, setView] = useParam('view', 'terms')
  const showTerms = view !== 'list'
  const sorting = useSort('count')
  const [sort, desc] = sorting
  const [q] = useParam('q', '')
  const page = useStartingPage()
  const [granularity, setGranularity] = useState<Granularity>('month')
  const { labelFor } = useAccounts()
  const terms = usePagedRows<SearchRow>('/api/searches', filters, { sort, desc, q }, 50, page, showTerms)
  const activity = usePagedRows<ActivityRow>('/api/activity', filters, { kind: 'search', q }, 50, page, !showTerms)
  const series = useQuery({
    queryKey: ['timeline', filters, 'search', granularity],
    queryFn: () => api.get<SeriesPoint[]>(`/api/timeline${qs(filters, { kind: 'search', granularity })}`),
    placeholderData: keepPreviousData,
  })
  const total = showTerms ? terms.total : activity.total
  const termColumns: TableColumn<SearchRow>[] = [
    { id: 'term', label: 'Term', width: 44, sort: 'asc', cell: (r) => (
      <a href={`https://www.youtube.com/results?search_query=${encodeURIComponent(r.term)}`} title={r.term} target="_blank" rel="noreferrer noopener">{r.term}</a>
    ) },
    { id: 'count', label: 'Times', width: 9, sort: 'desc', right: true, cellClass: 'num', cell: (r) => <b>{fmtNumber(r.count)}</b> },
    { id: 'accounts', label: 'Accounts', width: 16, sort: 'desc', title: 'Accounts that searched it', cell: (r) => (
      <span className="row" style={{ flexWrap: 'nowrap' }}><AccountSplit perAccount={r.per_account} /><span className="num muted">{r.accounts}</span></span>
    ) },
    { id: 'first', label: 'First searched', width: 16, sort: 'desc', cellClass: 'num', cell: (r) => fmtDate(r.first_s) },
    { id: 'last', label: 'Last searched', width: 15, sort: 'desc', cellClass: 'num', cell: (r) => fmtDate(r.last_s) },
  ]
  const activityColumns: TableColumn<ActivityRow>[] = [
    { id: 'when', label: 'When', width: 22, cellClass: 'num', cell: (r) => fmtDateTime(r.time_s, r.time_ms) },
    { id: 'search', label: 'Search', width: 55, cell: (r) => <span title={r.item_key}>{r.item_key}</span> },
    { id: 'account', label: 'Account', width: 23, cell: (r) => <span className="account-marks"><AccountDot id={r.account_id} />{labelFor(r.account_id)}</span> },
  ]
  const toolbar = <>
    <div className="seg" role="group" aria-label="View">
      <button aria-pressed={showTerms} onClick={() => setView('terms')}>Top terms</button>
      <button aria-pressed={!showTerms} onClick={() => setView('list')}>Every search</button>
    </div>
    <LibrarySearch label="Filter search terms" placeholder="Filter search terms" />
  </>

  return <div className="page">
    <PageHead title="Searches" sub={total === undefined ? <Ph width="12em" /> : `${fmtNumber(total)} ${showTerms ? 'distinct search terms' : 'searches'}`} />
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
    {showTerms ? (
      <LibraryTable key="search-terms" name="search-terms" label="Search terms" columns={termColumns} paging={terms}
        sorting={sorting} rowKey={(r) => r.term} toolbar={toolbar} emptyTitle="No searches match" />
    ) : (
      <LibraryTable key="search-activity" name="search-activity" label="Search activity" columns={activityColumns} paging={activity}
        rowKey={(r) => r.id} toolbar={toolbar} emptyTitle="No searches match" />
    )}
  </div>
}
