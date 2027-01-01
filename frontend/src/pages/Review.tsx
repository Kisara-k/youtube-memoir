import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { GitMerge } from 'lucide-react'
import { Link } from 'react-router'
import { api } from '../api/client'
import type { NearPair, Settings } from '../api/types'
import { PageHead } from '../components/layout'
import { AccountDot, Empty, ErrorBox, LoadingRows } from '../components/ui'
import { fmtDateTime, fmtSpan } from '../lib/format'
import { toast } from '../theme-kit/ui/toast'
import { UndoButton } from '../theme-kit/ui/UndoButton'

const STATUS: Record<NearPair['status'], { label: string; cls: string }> = {
  pending: { label: 'Needs review', cls: 'accent' },
  auto: { label: 'Merged automatically', cls: '' },
  merged: { label: 'Merged by you', cls: 'good' },
  kept: { label: 'Kept separate', cls: '' },
  stale: { label: 'Decision no longer applies', cls: 'warn' },
}

function gap(seconds: number): string {
  if (seconds < 60) return `${seconds} s apart`
  return `${Math.floor(seconds / 60)} min ${seconds % 60} s apart`
}

export function Review() {
  const qc = useQueryClient()
  const pairs = useQuery({ queryKey: ['near-pairs'], queryFn: () => api.get<NearPair[]>('/api/near-pairs') })
  const settings = useQuery({ queryKey: ['settings'], queryFn: () => api.get<Settings>('/api/settings') })
  const send = (p: NearPair, decision: 'merge' | 'keep' | null, was?: 'merge' | 'keep') => api.post<NearPair[]>('/api/near-pairs/decide', {
    account_id: p.account_id, kind: p.kind, item_key: p.item_key, time_a: p.time_a, time_b: p.time_b, decision, was,
  })
  const decide = useMutation({
    mutationFn: ({ p, decision }: { p: NearPair; decision: 'merge' | 'keep' | null }) => send(p, decision),
    onSuccess: (_, { p, decision }) => {
      void qc.invalidateQueries()
      if (decision) {
        toast(decision === 'merge' ? 'Merged into one' : 'Kept separate', 'success', {
          undo: async () => { await send(p, null, decision); void qc.invalidateQueries() },
        })
      }
    },
  })
  const auto = settings.data?.near_auto_seconds ?? 600
  const review = settings.data?.near_review_seconds ?? 7200
  const pending = (pairs.data ?? []).filter((p) => p.status === 'pending')
  const done = (pairs.data ?? []).filter((p) => p.status !== 'pending')

  return (
    <div className="page">
      <PageHead title="Duplicate review"
        sub={`When two exports of one account show the same video close together and neither export has the other's entry, it is probably one watch re-timed by Google. Up to ${fmtSpan(auto)} apart they are merged automatically; up to ${fmtSpan(review)} apart you decide.`} />
      {pairs.error && <ErrorBox error={pairs.error} />}
      {decide.error && <ErrorBox error={decide.error} />}
      <section className="card flush" aria-label="Pairs to review">
        <div className="card-head" style={{ padding: 'var(--ui-space-xl) var(--ui-space-xl) 0' }}><h2>Needs review</h2><span className="hint">{pending.length} pairs</span></div>
        {!pairs.data && !pairs.error && <LoadingRows rows={3} />}
        {pairs.data && !pending.length && <Empty title="Nothing to review" icon={<GitMerge />}>Possible duplicates appear here after importing overlapping exports of one account.</Empty>}
        {pending.length > 0 && <PairTable pairs={pending} onDecide={(p, d) => decide.mutate({ p, decision: d })} busy={decide.isPending} />}
      </section>
      <section className="card flush" aria-label="Decided pairs">
        <div className="card-head" style={{ padding: 'var(--ui-space-xl) var(--ui-space-xl) 0' }}><h2>Merged and decided</h2><span className="hint">Every decision can be undone</span></div>
        {pairs.data && !done.length && <p className="muted" style={{ padding: '0 var(--ui-space-xl) var(--ui-space-xl)' }}>None yet.</p>}
        {done.length > 0 && <PairTable pairs={done} onDecide={(p, d) => decide.mutate({ p, decision: d })} busy={decide.isPending} />}
      </section>
    </div>
  )
}

function PairTable({ pairs, onDecide, busy }: { pairs: NearPair[]; onDecide: (p: NearPair, d: 'merge' | 'keep' | null) => void; busy: boolean }) {
  return (
    <div className="table-wrap">
      <table className="data">
        <thead><tr><th>Item</th><th>Account</th><th>Times</th><th>Status</th><th className="r">Decision</th></tr></thead>
        <tbody>
          {pairs.map((p) => (
            <tr key={`${p.account_id}-${p.kind}-${p.item_key}-${p.time_a}-${p.time_b}`}>
              <td style={{ maxWidth: 360 }}>
                {p.kind === 'watch' ? <Link to={`/videos/${p.item_key}`}>{p.title ?? p.item_key}</Link> : p.item_key}
                <div className="hint">{p.kind === 'watch' ? 'Watch' : 'Search'}</div>
              </td>
              <td><span className="with-mark"><AccountDot id={p.account_id} />{p.account_label}</span></td>
              <td className="num" style={{ fontSize: 'var(--ui-text-sm)' }}>{fmtDateTime(p.time_a)}<br />{fmtDateTime(p.time_b)} <span className="muted">({gap(p.distance)})</span></td>
              <td><span className={`badge ${STATUS[p.status].cls}`}>{STATUS[p.status].label}</span></td>
              <td className="r">
                <span className="row" style={{ justifyContent: 'flex-end' }}>
                  {p.status === 'pending' && <>
                    <button className="btn small primary" disabled={busy} onClick={() => onDecide(p, 'merge')}>Same watch</button>
                    <button className="btn small" disabled={busy} onClick={() => onDecide(p, 'keep')}>Two watches</button>
                  </>}
                  {p.status === 'auto' && <button className="btn small" disabled={busy} onClick={() => onDecide(p, 'keep')}>Keep separate</button>}
                  {(p.status === 'merged' || p.status === 'kept' || p.status === 'stale') && <UndoButton disabled={busy} onClick={() => onDecide(p, null)} />}
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
