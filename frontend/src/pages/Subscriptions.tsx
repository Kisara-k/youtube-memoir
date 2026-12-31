import { Link } from 'react-router'
import type { SubscriptionRow } from '../api/types'
import { FilterBar, PageHead } from '../components/layout'
import { LibrarySearch, LibraryTable, type TableColumn } from '../components/LibraryTable'
import { AccountMarks } from '../components/lists'
import { Availability, Avatar, Changed, CountSplit, Ph } from '../components/ui'
import { blobUrl, fmtDate, fmtNumber, plural } from '../lib/format'
import { useFilters, useFilterSearch, useParam, useSort } from '../state/filters'
import { usePagedRows, useStartingPage } from '../state/paging'
import { ToggleBar } from '../theme-kit/ui/ToggleBar'

const SHOW = [['all', 'All'], ['watched', 'Watched'], ['unwatched', 'Never watched']] as const

export function Subscriptions() {
  const [filters] = useFilters()
  const search = useFilterSearch()
  const sorting = useSort('watches')
  const [sort, desc] = sorting
  const [q] = useParam('q', '')
  const [only, setOnly] = useParam('only', 'all')
  const page = useStartingPage()
  const paging = usePagedRows<SubscriptionRow>('/api/subscriptions', filters, { sort, desc, q, only }, 100, page)
  const columns: TableColumn<SubscriptionRow>[] = [
    { id: 'name', label: 'Channel', width: 40, sort: 'asc', cellClass: 'title-cell', cell: (c) => (
      <Link to={`/channels/${c.channel_id}${search}`} className="cell-video">
        <Avatar name={c.name} src={c.archived?.avatar ? blobUrl(c.archived.avatar) : c.avatar_url} />
        <span className="text"><span className="t truncate">{c.name ?? c.channel_id}</span><span className="c"><span className="c-text truncate">{c.handle ?? c.channel_id}</span></span></span>
        <Availability value={c.availability} />
        {c.name_changed && <Changed label="Renamed" />}
      </Link>
    ) },
    { id: 'watches', label: 'Watches', width: 13, sort: 'desc', right: true, cellClass: 'num', cell: (c) => <CountSplit n={c.watches} perAccount={c.per_account} /> },
    { id: 'videos', label: 'Videos', width: 10, sort: 'desc', right: true, cellClass: 'num', cell: (c) => fmtNumber(c.videos) },
    { id: 'accounts', label: 'Subscribed on', width: 12, sort: 'desc', cell: (c) => <AccountMarks ids={c.account_ids} /> },
    { id: 'first', label: 'First watched', width: 12, sort: 'desc', cellClass: 'num', cell: (c) => fmtDate(c.first_s) },
    { id: 'last', label: 'Last watched', width: 13, sort: 'desc', cellClass: 'num', cell: (c) => fmtDate(c.last_s) },
  ]
  const sub = paging.total === undefined ? <Ph width="12em" />
    : `${plural(paging.total, 'subscribed channel')}${only === 'unwatched' ? ' never watched in this period' : only === 'watched' ? ' watched in this period' : ''}`
  return (
    <div className="page">
      <PageHead title="Subscriptions" sub={sub} />
      <FilterBar showPlatform={false} showAds={false} />
      <LibraryTable name="subscriptions" label="Subscriptions" columns={columns} paging={paging} sorting={sorting} rowKey={(c) => c.channel_id}
        emptyTitle={only === 'unwatched' ? 'Every subscribed channel was watched' : 'No subscriptions match'}
        emptyText="Subscriptions come from Takeout archives that include them, as of each account's newest export."
        toolbar={<>
          <ToggleBar aria-label="Show" value={only} onChange={setOnly} options={SHOW.map(([value, label]) => ({ value, label }))} />
          <LibrarySearch label="Search subscriptions" placeholder="Search channel names" />
        </>} />
    </div>
  )
}
