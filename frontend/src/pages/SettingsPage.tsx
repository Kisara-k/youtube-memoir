import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { KeyRound } from 'lucide-react'
import { useState } from 'react'
import { api } from '../api/client'
import type { Estimate, Settings, Status } from '../api/types'
import { JobsPanel } from '../components/jobs'
import { PageHead } from '../components/layout'
import { ErrorBox, LoadingRows } from '../components/ui'
import { fmtBytes, fmtNumber } from '../lib/format'

function ApiKeyCard({ settings }: { settings: Settings }) {
  const qc = useQueryClient()
  const [key, setKey] = useState('')
  const save = useMutation({ mutationFn: () => api.put('/api/settings/api-key', { key }), onSuccess: () => { setKey(''); qc.invalidateQueries() } })
  const clear = useMutation({ mutationFn: () => api.del('/api/settings/api-key'), onSuccess: () => qc.invalidateQueries() })
  return (
    <section className="card" aria-label="YouTube Data API key">
      <div className="card-head"><h2>YouTube Data API key</h2>{settings.api_key ? <span className="badge good">Set ({settings.api_key})</span> : <span className="badge">Not set</span>}</div>
      <p className="secondary" style={{ marginTop: 0 }}>
        Needed only for video and channel details (titles, channels, lengths, availability) and channel pictures. The key is stored in the
        Windows Credential Manager and is never shown again or sent anywhere except YouTube.
      </p>
      <form className="row" onSubmit={(e) => { e.preventDefault(); if (key.trim()) save.mutate() }}>
        <KeyRound size={16} className="muted" aria-hidden="true" />
        <input className="input" style={{ width: 340 }} type="password" autoComplete="off" placeholder={settings.api_key ? 'Replace the key' : 'Paste your API key'} value={key} onChange={(e) => setKey(e.target.value)} aria-label="API key" />
        <button className="btn primary" type="submit" disabled={key.trim().length < 10 || save.isPending}>Save key</button>
        {settings.api_key === 'credential store' && <button className="btn ghost danger" type="button" onClick={() => clear.mutate()}>Remove key</button>}
      </form>
      {(save.error || clear.error) && <div style={{ marginTop: 8 }}><ErrorBox error={save.error || clear.error} /></div>}
    </section>
  )
}

function RefreshCard({ settings }: { settings: Settings }) {
  const qc = useQueryClient()
  const [days, setDays] = useState(String(settings.refresh_days))
  const estimate = useQuery({ queryKey: ['estimate', days], queryFn: () => api.get<Estimate>(`/api/refresh/estimate?older_than_days=${Number(days) || 0}`) })
  const run = useMutation({
    mutationFn: (params: Record<string, unknown>) => api.post('/api/jobs', { kind: 'refresh', params }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['jobs'] }),
  })
  const e = estimate.data
  return (
    <section className="card" aria-label="Refresh details">
      <div className="card-head"><h2>Fetch and refresh details</h2>{e && <span className="hint">Quota today: {fmtNumber(e.used_today)} of {fmtNumber(e.daily_quota)} units</span>}</div>
      <p className="secondary" style={{ marginTop: 0 }}>Details older than {settings.refresh_days} days are refreshed automatically when automatic refresh is on. Changed details are added as new versions; nothing is deleted.</p>
      <div className="row">
        <span>Items fetched more than</span>
        <input className="input num-5" type="number" min={0} value={days} onChange={(ev) => setDays(ev.target.value)} aria-label="Days" />
        <span>days ago (or never):</span>
        {e && <b className="num">{fmtNumber(e.videos)} videos, {fmtNumber(e.channels)} channels, about {fmtNumber(e.units)} units</b>}
      </div>
      <div className="row" style={{ marginTop: 12 }}>
        <button className="btn primary" disabled={!settings.api_key || run.isPending || !e || (e.videos + e.channels === 0)} onClick={() => run.mutate({ older_than_days: Number(days) || 0 })}>Refresh these</button>
        <button className="btn" disabled={!settings.api_key || run.isPending} onClick={() => run.mutate({ older_than_days: 0, only_unavailable: true })}>Recheck unavailable</button>
        {!settings.api_key && <span className="muted">Add an API key first.</span>}
      </div>
      {run.error && <div style={{ marginTop: 8 }}><ErrorBox error={run.error} /></div>}
    </section>
  )
}

function PreferencesCard({ settings }: { settings: Settings }) {
  const qc = useQueryClient()
  const [form, setForm] = useState(settings)
  const save = useMutation({
    mutationFn: (patch: Partial<Settings>) => api.patch<Settings>('/api/settings', patch),
    onSuccess: () => qc.invalidateQueries(),
  })
  const zones = (Intl as unknown as { supportedValuesOf?: (k: string) => string[] }).supportedValuesOf?.('timeZone') ?? []
  const changed: Partial<Settings> = {}
  for (const k of ['display_timezone', 'refresh_days', 'auto_refresh', 'daily_quota', 'near_auto_seconds', 'near_review_seconds', 'thumbnails_enabled'] as const) {
    if (form[k] !== settings[k]) (changed as Record<string, unknown>)[k] = form[k]
  }
  return (
    <section className="card" aria-label="Preferences">
      <div className="card-head"><h2>Preferences</h2></div>
      <div className="stack">
        <label className="field">Display time zone (used for days, hours and charts)
          <select className="select" style={{ width: 320 }} value={form.display_timezone ?? ''} onChange={(e) => setForm({ ...form, display_timezone: e.target.value || null })}>
            <option value="">This computer ({settings.effective_timezone})</option>
            {zones.map((z) => <option key={z} value={z}>{z}</option>)}
          </select>
        </label>
        <div className="row" style={{ gap: 16 }}>
          <label className="field">Refresh period (days)<input className="input num-5" type="number" min={1} value={form.refresh_days} onChange={(e) => setForm({ ...form, refresh_days: Number(e.target.value) || 1 })} /></label>
          <label className="field">Daily quota limit (units)<input className="input" style={{ width: 110 }} type="number" min={1} value={form.daily_quota} onChange={(e) => setForm({ ...form, daily_quota: Number(e.target.value) || 1 })} /></label>
          <label className="field">Merge automatically within (s)<input className="input num-5" type="number" min={0} value={form.near_auto_seconds} onChange={(e) => setForm({ ...form, near_auto_seconds: Number(e.target.value) || 0 })} /></label>
          <label className="field">Offer review within (s)<input className="input num-5" type="number" min={0} value={form.near_review_seconds} onChange={(e) => setForm({ ...form, near_review_seconds: Number(e.target.value) || 0 })} /></label>
        </div>
        <label className="check"><input type="checkbox" checked={form.auto_refresh} onChange={(e) => setForm({ ...form, auto_refresh: e.target.checked })} />Refresh details and images automatically when they are older than the refresh period</label>
        <label className="check"><input type="checkbox" checked={form.thumbnails_enabled} onChange={(e) => setForm({ ...form, thumbnails_enabled: e.target.checked })} />Archive images for the videos and channels selected on the Archive page</label>
        <div className="row">
          <span className="spacer" />
          {(changed.near_auto_seconds !== undefined || changed.near_review_seconds !== undefined) && <span className="muted">Duplicate thresholds apply at the next import or rebuild.</span>}
          <button className="btn primary" disabled={!Object.keys(changed).length || save.isPending} onClick={() => save.mutate(changed)}>Save preferences</button>
        </div>
        {save.error && <ErrorBox error={save.error} />}
      </div>
    </section>
  )
}

function LibraryCard({ status }: { status: Status }) {
  const qc = useQueryClient()
  const [thumbs, setThumbs] = useState(false)
  const backup = useMutation({ mutationFn: () => api.post<{ folder: string; files: { file: string; bytes: number }[] }>('/api/backup', { include_thumbnails: thumbs }) })
  const rebuild = useMutation({ mutationFn: () => api.post('/api/jobs', { kind: 'rebuild', params: {} }), onSuccess: () => qc.invalidateQueries({ queryKey: ['jobs'] }) })
  return (
    <section className="card" aria-label="Library">
      <div className="card-head"><h2>Library</h2></div>
      <dl className="kv">
        <dt>Folder</dt><dd>{status.library}</dd>
        <dt>Image archive</dt><dd>{fmtNumber(status.media.blobs)} images, {fmtBytes(status.media.bytes)}</dd>
      </dl>
      <div className="row" style={{ marginTop: 12 }}>
        <label className="check"><input type="checkbox" checked={thumbs} onChange={(e) => setThumbs(e.target.checked)} />Include images</label>
        <button className="btn" onClick={() => backup.mutate()} disabled={backup.isPending}>Create backup</button>
        <button className="btn ghost" onClick={() => rebuild.mutate()} disabled={rebuild.isPending} title="Recompute all events from stored records and decisions">Rebuild history</button>
      </div>
      {backup.data && <div className="notice" style={{ marginTop: 8 }}>Backup saved to {backup.data.folder} ({backup.data.files.map((f) => `${f.file} ${fmtBytes(f.bytes)}`).join(', ')}).</div>}
      {(backup.error || rebuild.error) && <div style={{ marginTop: 8 }}><ErrorBox error={backup.error || rebuild.error} /></div>}
    </section>
  )
}

export function SettingsPage() {
  const settings = useQuery({ queryKey: ['settings'], queryFn: () => api.get<Settings>('/api/settings') })
  const status = useQuery({ queryKey: ['status'], queryFn: () => api.get<Status>('/api/status') })
  return (
    <div className="page">
      <PageHead title="Settings" />
      {settings.error && <ErrorBox error={settings.error} />}
      {!settings.data ? <div className="card"><LoadingRows rows={5} /></div> : (
        <div className="grid-2" style={{ alignItems: 'start' }}>
          <div className="stack">
            <ApiKeyCard settings={settings.data} />
            <RefreshCard settings={settings.data} />
            {status.data && <LibraryCard status={status.data} />}
          </div>
          <div className="stack">
            <PreferencesCard key={JSON.stringify(settings.data)} settings={settings.data} />
            <section className="card" aria-label="Jobs"><div className="card-head"><h2>Jobs</h2></div><JobsPanel limit={10} /></section>
          </div>
        </div>
      )}
    </div>
  )
}
