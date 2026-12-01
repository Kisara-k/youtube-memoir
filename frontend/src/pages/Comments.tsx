import type { MessagePage, MessageRow } from '../api/types'
import { ActivityChart } from '../components/charts'
import { FilterBar, PageHead } from '../components/layout'
import { LibrarySearch, LibraryTable, type TableColumn } from '../components/LibraryTable'
import { AccountMarks, RichText } from '../components/lists'
import { CountSplit, Ph } from '../components/ui'
import { ListVideo } from '../components/VideoCell'
import { fmtDate, fmtDateTime, plural } from '../lib/format'
import { useFilters, useFilterSearch, useParam, useSort } from '../state/filters'
import { usePagedRows, useStartingPage } from '../state/paging'

const KINDS = [['comment', 'Comments', 'comment'], ['live_chat', 'Live chat', 'live chat message']] as const

/** The message itself: two lines at most in the table, the whole text in its tooltip. */
function MessageCell({ m }: { m: MessageRow }) {
  return (
    <span className="cell-message" data-tooltip={m.text.length > 90 ? m.text : undefined}>
      {m.is_reply && <span className="badge mini">Reply</span>}
      {m.price && m.price !== '0' && <span className="badge mini accent">Paid {m.price}</span>}
      <RichText segments={m.segments} fallback={m.text} />
    </span>
  )
}

export function Comments() {
  const [filters] = useFilters()
  const search = useFilterSearch()
  const [kind, setKind] = useParam('kind', 'comment')
  const sorting = useSort('time')
  const [sort, desc] = sorting
  const [q] = useParam('q', '')
  const page = useStartingPage()
  const paging = usePagedRows<MessageRow>('/api/comments', filters, { kind, sort, desc, q }, 100, page)
  const first = paging.data?.pages[0] as MessagePage | undefined
  const noun = KINDS.find(([k]) => k === kind)?.[2] ?? 'comment'
  const label = kind === 'comment' ? 'Comments' : 'Live chat messages'
  const columns: TableColumn<MessageRow>[] = [
    { id: 'video', label: 'Video', width: 30, sort: 'asc', cellClass: 'title-cell', cell: (m) => <ListVideo row={m} search={search} /> },
    { id: 'text', label: kind === 'comment' ? 'Comment' : 'Message', width: 35, sort: 'asc', cellClass: 'message-cell', cell: (m) => <MessageCell m={m} /> },
    { id: 'watches', label: 'Watches', width: 11, sort: 'desc', right: true, cellClass: 'num', title: 'Your watches of the video, in any period',
      cell: (m) => m.video_id ? <CountSplit n={m.watches} perAccount={m.per_account} /> : null },
    { id: 'account', label: 'Account', width: 12, sort: 'asc', cell: (m) => (
      <span data-tooltip={m.author_name ? `Written as ${m.author_name}` : undefined}><AccountMarks ids={[m.account_id]} names /></span>
    ) },
    { id: 'time', label: 'Written', width: 12, sort: 'desc', cellClass: 'num', cell: (m) => <span data-tooltip={fmtDateTime(m.time_s)}>{fmtDate(m.time_s)}</span> },
  ]
  return (
    <div className="page">
      <PageHead title="Comments" sub={paging.total === undefined ? <Ph width="12em" /> : `${plural(paging.total, noun)} you wrote`} />
      <FilterBar showPlatform={false} showAds={false} />
      <section className="card" aria-label="Per year">
        <div className="card-head"><h2>{label} per year</h2></div>
        <div className={paging.isPlaceholderData ? 'stale' : undefined}>
          <ActivityChart data={first?.timeline} granularity="year" height={160} unit={kind === 'comment' ? 'comments' : 'messages'} />
        </div>
      </section>
      <LibraryTable key={kind} name={`messages-${kind}`} label={label} columns={columns} paging={paging} sorting={sorting}
        rowKey={(m) => `${m.kind}-${m.item_id}`} emptyTitle={q ? 'Nothing matches' : `No ${noun}s`}
        emptyText="Comments and live chat come from Takeout archives that include them."
        toolbar={<>
          <div className="seg" role="group" aria-label="Kind">
            {KINDS.map(([value, text]) => <button key={value} aria-pressed={kind === value} onClick={() => setKind(value)}>{text}</button>)}
          </div>
          <LibrarySearch label="Search comments" placeholder="Search text and video titles" />
        </>} />
    </div>
  )
}
