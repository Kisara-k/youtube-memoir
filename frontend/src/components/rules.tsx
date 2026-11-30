import { useQuery } from '@tanstack/react-query'
import { Plus, Trash2 } from 'lucide-react'
import { api } from '../api/client'
import type { Page, PlaylistRow, RuleNode } from '../api/types'
import { useAccounts } from '../state/queries'
import { DateField } from './DateField'

export type Target = 'videos' | 'channels'

const PREDICATES: Record<Target, { type: string; label: string }[]> = {
  videos: [
    { type: 'watch_count', label: 'Watched at least' },
    { type: 'watched_between', label: 'Watched between' },
    { type: 'first_watched_between', label: 'First watched between' },
    { type: 'account', label: 'Watched or listed on accounts' },
    { type: 'playlist', label: 'In a playlist' },
    { type: 'list', label: 'On your other lists' },
    { type: 'channel', label: 'From channels (IDs)' },
    { type: 'platform', label: 'Platform' },
    { type: 'pinned', label: 'Pinned videos' },
    { type: 'pinned_channel', label: 'Videos of pinned channels' },
    { type: 'everything', label: 'Every known video' },
    { type: 'nothing', label: 'No videos' },
  ],
  channels: [
    { type: 'has_archived_videos', label: 'Channels of the selected videos' },
    { type: 'subscribed', label: 'Subscribed channels' },
    { type: 'watch_count', label: 'Watched at least' },
    { type: 'video_count', label: 'Distinct videos at least' },
    { type: 'watched_between', label: 'Watched between' },
    { type: 'account', label: 'Watched on accounts' },
    { type: 'pinned', label: 'Pinned channels' },
    { type: 'channel', label: 'Channels (IDs)' },
    { type: 'everything', label: 'Every channel' },
    { type: 'nothing', label: 'No channels' },
  ],
}

function defaultFor(type: string): RuleNode {
  switch (type) {
    case 'watch_count': case 'video_count': return { type, min: 2 }
    case 'watched_between': case 'first_watched_between': return { type, from: '', to: '' }
    case 'account': return { type, ids: [] }
    case 'channel': return { type, ids: [] }
    case 'platform': return { type, value: 'music' }
    case 'list': return { type, kinds: ['comment', 'live_chat', 'clip', 'music', 'upload'] }
    default: return { type }
  }
}

const LIST_KINDS = [['comment', 'Comments'], ['live_chat', 'Live chat'], ['clip', 'Clips'], ['music', 'Music library'], ['upload', 'Uploads']] as const

/** Which playlist a "playlist" condition names; no ids means any playlist. */
function PlaylistChoice({ node, set }: { node: Record<string, unknown>; set: (patch: Record<string, unknown>) => void }) {
  const { labelFor } = useAccounts()
  const playlists = useQuery({ queryKey: ['playlists-all'], queryFn: () => api.get<Page<PlaylistRow>>('/api/playlists?sort=title&desc=false&page_size=500') })
  const ids = (node.ids as string[] | undefined) ?? []
  return (
    <select className="select" value={ids[0] ?? ''} aria-label="Playlist" onChange={(e) => set({ ids: e.target.value ? [e.target.value] : undefined })}>
      <option value="">Any playlist</option>
      {playlists.data?.rows.map((p) => <option key={p.playlist_id} value={p.playlist_id}>{p.title ?? 'Untitled'} ({labelFor(p.account_id)}, {p.videos})</option>)}
    </select>
  )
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
          <DateField label="From" value={String(node.from ?? '')} onChange={(day) => set({ from: day })} />
          <span className="muted">to</span>
          <DateField label="To" value={String(node.to ?? '')} onChange={(day) => set({ to: day })} />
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
      {node.type === 'playlist' && <PlaylistChoice node={node} set={set} />}
      {node.type === 'list' && LIST_KINDS.map(([kind, label]) => {
        const kinds = (node.kinds as string[]) ?? []
        return (
          <label key={kind} className="check"><input type="checkbox" checked={kinds.includes(kind)}
            onChange={(e) => set({ kinds: e.target.checked ? [...kinds, kind] : kinds.filter((x) => x !== kind) })} />{label}</label>
        )
      })}
      {node.type === 'platform' && (
        <select className="select" value={String(node.value)} aria-label="Platform" onChange={(e) => set({ value: e.target.value })}>
          <option value="music">YouTube Music</option><option value="youtube">YouTube</option>
        </select>
      )}
    </>
  )
}

export function RuleEditor({ node, target, onChange, onRemove, depth = 0 }: { node: RuleNode; target: Target; onChange: (n: RuleNode) => void; onRemove?: () => void; depth?: number }) {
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
