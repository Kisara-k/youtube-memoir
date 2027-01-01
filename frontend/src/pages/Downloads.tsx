import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Download } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { api } from '../api/client'
import type { DownloadKind, DownloadPlan, DownloadState, RuleNode, Scope, Selection } from '../api/types'
import { DownloadProgress, JobsPanel } from '../components/jobs'
import { PageHead } from '../components/layout'
import { RuleEditor, type Target } from '../components/rules'
import { conditions, isActive, wrapRule } from '../lib/jobs'
import { usePageUndo } from '../lib/undo'
import { ErrorBox, LoadingRows } from '../components/ui'
import { Notice } from '../theme-kit/ui/Notice'
import { fmtBytes, fmtNumber, fmtSpan, plural } from '../lib/format'
import { useDebounced, useJobs } from '../state/queries'
import { NumberField } from '../theme-kit/ui/NumberField'
import { ToggleBar } from '../theme-kit/ui/ToggleBar'

const KINDS: { kind: DownloadKind; label: string }[] = [
  { kind: 'details', label: 'Video and channel details' },
  { kind: 'images', label: 'Images' },
]

const INTRO: Record<DownloadKind, string> = {
  details: 'Titles, descriptions, channels, lengths, statistics and availability from the YouTube Data API. Each 50 items cost 1 quota unit. Changes are kept as new versions.',
  images: 'Thumbnails and channel pictures stored in the library, with every changed version kept. Anything not downloaded is shown straight from YouTube.',
}

function scopes(kind: DownloadKind): { value: Scope; label: string; note: string }[] {
  const verb = kind === 'details' ? 'downloaded' : 'archived'
  const list: { value: Scope; label: string; note: string }[] = [
    { value: 'new', label: `Not ${verb} yet`, note: 'Only items that have never been downloaded.' },
    { value: 'stale', label: `Not ${verb}, or last checked more than`, note: 'Also rechecks older downloads, oldest first.' },
    { value: 'all', label: 'Everything selected', note: 'Rechecks every selected item.' },
  ]
  if (kind === 'details') list.push({ value: 'unavailable', label: 'Only items YouTube no longer shows', note: 'Rechecks private, deleted and restricted videos and channels.' })
  return list
}

function Kpi({ label, value, note }: { label: string; value: string; note?: string }) {
  return <div className="kpi"><div className="label">{label}</div><div className="value num">{value}</div>{note && <div className="note">{note}</div>}</div>
}

function Summary({ kind, plan, error, running, onStart, starting, startError }: {
  kind: DownloadKind; plan: DownloadPlan | null; error: string | null; running: boolean
  onStart: () => void; starting: boolean; startError: unknown
}) {
  const due = plan ? plan.due.videos + plan.due.channels : 0
  const noKey = kind === 'details' && plan && !plan.api_key
  const overQuota = kind === 'details' && plan?.quota && (plan.units ?? 0) > plan.quota.left
  return (
    <section className="card dl-summary" aria-label="Estimate">
      <div className="card-head"><h2>Estimate</h2></div>
      {!plan && !error ? <LoadingRows rows={3} /> : plan && (
        <div className="dl-kpis">
          <Kpi label="Selected" value={`${fmtNumber(plan.selected.videos)} / ${fmtNumber(plan.selected.channels)}`} note="videos / channels" />
          <Kpi label="To download" value={`${fmtNumber(plan.due.videos)} / ${fmtNumber(plan.due.channels)}`} note="videos / channels" />
          {kind === 'details'
            ? <Kpi label="Quota" value={plural(plan.units ?? 0, 'unit')} note={plan.quota ? `${fmtNumber(plan.quota.left)} of ${fmtNumber(plan.quota.limit)} left today` : undefined} />
            : <Kpi label="New storage" value={`about ${fmtBytes(plan.estimated_bytes ?? 0)}`} note={plan.new ? `${fmtNumber(plan.new.videos + plan.new.channels)} never archived` : undefined} />}
          <Kpi label="Time" value={due ? `about ${fmtSpan(plan.estimated_seconds)}` : 'None'} />
        </div>
      )}
      {error && <ErrorBox error={error} />}
      {kind === 'details' && plan && plan.due.channels > 0 && <p className="hint dl-hint">Channels of newly downloaded videos are added when the video step finishes.</p>}
      {kind === 'images' && !!plan?.channels_without_details && <p className="hint dl-hint">{plural(plan.channels_without_details, 'channel')} without downloaded details will be skipped: their picture addresses come from the details.</p>}
      {overQuota && <Notice kind="warn">This needs more quota than is left today. It stops at the limit; start it again after midnight Pacific Time to continue.</Notice>}
      {noKey && <Notice kind="warn">Add a YouTube Data API key in <Link to="/settings">Settings</Link> first.</Notice>}
      <button className="btn primary dl-start" onClick={onStart} disabled={!plan || !due || running || starting || !!noKey || !!error}>
        <Download />{running ? 'Download running' : starting ? 'Starting' : due ? `Start download (${fmtNumber(due)})` : 'Nothing to download'}
      </button>
      <p className="hint dl-hint">Starting saves these filters. Stopping keeps everything downloaded so far; starting again continues with what is left.</p>
      {!!startError && <ErrorBox error={startError} />}
    </section>
  )
}

function Configure({ kind, state }: { kind: DownloadKind; state: DownloadState }) {
  const qc = useQueryClient()
  const jobs = useJobs()
  const [draft, setDraft] = useState<Selection>(() => ({ ...state.selection, videos: wrapRule(state.selection.videos), channels: wrapRule(state.selection.channels) }))
  const key = useDebounced(JSON.stringify(draft), 300)
  const planQ = useQuery({
    queryKey: ['download-plan', kind, key],
    queryFn: () => api.post<DownloadPlan>(`/api/downloads/${kind}/plan`, JSON.parse(key)),
    placeholderData: keepPreviousData, retry: false,
  })
  const start = useMutation({
    mutationFn: () => api.post<{ job_id: number }>(`/api/downloads/${kind}/start`, { selection: draft }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['jobs'] }); qc.invalidateQueries({ queryKey: ['download', kind] }) },
  })
  const kindJobs = (jobs.data ?? []).filter((j) => j.kind === kind || (kind === 'details' ? j.kind === 'refresh' : j.kind === 'archive_images'))
  const running = kindJobs.find(isActive)
  const shown = running ?? (start.data ? kindJobs.find((j) => j.id === start.data!.job_id) : undefined)
  const latest = useRef(draft)
  useEffect(() => { latest.current = draft }, [draft])
  const offerUndo = usePageUndo()
  const setRule = (t: Target, n: RuleNode, reset = false) => {
    const before = draft[t]
    const after = wrapRule(n)
    setDraft({ ...draft, [t]: after })
    const removed = conditions(before) - conditions(after)
    const text = reset ? (JSON.stringify(before) !== JSON.stringify(after) && `${t === 'videos' ? 'Video' : 'Channel'} filter replaced`)
      : removed > 0 && (removed === 1 ? 'Condition removed' : `${removed} conditions removed`)
    if (text) {
      offerUndo(text, () => {
        if (latest.current[t] !== after) throw new Error('The filter has changed since, so this was not undone.')
        setDraft((now) => ({ ...now, [t]: before }))
      })
    }
  }
  const dirty = JSON.stringify(draft) !== JSON.stringify({ ...state.selection, videos: wrapRule(state.selection.videos), channels: wrapRule(state.selection.channels) })

  return (
    <>
      {shown && <DownloadProgress job={shown} />}
      <div className="dl-layout">
        <div className="stack">
          <section className="card" aria-label="Which items">
            <div className="card-head"><h2>Which items</h2>{dirty && <span className="hint">Changed, saved when you start</span>}</div>
            <div className="dl-scopes" role="radiogroup" aria-label="Which of the selected items to download">
              {scopes(kind).map((s) => (
                <label key={s.value} className={`pressable dl-scope${draft.scope === s.value ? ' on' : ''}`}>
                  <input type="radio" name={`scope-${kind}`} checked={draft.scope === s.value} onChange={() => setDraft({ ...draft, scope: s.value })} />
                  <span>
                    <span className="dl-scope-label">{s.label}
                      {s.value === 'stale' && <>
                        {' '}<NumberField className="num-5" min={0} aria-label="Days" value={draft.days}
                          onChange={(days) => setDraft({ ...draft, scope: 'stale', days })} /> days ago</>}
                    </span>
                    <span className="hint">{s.note}</span>
                  </span>
                </label>
              ))}
            </div>
            <div className="dl-workers">
              <label className="row" style={{ gap: 'var(--ui-space-sm)' }}>
                <span>Parallel requests</span>
                <NumberField className="num-5" min={1} max={32} aria-label="Parallel requests" value={draft.workers}
                  onChange={(workers) => setDraft({ ...draft, workers })} />
                {draft.workers !== state.defaults.workers && (
                  <button className="btn small ghost" type="button" onClick={() => setDraft({ ...draft, workers: state.defaults.workers })}>Default ({state.defaults.workers})</button>
                )}
              </label>
              <span className="hint">{kind === 'details'
                ? 'API calls in flight at once. Quota use is the same at any setting; lower it if YouTube starts limiting requests.'
                : 'Images downloaded at once. Gains usually stop once your connection is busy; lower it if downloads stall or fail.'}</span>
            </div>
          </section>
          {(['videos', 'channels'] as Target[]).map((t) => (
            <section className="card" key={t} aria-label={`${t} filter`}>
              <div className="card-head">
                <h2>{t === 'videos' ? (kind === 'details' ? 'Videos' : 'Video thumbnails') : (kind === 'details' ? 'Channels' : 'Channel pictures and banners')}</h2>
                <span className="row" style={{ gap: 'var(--ui-space-2xs)' }}>
                  <button className="btn small ghost" onClick={() => setRule(t, { type: 'everything' }, true)}>All</button>
                  <button className="btn small ghost" onClick={() => setRule(t, { type: 'nothing' }, true)}>None</button>
                  <button className="btn small ghost" onClick={() => setRule(t, state.defaults[t], true)}>Defaults</button>
                </span>
              </div>
              <RuleEditor node={draft[t]} target={t} onChange={(n) => setRule(t, n)} />
            </section>
          ))}
        </div>
        <Summary kind={kind} plan={planQ.data ?? null} error={planQ.error ? (planQ.error as Error).message : null}
          running={!!running} onStart={() => start.mutate()} starting={start.isPending} startError={start.error} />
      </div>
      <section className="card" aria-label="Earlier downloads">
        <div className="card-head"><h2>Earlier downloads</h2></div>
        <JobsPanel kinds={kind === 'details' ? ['details', 'refresh'] : ['images', 'archive_images']} limit={6} skip={shown?.id} />
      </section>
    </>
  )
}

export function DownloadsPage() {
  const [params, setParams] = useSearchParams()
  const kind: DownloadKind = params.get('kind') === 'images' ? 'images' : 'details'
  const state = useQuery({ queryKey: ['download', kind], queryFn: () => api.get<DownloadState>(`/api/downloads/${kind}`) })
  return (
    <div className="page">
      <PageHead title="Downloads" sub="Nothing is downloaded automatically. Choose what to download, check the estimate, then start." />
      <div className="row">
        <ToggleBar aria-label="Download type" value={kind} options={KINDS.map((k) => ({ value: k.kind, label: k.label }))}
          onChange={(next) => setParams(next === 'details' ? {} : { kind: next }, { replace: true })} />
        <span className="secondary dl-intro">{INTRO[kind]}</span>
      </div>
      {state.error && <ErrorBox error={state.error} />}
      {!state.data ? <div className="card"><LoadingRows rows={5} /></div> : <Configure key={kind} kind={kind} state={state.data} />}
    </div>
  )
}
