import { Link } from 'react-router'
import type { MessagePage, MessageRow } from '../api/types'
import { ActivityChart } from '../components/charts'
import { FilterBar, PageHead } from '../components/layout'
import { LibrarySearch } from '../components/LibraryTable'
import { RichText } from '../components/lists'
import { ScrollMore } from '../components/ScrollMore'
import { AccountDot, Availability, Empty, ErrorBox, LoadingRows, Ph, Thumb } from '../components/ui'
import { fmtDateTime, plural } from '../lib/format'
import { useFilters, useFilterSearch, useParam } from '../state/filters'
import { usePagedRows, useStartingPage } from '../state/paging'
import { useAccounts } from '../state/queries'

const KINDS = [['comment', 'Comments', 'comment'], ['live_chat', 'Live chat', 'live chat message']] as const

function Message({ m, search }: { m: MessageRow; search: string }) {
  const { labelFor } = useAccounts()
  return (
    <article className="message">
      {m.video_id ? (
        <Link to={`/videos/${m.video_id}${search}`} className="message-video" aria-label={m.video_title ?? 'Video'}>
          <Thumb videoId={m.video_id} />
        </Link>
      ) : <span className="message-video" />}
      <div className="message-body">
        <div className="message-meta">
          <AccountDot id={m.account_id} />
          <span>{m.author_name ?? labelFor(m.account_id)}</span>
          <span className="muted num">{fmtDateTime(m.time_s)}</span>
          {m.is_reply && <span className="badge">Reply</span>}
          {m.price && m.price !== '0' && <span className="badge accent">Paid {m.price}</span>}
        </div>
        <p className="message-text"><RichText segments={m.segments} fallback={m.text} /></p>
        {m.video_id ? (
          <div className="message-on">
            On <Link to={`/videos/${m.video_id}${search}`}>{m.video_title ?? 'a video whose title is not downloaded yet'}</Link>
            {m.video_channel_name && <span className="muted"> from {m.video_channel_name}</span>}
            <Availability value={m.availability} />
          </div>
        ) : <div className="message-on muted">Not on a video (a post or a channel)</div>}
      </div>
    </article>
  )
}

export function Comments() {
  const [filters] = useFilters()
  const search = useFilterSearch()
  const [kind, setKind] = useParam('kind', 'comment')
  const [q] = useParam('q', '')
  const page = useStartingPage()
  const paging = usePagedRows<MessageRow>('/api/comments', filters, { kind, q }, 50, page)
  const first = paging.data?.pages[0] as MessagePage | undefined
  const noun = KINDS.find(([k]) => k === kind)?.[2] ?? 'comment'
  return (
    <div className="page">
      <PageHead title="Comments" sub={paging.total === undefined ? <Ph width="12em" /> : `${plural(paging.total, noun)} you wrote, newest first`} />
      <FilterBar showPlatform={false} showAds={false} />
      <section className="card" aria-label="Per year">
        <div className="card-head"><h2>{kind === 'comment' ? 'Comments' : 'Live chat messages'} per year</h2></div>
        <div className={paging.isPlaceholderData ? 'stale' : undefined}>
          <ActivityChart data={first?.timeline} granularity="year" height={160} unit={kind === 'comment' ? 'comments' : 'messages'} />
        </div>
      </section>
      <section className="card flush library-card" aria-label={kind === 'comment' ? 'Comments' : 'Live chat messages'}>
        <div className="toolbar">
          <div className="seg" role="group" aria-label="Kind">
            {KINDS.map(([value, label]) => <button key={value} aria-pressed={kind === value} onClick={() => setKind(value)}>{label}</button>)}
          </div>
          <LibrarySearch label="Search comments" placeholder="Search text and video titles" />
        </div>
        {paging.error && <div className="table-message"><ErrorBox error={paging.error} /></div>}
        {!paging.rows && !paging.error && <div className="library-loading"><LoadingRows /></div>}
        {paging.rows?.length === 0 && <Empty title={q ? 'Nothing matches' : `No ${noun}s`}>Comments and live chat come from Takeout archives that include them.</Empty>}
        {paging.rows && paging.rows.length > 0 && (
          <div className={`message-list${paging.isPlaceholderData ? ' stale' : ''}`} aria-busy={paging.isPlaceholderData}>
            {paging.rows.map((m) => <Message key={`${m.kind}-${m.item_id}`} m={m} search={search} />)}
            <ScrollMore paging={paging} />
          </div>
        )}
      </section>
    </div>
  )
}
