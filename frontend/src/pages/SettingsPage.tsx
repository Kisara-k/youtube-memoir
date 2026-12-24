import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { KeyRound } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router'
import { api } from '../api/client'
import type { Settings, Status } from '../api/types'
import { AccountsCard } from '../components/AccountsCard'
import { JobsPanel } from '../components/jobs'
import { PageHead } from '../components/layout'
import { ErrorBox, LoadingRows } from '../components/ui'
import { fmtBytes, fmtNumber } from '../lib/format'
import { AppearanceSettings } from '../theme-kit/ui/AppearanceSettings'
import { Combobox } from '../theme-kit/ui/Combobox'
import { NumberField } from '../theme-kit/ui/NumberField'
import { toast } from '../theme-kit/ui/toast'

function ApiKeyCard({ settings }: { settings: Settings }) {
  const qc = useQueryClient()
  const [key, setKey] = useState('')
  const save = useMutation({ mutationFn: () => api.put('/api/settings/api-key', { key }), onSuccess: () => { setKey(''); test.reset(); qc.invalidateQueries(); toast('API key saved') } })
  const clear = useMutation({ mutationFn: () => api.del('/api/settings/api-key'), onSuccess: () => { test.reset(); qc.invalidateQueries() } })
  const test = useMutation({ mutationFn: () => api.post<{ ok: boolean; message: string }>('/api/settings/api-key/test') })
  const fromEnvironment = settings.api_key === 'environment'
  return (
    <section className="card" aria-label="YouTube Data API key">
      <div className="card-head"><h2>YouTube Data API key</h2>{settings.api_key ? <span className="badge good">Set</span> : <span className="badge">Not set</span>}</div>
      <p className="secondary" style={{ marginTop: 0 }}>
        Needed only for video and channel details (titles, channels, lengths, availability) and channel pictures.
        The key stays on this computer, is never shown again and is sent only to YouTube.
      </p>
      <form className="row" onSubmit={(e) => { e.preventDefault(); if (key.trim()) save.mutate() }}>
        {!fromEnvironment && <>
          <KeyRound size={16} className="muted" aria-hidden="true" />
          <input className="input" style={{ flex: '1 1 160px' }} type="password" autoComplete="off" placeholder={settings.api_key ? 'Replace the key' : 'Paste your API key'} value={key} onChange={(e) => setKey(e.target.value)} aria-label="API key" />
          <button className="btn primary" type="submit" disabled={key.trim().length < 10 || save.isPending}>Save key</button>
        </>}
        {settings.api_key && <button className="btn" type="button" onClick={() => test.mutate()} disabled={test.isPending} title="Uses 1 unit of the daily quota">{test.isPending ? 'Testing' : 'Test key'}</button>}
        {settings.api_key === '.env file' && <button className="btn ghost danger" type="button" onClick={() => clear.mutate()}>Remove key</button>}
        {fromEnvironment && <span className="muted">Set by the YOUTUBE_DATA_API_V3_KEY environment variable, so it cannot be changed here.</span>}
      </form>
      {test.data && <div className={`notice${test.data.ok ? '' : ' warn'}`} style={{ marginTop: 'var(--ui-space-sm)' }} role="status">{test.data.message}</div>}
      {(save.error || clear.error || test.error) && <div style={{ marginTop: 'var(--ui-space-sm)' }}><ErrorBox error={save.error || clear.error || test.error} /></div>}
      <p className="muted" style={{ marginBottom: 0 }}>Details and images are downloaded only when you start them on the <Link to="/downloads">Downloads</Link> page.</p>
    </section>
  )
}

const zoneLabel = (zone: string) => zone.replaceAll('_', ' ')
const SUPPORTED_ZONES = (Intl as unknown as { supportedValuesOf?: (k: string) => string[] }).supportedValuesOf?.('timeZone') ?? []
const TIME_ZONES = [...new Set(['UTC', ...SUPPORTED_ZONES])].map((zone) => ({ value: zone, label: zoneLabel(zone) }))

const PREFERENCE_FIELDS = ['display_timezone', 'refresh_days', 'daily_quota', 'near_auto_seconds', 'near_review_seconds'] as const

function PreferencesCard({ settings }: { settings: Settings }) {
  const qc = useQueryClient()
  const [form, setForm] = useState(settings)
  const [saved, setSaved] = useState(settings)
  const save = useMutation({
    mutationFn: (patch: Partial<Settings>) => api.patch<Settings>('/api/settings', patch),
    onSuccess: (_, patch) => { setSaved((s) => ({ ...s, ...patch })); qc.invalidateQueries() },
  })
  const computerZone = Intl.DateTimeFormat().resolvedOptions().timeZone
  const zoneOptions = useMemo(() => {
    const kept = form.display_timezone && !TIME_ZONES.some((zone) => zone.value === form.display_timezone)
      ? [{ value: form.display_timezone, label: zoneLabel(form.display_timezone) }] : []
    return [{ value: '', label: `This computer (${zoneLabel(computerZone)})` }, ...kept, ...TIME_ZONES]
  }, [computerZone, form.display_timezone])
  const changed: Partial<Settings> = {}
  for (const k of PREFERENCE_FIELDS) {
    if (form[k] !== saved[k]) (changed as Record<string, unknown>)[k] = form[k]
  }
  // Every setting on this page applies at once; a short pause lets a typed number finish first.
  const pending = JSON.stringify(changed)
  const { mutate } = save
  useEffect(() => {
    if (pending === '{}') return
    const timer = window.setTimeout(() => mutate(JSON.parse(pending) as Partial<Settings>), 500)
    return () => window.clearTimeout(timer)
  }, [pending, mutate])
  return (
    <section className="card" aria-label="Preferences">
      <div className="card-head"><h2>Preferences</h2></div>
      <div className="stack">
        <label className="field">Time zone for days, hours and charts
          <Combobox style={{ width: 320 }} value={form.display_timezone ?? ''} options={zoneOptions}
            onChange={(zone) => setForm({ ...form, display_timezone: zone || null })} />
        </label>
        <div className="field-grid">
          <label className="field" title="Starting value of 'last checked more than N days ago' on the Downloads page">Recheck downloads older than
            <NumberField min={1} unit="days" value={form.refresh_days} onChange={(refresh_days) => setForm({ ...form, refresh_days })} /></label>
          <label className="field" title="YouTube Data API quota this app may use per day">Daily API quota
            <NumberField min={1} unit="units" value={form.daily_quota} onChange={(daily_quota) => setForm({ ...form, daily_quota })} /></label>
          <label className="field" title="Two records of the same watch closer than this are merged without asking">Merge duplicates within
            <NumberField min={0} unit="sec" value={form.near_auto_seconds} onChange={(near_auto_seconds) => setForm({ ...form, near_auto_seconds })} /></label>
          <label className="field" title="Records closer than this are listed on the Duplicate review page">Ask about duplicates within
            <NumberField min={0} unit="sec" value={form.near_review_seconds} onChange={(near_review_seconds) => setForm({ ...form, near_review_seconds })} /></label>
        </div>
        <p className="muted" style={{ margin: 0 }}>Duplicate settings take effect at the next import or rebuild.</p>
        {save.error && <ErrorBox error={save.error} />}
      </div>
    </section>
  )
}

function AppearanceCard() {
  return (
    <section className="card" aria-label="Appearance">
      <div className="card-head"><h2>Appearance</h2></div>
      <AppearanceSettings />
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
      <div className="row" style={{ marginTop: 'var(--ui-space-lg)' }}>
        <label className="check"><input type="checkbox" checked={thumbs} onChange={(e) => setThumbs(e.target.checked)} />Include images</label>
        <button className="btn" onClick={() => backup.mutate()} disabled={backup.isPending}>Create backup</button>
        <button className="btn ghost" onClick={() => rebuild.mutate()} disabled={rebuild.isPending} title="Recompute all events from stored records and decisions">Rebuild history</button>
      </div>
      {backup.data && <div className="notice" style={{ marginTop: 'var(--ui-space-sm)' }}>Backup saved to {backup.data.folder} ({backup.data.files.map((f) => `${f.file} ${fmtBytes(f.bytes)}`).join(', ')}).</div>}
      {(backup.error || rebuild.error) && <div style={{ marginTop: 'var(--ui-space-sm)' }}><ErrorBox error={backup.error || rebuild.error} /></div>}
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
            <AppearanceCard />
            <AccountsCard />
            <ApiKeyCard settings={settings.data} />
            {status.data && <LibraryCard status={status.data} />}
          </div>
          <div className="stack">
            <PreferencesCard settings={settings.data} />
            <section className="card" aria-label="Jobs"><div className="card-head"><h2>Jobs</h2></div><JobsPanel limit={10} /></section>
          </div>
        </div>
      )}
    </div>
  )
}
