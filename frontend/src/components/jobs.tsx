import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Check, Square } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api } from '../api/client'
import type { Job, JobPhase } from '../api/types'
import { fmtAgo, fmtNumber, fmtSpan } from '../lib/format'
import { isActive, KIND_LABEL } from '../lib/jobs'
import { useJobs } from '../state/queries'

const STATE_BADGE: Record<string, string> = { done: 'good', failed: 'danger', stopped: 'warn', cancelled: '', running: 'accent', queued: '' }
// "cancelled" is a Stop pressed by the user; "stopped" is the app stopping early (quota, image server).
const STATE_LABEL: Record<string, string> = { done: 'Done', failed: 'Failed', stopped: 'Stopped early', cancelled: 'Stopped', running: 'Running', queued: 'Waiting' }

function useCancel() {
  const qc = useQueryClient()
  return useMutation({ mutationFn: (id: number) => api.post(`/api/jobs/${id}/cancel`), onSuccess: () => qc.invalidateQueries({ queryKey: ['jobs'] }) })
}

/** Seconds since the epoch, ticking once a second while ``on``. */
function useNow(on: boolean): number {
  const [now, setNow] = useState(() => Date.now() / 1000)
  useEffect(() => {
    if (!on) return
    const t = setInterval(() => setNow(Date.now() / 1000), 1000)
    return () => clearInterval(t)
  }, [on])
  return now
}

const pct = (done: number, total: number) => (total ? Math.min(100, (done / total) * 100) : 0)

function Bar({ done, total, label }: { done: number; total: number; label: string }) {
  const value = Math.round(pct(done, total))
  return (
    <div className="progress" role="progressbar" aria-label={label} aria-valuemin={0} aria-valuemax={100} aria-valuenow={value}>
      <span style={{ width: `${pct(done, total)}%` }} />
    </div>
  )
}

const COUNTS: Record<string, { key: string; label: string }[]> = {
  details: [
    { key: 'fetched', label: 'downloaded' }, { key: 'changed', label: 'changed' },
    { key: 'unavailable', label: 'no longer on YouTube' }, { key: 'units', label: 'quota units' },
  ],
  images: [
    { key: 'new', label: 'new images' }, { key: 'same', label: 'unchanged' },
    { key: 'gone', label: 'removed from YouTube' }, { key: 'missing', label: 'not offered' },
  ],
}
const PLANNED: Record<string, string[]> = {
  details: ['Video details', 'Channel details'],
  images: ['Video thumbnails', 'Channel pictures and banners'],
}

/** Live progress of one download: overall bar, phases, rate and time left, current item, counters. */
export function DownloadProgress({ job }: { job: Job }) {
  const active = isActive(job)
  const now = useNow(active)
  const cancel = useCancel()
  const p = job.progress
  const phases: (JobPhase | { label: string; done: 0; total: 0; started_at: 0; key: string })[] = [...(p?.phases ?? [])]
  for (const label of (PLANNED[job.kind] ?? []).slice(phases.length)) phases.push({ key: label, label, done: 0, total: 0, started_at: 0 })
  const cur = p?.phases.at(-1)
  const curElapsed = cur ? now - cur.started_at : 0
  const rate = cur && cur.done > 0 && curElapsed > 2 ? cur.done / curElapsed : 0
  const left = rate && cur ? (cur.total - cur.done) / rate : null
  const elapsed = (job.finished_at ?? now) - (job.started_at ?? job.created_at)
  const counts = p?.counts ?? {}
  const unit = cur?.key.startsWith('channel') ? 'channels' : 'videos'

  return (
    <section className="card download-progress" aria-label="Download progress">
      <div className="card-head">
        <div className="row" style={{ gap: 'var(--ui-space-sm)' }}>
          <h2>{KIND_LABEL[job.kind] ?? job.kind}</h2>
          <span className={`badge ${STATE_BADGE[job.state] ?? ''}`}>{STATE_LABEL[job.state] ?? job.state}</span>
          <span className="muted num" style={{ fontSize: 'var(--ui-text-sm)' }}>{job.started_at ? `${fmtSpan(elapsed)} ${active ? 'elapsed' : 'in total'}` : 'Waiting for the current job'}</span>
        </div>
        {active && (
          <button className="btn" onClick={() => cancel.mutate(job.id)} disabled={cancel.isPending} title="Stops after the current item; everything downloaded so far is kept">
            <Square />{cancel.isPending ? 'Stopping' : 'Stop'}
          </button>
        )}
      </div>
      <div className="dl-overall">
        <Bar done={job.done} total={job.total} label="Overall progress" />
        <div className="row dl-overall-text" role="status" aria-live="polite">
          <b className="num">{job.total ? `${Math.floor(pct(job.done, job.total))}%` : ''}</b>
          <span className="secondary">{active ? (p?.note ?? (cur ? `${cur.label}: ${fmtNumber(cur.done)} of ${fmtNumber(cur.total)}` : 'Starting')) : job.message}</span>
          <span className="spacer" />
          {active && left !== null && <span className="secondary num">about {fmtSpan(left)} left in this step</span>}
          {active && rate > 0 && <span className="muted num">{rate >= 1 ? `${rate.toFixed(1)} ${unit}/s` : `${(rate * 60).toFixed(0)} ${unit}/min`}</span>}
        </div>
      </div>
      <ol className="dl-phases">
        {phases.map((ph, i) => {
          const started = p?.phases.length ?? 0
          const waiting = i >= started
          const finished = !waiting && (i < started - 1 || (ph.done >= ph.total && (ph.total > 0 || !active)))
          return (
            <li key={ph.key} className={waiting ? 'waiting' : ''}>
              <span className="dl-phase-icon" aria-hidden="true">{finished ? <Check /> : <span className="dl-dot" />}</span>
              <span className="dl-phase-label">{ph.label}</span>
              {waiting ? <span className="muted">{active ? 'Next' : 'Not reached'}</span> : <Bar done={ph.done} total={ph.total} label={ph.label} />}
              <span className="muted num dl-phase-count">{waiting ? '' : `${fmtNumber(ph.done)} / ${fmtNumber(ph.total)}`}</span>
            </li>
          )
        })}
      </ol>
      {active && p?.current && <div className="dl-current"><span className="muted">Now</span><span className="dl-current-text">{p.current}</span></div>}
      {Object.keys(counts).length > 0 && (
        <div className="dl-counts">
          {(COUNTS[job.kind] ?? []).filter((c) => counts[c.key] !== undefined).map((c) => (
            <span key={c.key} className="dl-count"><b className="num">{fmtNumber(counts[c.key])}</b> {c.label}</span>
          ))}
        </div>
      )}
      {cancel.error && <div className="field-problem" style={{ marginTop: 'var(--ui-space-sm)' }}>{(cancel.error as Error).message}</div>}
    </section>
  )
}

export function JobsPanel({ kinds, limit = 8, skip }: { kinds?: string[]; limit?: number; skip?: number }) {
  const jobs = useJobs()
  const cancel = useCancel()
  const list = (jobs.data ?? []).filter((j) => (!kinds || kinds.includes(j.kind)) && j.id !== skip).slice(0, limit)
  if (!list.length) return <p className="muted" style={{ margin: 0 }}>Nothing yet.</p>
  return (
    <div>
      {list.map((j) => {
        const active = isActive(j)
        const span = j.started_at && j.finished_at ? fmtSpan(j.finished_at - j.started_at) : null
        return (
          <div className="job" key={j.id}>
            <div>
              <div className="row" style={{ gap: 'var(--ui-space-sm)' }}>
                <b style={{ fontSize: 'var(--ui-text-md)' }}>{KIND_LABEL[j.kind] ?? j.kind}</b>
                <span className={`badge ${STATE_BADGE[j.state] ?? ''}`}>{STATE_LABEL[j.state] ?? j.state}</span>
                <span className="muted" style={{ fontSize: 'var(--ui-text-sm)' }}>{fmtAgo(j.finished_at ?? j.started_at ?? j.created_at)}{span ? `, took ${span}` : ''}</span>
              </div>
              {j.message && <div className="secondary" style={{ fontSize: 'var(--ui-text-md)', marginTop: 'var(--ui-space-3xs)', overflowWrap: 'anywhere' }}>{j.message}</div>}
              {active && j.total > 0 && (
                <div className="row" style={{ marginTop: 'var(--ui-space-xs)' }}>
                  <div style={{ flex: 1 }}><Bar done={j.done} total={j.total} label={`${KIND_LABEL[j.kind] ?? j.kind} progress`} /></div>
                  <span className="muted num" style={{ fontSize: 'var(--ui-text-sm)' }}>{fmtNumber(j.done)} / {fmtNumber(j.total)}</span>
                </div>
              )}
            </div>
            {active && <button className="btn small ghost" onClick={() => cancel.mutate(j.id)}>Stop</button>}
          </div>
        )
      })}
    </div>
  )
}
