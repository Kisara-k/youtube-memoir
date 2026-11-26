import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowDown, ArrowUp, Check, KeyRound, RotateCcw } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'
import { api } from '../api/client'
import type { Settings, Status } from '../api/types'
import { JobsPanel } from '../components/jobs'
import { PageHead } from '../components/layout'
import { ErrorBox, LoadingRows } from '../components/ui'
import { ACCENTS, setAppearance, SURFACES, useAppearance, type Mode } from '../lib/appearance'
import { fmtBytes, fmtNumber } from '../lib/format'
import { useAccounts } from '../state/queries'

function ApiKeyCard({ settings }: { settings: Settings }) {
  const qc = useQueryClient()
  const [key, setKey] = useState('')
  const save = useMutation({ mutationFn: () => api.put('/api/settings/api-key', { key }), onSuccess: () => { setKey(''); test.reset(); qc.invalidateQueries() } })
  const clear = useMutation({ mutationFn: () => api.del('/api/settings/api-key'), onSuccess: () => { test.reset(); qc.invalidateQueries() } })
  const test = useMutation({ mutationFn: () => api.post<{ ok: boolean; message: string }>('/api/settings/api-key/test') })
  return (
    <section className="card" aria-label="YouTube Data API key">
      <div className="card-head"><h2>YouTube Data API key</h2>{settings.api_key ? <span className="badge good">Set ({settings.api_key})</span> : <span className="badge">Not set</span>}</div>
      <p className="secondary" style={{ marginTop: 0 }}>
        Needed only for video and channel details (titles, channels, lengths, availability) and channel pictures. The key is kept as
        YOUTUBE_DATA_API_V3_KEY in the project's .env file (ignored by Git), is never shown again and is sent nowhere except YouTube.
      </p>
      <form className="row" onSubmit={(e) => { e.preventDefault(); if (key.trim()) save.mutate() }}>
        <KeyRound size={16} className="muted" aria-hidden="true" />
        <input className="input" style={{ width: 340 }} type="password" autoComplete="off" placeholder={settings.api_key ? 'Replace the key' : 'Paste your API key'} value={key} onChange={(e) => setKey(e.target.value)} aria-label="API key" />
        <button className="btn primary" type="submit" disabled={key.trim().length < 10 || save.isPending}>Save key</button>
        {settings.api_key && <button className="btn" type="button" onClick={() => test.mutate()} disabled={test.isPending} title="One API call, 1 quota unit">{test.isPending ? 'Testing' : 'Test key'}</button>}
        {settings.api_key === '.env file' && <button className="btn ghost danger" type="button" onClick={() => clear.mutate()}>Remove key</button>}
      </form>
      {test.data && <div className={`notice${test.data.ok ? '' : ' warn'}`} style={{ marginTop: 8 }} role="status">{test.data.message}</div>}
      {(save.error || clear.error || test.error) && <div style={{ marginTop: 8 }}><ErrorBox error={save.error || clear.error || test.error} /></div>}
      <p className="muted" style={{ marginBottom: 0 }}>Details and images are downloaded only when you start them on the <Link to="/downloads">Downloads</Link> page.</p>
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
  for (const k of ['display_timezone', 'refresh_days', 'daily_quota', 'near_auto_seconds', 'near_review_seconds'] as const) {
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
          <label className="field" title="Starting value of 'last checked more than N days ago' on the Downloads page">Default recheck age (days)<input className="input num-5" type="number" min={1} value={form.refresh_days} onChange={(e) => setForm({ ...form, refresh_days: Number(e.target.value) || 1 })} /></label>
          <label className="field">Daily quota limit (units)<input className="input" style={{ width: 110 }} type="number" min={1} value={form.daily_quota} onChange={(e) => setForm({ ...form, daily_quota: Number(e.target.value) || 1 })} /></label>
          <label className="field">Merge automatically within (s)<input className="input num-5" type="number" min={0} value={form.near_auto_seconds} onChange={(e) => setForm({ ...form, near_auto_seconds: Number(e.target.value) || 0 })} /></label>
          <label className="field">Offer review within (s)<input className="input num-5" type="number" min={0} value={form.near_review_seconds} onChange={(e) => setForm({ ...form, near_review_seconds: Number(e.target.value) || 0 })} /></label>
        </div>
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

function AppearanceCard() {
  const a = useAppearance()
  return (
    <section className="card" aria-label="Appearance">
      <div className="card-head"><h2>Appearance</h2><span className="hint">Saved in this browser</span></div>
      <div className="stack">
        <div className="field-row">
          <span className="field-label" id="ap-mode">Theme</span>
          <div className="seg" role="group" aria-labelledby="ap-mode">
            {(['system', 'light', 'dark'] as Mode[]).map((m) => (
              <button key={m} aria-pressed={a.mode === m} onClick={() => setAppearance({ mode: m })}>
                {m === 'system' ? 'Match system' : m === 'light' ? 'Light' : 'Dark'}
              </button>
            ))}
          </div>
        </div>
        <div className="field-row">
          <span className="field-label" id="ap-accent">Accent</span>
          <div className="swatches" role="radiogroup" aria-labelledby="ap-accent">
            {ACCENTS.map((x) => (
              <button key={x.value} role="radio" aria-checked={a.accent === x.value} className="swatch" title={x.label} aria-label={x.label}
                style={{ background: x.swatch }} onClick={() => setAppearance({ accent: x.value })}>
                {a.accent === x.value && <Check aria-hidden="true" />}
              </button>
            ))}
          </div>
        </div>
        <div className="field-row">
          <span className="field-label" id="ap-surface">Surfaces</span>
          <div className="seg" role="group" aria-labelledby="ap-surface">
            {SURFACES.map((s) => (
              <button key={s.value} aria-pressed={a.surface === s.value} onClick={() => setAppearance({ surface: s.value })}>{s.label}</button>
            ))}
          </div>
        </div>
        <div className="row appearance-preview" aria-hidden="true">
          <button className="btn primary" tabIndex={-1}>Primary</button>
          <button className="btn" tabIndex={-1}>Secondary</button>
          <span className="chip" aria-pressed="true">Selected</span>
          <span className="badge accent">12</span>
          <a className="accent-link">Link text</a>
        </div>
      </div>
    </section>
  )
}

/** Account order (filters, legends, charts) and series colors; stored with the library. */
function AccountsCard({ settings }: { settings: Settings }) {
  const qc = useQueryClient()
  const { accounts, slotFor } = useAccounts()
  const save = useMutation({
    mutationFn: (patch: Partial<Settings>) => api.patch<Settings>('/api/settings', patch),
    // Apply at once; the server's answer (or a refetch after an error) settles it.
    onMutate: (patch) => qc.setQueryData<Settings>(['settings'], (s) => (s ? { ...s, ...patch } : s)),
    onSuccess: (s) => qc.setQueryData(['settings'], s),
    onError: () => qc.invalidateQueries({ queryKey: ['settings'] }),
  })
  const move = (i: number, by: number) => {
    const ids = accounts.map((x) => x.id)
    ;[ids[i], ids[i + by]] = [ids[i + by], ids[i]]
    save.mutate({ account_order: ids })
  }
  const custom = settings.account_order.length > 0 || Object.keys(settings.account_colors).length > 0
  return (
    <section className="card" aria-label="Accounts">
      <div className="card-head">
        <h2>Accounts</h2>
        <button className="btn ghost small" disabled={!custom || save.isPending} onClick={() => save.mutate({ account_order: [], account_colors: {} })}>
          <RotateCcw />Reset order and colors
        </button>
      </div>
      <p className="secondary" style={{ marginTop: 0 }}>The order used in filters, charts and legends, and each account's color.</p>
      {!accounts.length && <p className="muted">No accounts yet.</p>}
      <ol className="acct-list">
        {accounts.map((x, i) => (
          <li key={x.id}>
            <span className="dot" style={{ background: `var(--s${slotFor(x.id)})` }} />
            <span className="acct-name">{x.label}</span>
            <div className="swatches small" role="radiogroup" aria-label={`Color of ${x.label}`}>
              {Array.from({ length: 8 }, (_, s) => s + 1).map((s) => (
                <button key={s} role="radio" aria-checked={slotFor(x.id) === s} className="swatch" aria-label={`Color ${s}`}
                  style={{ background: `var(--s${s})` }} onClick={() => save.mutate({ account_colors: { ...settings.account_colors, [x.id]: s } })} />
              ))}
            </div>
            <button className="btn icon small ghost" disabled={i === 0} onClick={() => move(i, -1)} aria-label={`Move ${x.label} up`}><ArrowUp /></button>
            <button className="btn icon small ghost" disabled={i === accounts.length - 1} onClick={() => move(i, 1)} aria-label={`Move ${x.label} down`}><ArrowDown /></button>
          </li>
        ))}
      </ol>
      {save.error && <ErrorBox error={save.error} />}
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
            <AppearanceCard />
            <AccountsCard settings={settings.data} />
            <ApiKeyCard settings={settings.data} />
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
