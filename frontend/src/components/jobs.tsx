import { useMutation } from '@tanstack/react-query'
import { api } from '../api/client'
import { fmtAgo, fmtNumber } from '../lib/format'
import { useJobs } from '../state/queries'

const KIND_LABEL: Record<string, string> = {
  import: 'Import', refresh: 'Fetch details', archive_images: 'Archive images', rebuild: 'Rebuild history', reparse: 'Re-read import',
}
const STATE_BADGE: Record<string, string> = { done: 'good', failed: 'danger', stopped: 'warn', cancelled: '', running: 'accent', queued: '' }

export function JobsPanel({ kinds, limit = 8 }: { kinds?: string[]; limit?: number }) {
  const jobs = useJobs()
  const cancel = useMutation({ mutationFn: (id: number) => api.post(`/api/jobs/${id}/cancel`) })
  const list = (jobs.data ?? []).filter((j) => !kinds || kinds.includes(j.kind)).slice(0, limit)
  if (!list.length) return <p className="muted">No jobs yet.</p>
  return (
    <div>
      {list.map((j) => {
        const active = j.state === 'running' || j.state === 'queued'
        return (
          <div className="job" key={j.id}>
            <div>
              <div className="row" style={{ gap: 8 }}>
                <b style={{ fontSize: 13 }}>{KIND_LABEL[j.kind] ?? j.kind}</b>
                <span className={`badge ${STATE_BADGE[j.state] ?? ''}`}>{j.state}</span>
                <span className="muted" style={{ fontSize: 12 }}>{fmtAgo(j.finished_at ?? j.started_at ?? j.created_at)}</span>
              </div>
              {j.message && <div className="secondary" style={{ fontSize: 13, marginTop: 2, overflowWrap: 'anywhere' }}>{j.message}</div>}
              {active && j.total > 0 && (
                <div className="row" style={{ marginTop: 6 }}>
                  <div className="progress" style={{ flex: 1 }}><span style={{ width: `${(j.done / j.total) * 100}%` }} /></div>
                  <span className="muted num" style={{ fontSize: 12 }}>{fmtNumber(j.done)} / {fmtNumber(j.total)}</span>
                </div>
              )}
            </div>
            {active && <button className="btn small ghost" onClick={() => cancel.mutate(j.id)}>Cancel</button>}
          </div>
        )
      })}
    </div>
  )
}
