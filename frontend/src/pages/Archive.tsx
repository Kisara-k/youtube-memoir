import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Plus, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { api } from '../api/client'
import type { RuleNode, RulePreview, RulesState, Status } from '../api/types'
import { JobsPanel } from '../components/jobs'
import { PageHead } from '../components/layout'
import { ErrorBox, LoadingRows } from '../components/ui'
import { useAccounts, useDebounced } from '../state/queries'
import { fmtBytes, fmtNumber, plural } from '../lib/format'

type Target = 'videos' | 'channels'

const PREDICATES: Record<Target, { type: string; label: string }[]> = {
  videos: [
    { type: 'watch_count', label: 'Watched at least' },
    { type: 'watched_between', label: 'Watched between' },
    { type: 'first_watched_between', label: 'First watched between' },
    { type: 'account', label: 'Watched on accounts' },
    { type: 'channel', label: 'From channels (IDs)' },
    { type: 'platform', label: 'Platform' },
    { type: 'pinned', label: 'Pinned videos' },
    { type: 'pinned_channel', label: 'Videos of pinned channels' },
    { type: 'everything', label: 'Every video' },
  ],
  channels: [
    { type: 'watch_count', label: 'Watched at least' },
    { type: 'video_count', label: 'Distinct videos at least' },
    { type: 'watched_between', label: 'Watched between' },
    { type: 'account', label: 'Watched on accounts' },
    { type: 'has_archived_videos', label: 'Has archived videos' },
    { type: 'pinned', label: 'Pinned channels' },
    { type: 'channel', label: 'Channels (IDs)' },
    { type: 'everything', label: 'Every channel' },
  ],
}

function defaultFor(type: string): RuleNode {
  switch (type) {
    case 'watch_count': case 'video_count': return { type, min: 2 }
    case 'watched_between': case 'first_watched_between': return { type, from: '', to: '' }
    case 'account': return { type, ids: [] }
    case 'channel': return { type, ids: [] }
    case 'platform': return { type, value: 'music' }
    default: return { type }
  }
}

function Predicate({ node, target, onChange }: { node: Record<string, unknown> & { type: string }; target: Target; onChange: (n: RuleNode) => void }) {
  const { accounts } = useAccounts()
  const set = (patch: Record<string, unknown>) => onChange({ ...node, ...patch } as RuleNode)
  return (
    <>
      <select className="select" value={node.type} aria-label="Condition" onChange={(e) => onChange(defaultFor(e.target.value))}>
        {PREDICATES[target].map((p) => <option key={p.type} value={p.type}>{p.label}</option>)}
      </select>
      {(node.type === 'watch_count' || node.type === 'video_count') && (
        <>
          <input className="input num-5" type="number" min={1} value={Number(node.min ?? 1)} aria-label="Minimum" onChange={(e) => set({ min: Math.max(0, Number(e.target.value) || 0) })} />
          <span className="muted">{node.type === 'watch_count' ? 'watches' : 'videos'}</span>
        </>
      )}
      {(node.type === 'watched_between' || node.type === 'first_watched_between') && (
        <>
          <input className="input date" type="date" aria-label="From" value={String(node.from ?? '')} onChange={(e) => set({ from: e.target.value })} />
          <span className="muted">to</span>
          <input className="input date" type="date" aria-label="To" value={String(node.to ?? '')} onChange={(e) => set({ to: e.target.value })} />
        </>
      )}
      {node.type === 'account' && accounts.map((a) => {
        const ids = (node.ids as number[]) ?? []
        return (
          <label key={a.id} className="check"><input type="checkbox" checked={ids.includes(a.id)}
            onChange={(e) => set({ ids: e.target.checked ? [...ids, a.id] : ids.filter((x) => x !== a.id) })} />{a.label}</label>
        )
      })}
      {node.type === 'channel' && (
        <input className="input grow" placeholder="UC... channel IDs, comma separated" aria-label="Channel IDs" value={((node.ids as string[]) ?? []).join(', ')}
          onChange={(e) => set({ ids: e.target.value.split(',').map((s) => s.trim()).filter(Boolean) })} />
      )}
      {node.type === 'platform' && (
        <select className="select" value={String(node.value)} aria-label="Platform" onChange={(e) => set({ value: e.target.value })}>
          <option value="music">YouTube Music</option><option value="youtube">YouTube</option>
        </select>
      )}
    </>
  )
}

function RuleEditor({ node, target, onChange, onRemove, depth = 0 }: { node: RuleNode; target: Target; onChange: (n: RuleNode) => void; onRemove?: () => void; depth?: number }) {
  if ('op' in node && node.op === 'not') {
    return (
      <div className="rule-line">
        <span className="pill-not">Not</span>
        <div className="grow"><RuleEditor node={(node as { op: 'not'; item: RuleNode }).item} target={target} depth={depth + 1} onChange={(item) => onChange({ op: 'not', item })} /></div>
        {onRemove && <button className="btn ghost icon small" onClick={onRemove} aria-label="Remove condition"><Trash2 /></button>}
      </div>
    )
  }
  if ('op' in node) {
    const group = node as { op: 'any' | 'all'; items: RuleNode[] }
    const setItem = (i: number, n: RuleNode) => onChange({ ...group, items: group.items.map((x, j) => (j === i ? n : x)) })
    return (
      <div className="rule-group">
        <div className="rule-line">
          <span className="secondary">Match</span>
          <div className="seg">
            <button aria-pressed={group.op === 'any'} onClick={() => onChange({ ...group, op: 'any' })}>Any</button>
            <button aria-pressed={group.op === 'all'} onClick={() => onChange({ ...group, op: 'all' })}>All</button>
          </div>
          <span className="secondary">of these</span>
          <span className="spacer" />
          {onRemove && <button className="btn ghost icon small" onClick={onRemove} aria-label="Remove group"><Trash2 /></button>}
        </div>
        {group.items.map((item, i) => (
          <RuleEditor key={i} node={item} target={target} depth={depth + 1} onChange={(n) => setItem(i, n)}
            onRemove={group.items.length > 1 ? () => onChange({ ...group, items: group.items.filter((_, j) => j !== i) }) : undefined} />
        ))}
        <div className="rule-line">
          <button className="btn small ghost" onClick={() => onChange({ ...group, items: [...group.items, defaultFor('watch_count')] })}><Plus />Condition</button>
          <button className="btn small ghost" onClick={() => onChange({ ...group, items: [...group.items, { op: 'not', item: defaultFor('account') }] })}><Plus />Exclusion</button>
          {depth < 3 && <button className="btn small ghost" onClick={() => onChange({ ...group, items: [...group.items, { op: 'all', items: [defaultFor('watch_count')] }] })}><Plus />Group</button>}
        </div>
      </div>
    )
  }
  return (
    <div className="rule-line">
      <Predicate node={node as Record<string, unknown> & { type: string }} target={target} onChange={onChange} />
      <span className="spacer" />
      {onRemove && <button className="btn ghost icon small" onClick={onRemove} aria-label="Remove condition"><Trash2 /></button>}
    </div>
  )
}

const wrap = (n: RuleNode): RuleNode => ('op' in n && n.op !== 'not' ? n : { op: 'any', items: [n] })

export function ArchivePage() {
  const qc = useQueryClient()
  const state = useQuery({ queryKey: ['rules'], queryFn: () => api.get<RulesState>('/api/rules') })
  const status = useQuery({ queryKey: ['status'], queryFn: () => api.get<Status>('/api/status') })
  const [edited, setDraft] = useState<{ videos: RuleNode; channels: RuleNode } | null>(null)
  const saved = state.data ? { videos: wrap(state.data.rules.videos), channels: wrap(state.data.rules.channels) } : null
  const draft = edited ?? saved
  const draftKey = useDebounced(draft ? JSON.stringify(draft) : '', 300)
  const previewQ = useQuery({
    queryKey: ['rules-preview', draftKey],
    queryFn: () => api.post<RulePreview>('/api/rules/preview', JSON.parse(draftKey)),
    enabled: !!draftKey, placeholderData: keepPreviousData, retry: false,
  })
  const preview = previewQ.data ?? null
  const previewError = previewQ.error ? (previewQ.error as Error).message : null
  const save = useMutation({
    mutationFn: async () => {
      await api.put('/api/rules/videos', draft!.videos)
      await api.put('/api/rules/channels', draft!.channels)
    },
    onSuccess: async () => { await qc.invalidateQueries({ queryKey: ['rules'] }); setDraft(null) },
  })
  const run = useMutation({ mutationFn: () => api.post('/api/jobs', { kind: 'archive_images', params: {} }), onSuccess: () => qc.invalidateQueries({ queryKey: ['jobs'] }) })
  const dirty = !!edited && JSON.stringify(edited) !== JSON.stringify(saved)
  const media = status.data?.media

  return (
    <div className="page">
      <PageHead title="Archive" sub="Choose which videos and channels have their images kept locally, with every version. Everything else is shown straight from YouTube." />
      {state.error && <ErrorBox error={state.error} />}
      <div className="grid-3">
        <div className="card"><div className="kpi"><div className="label">Selected videos</div><div className="value num">{preview ? fmtNumber(preview.videos) : ''}</div></div></div>
        <div className="card"><div className="kpi"><div className="label">Selected channels</div><div className="value num">{preview ? fmtNumber(preview.channels) : ''}</div></div></div>
        <div className="card"><div className="kpi"><div className="label">Estimated size</div><div className="value">{preview ? fmtBytes(preview.estimated_bytes) : ''}</div>
          <div className="note">Archived now: {media ? `${plural(media.videos ?? 0, 'video')}, ${fmtBytes(media.bytes)}` : ''}</div></div></div>
      </div>
      {previewError && <ErrorBox error={previewError} />}
      {!draft ? <div className="card"><LoadingRows rows={4} /></div> : (
        <div className="grid-2" style={{ alignItems: 'start' }}>
          {(['videos', 'channels'] as Target[]).map((t) => (
            <section className="card" key={t} aria-label={`${t} rules`}>
              <div className="card-head">
                <h2>{t === 'videos' ? 'Video thumbnails' : 'Channel pictures and banners'}</h2>
                <span className="row" style={{ gap: 4 }}>
                  <button className="btn small ghost" onClick={() => setDraft({ ...draft, [t]: { op: 'any', items: [{ type: 'everything' }] } })}>Everything</button>
                  <button className="btn small ghost" onClick={() => state.data && setDraft({ ...draft, [t]: wrap(state.data.defaults[t]) })}>Defaults</button>
                </span>
              </div>
              <RuleEditor node={draft[t]} target={t} onChange={(n) => setDraft({ ...draft, [t]: wrap(n) })} />
            </section>
          ))}
        </div>
      )}
      <div className="row">
        {save.error && <ErrorBox error={save.error} />}
        <span className="spacer" />
        {dirty && <span className="muted">Unsaved changes</span>}
        <button className="btn" disabled={!dirty} onClick={() => setDraft(null)}>Discard</button>
        <button className="btn primary" disabled={!dirty || save.isPending} onClick={() => save.mutate()}>Save rules</button>
      </div>
      <section className="card" aria-label="Archive jobs">
        <div className="card-head">
          <h2>Archive jobs</h2>
          <button className="btn" onClick={() => run.mutate()} disabled={run.isPending || !!dirty} title={dirty ? 'Save the rules first' : undefined}>Archive selected now</button>
        </div>
        <p className="muted" style={{ marginTop: 0 }}>Images are checked again every refresh period; unchanged images cost one small request each, and changed or removed ones keep their earlier versions.</p>
        <JobsPanel kinds={['archive_images']} limit={5} />
      </section>
    </div>
  )
}
