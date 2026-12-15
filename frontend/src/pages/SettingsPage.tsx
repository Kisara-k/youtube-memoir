import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { KeyRound } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'
import { api } from '../api/client'
import type { Settings, Status } from '../api/types'
import { AccountsCard } from '../components/AccountsCard'
import { ColorSwatch, SavedColorMenu } from '../components/CustomColorPicker'
import { JobsPanel } from '../components/jobs'
import { PageHead } from '../components/layout'
import { ErrorBox, LoadingRows } from '../components/ui'
import {
  customize, revealThemesFolder, saveThemeAs, updateAppearance, useAppearance,
  type ControlBorder, type ControlCorners, type Effective, type Mode, type Outline,
} from '../lib/appearance'
import { fmtBytes, fmtNumber } from '../lib/format'
import { NumberField } from '../ui-kit/NumberField'
import { toast } from '../ui-kit/toast'

function ApiKeyCard({ settings }: { settings: Settings }) {
  const qc = useQueryClient()
  const [key, setKey] = useState('')
  const save = useMutation({ mutationFn: () => api.put('/api/settings/api-key', { key }), onSuccess: () => { setKey(''); test.reset(); qc.invalidateQueries(); toast('API key saved') } })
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

const PREFERENCE_FIELDS = ['display_timezone', 'refresh_days', 'daily_quota', 'near_auto_seconds', 'near_review_seconds'] as const

function PreferencesCard({ settings }: { settings: Settings }) {
  const qc = useQueryClient()
  const [form, setForm] = useState(settings)
  const save = useMutation({
    mutationFn: (patch: Partial<Settings>) => api.patch<Settings>('/api/settings', patch),
    onSuccess: () => { qc.invalidateQueries(); toast('Preferences saved') },
  })
  const zones = (Intl as unknown as { supportedValuesOf?: (k: string) => string[] }).supportedValuesOf?.('timeZone') ?? []
  const changed: Partial<Settings> = {}
  for (const k of PREFERENCE_FIELDS) {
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
          <label className="field" title="Starting value of 'last checked more than N days ago' on the Downloads page">Default recheck age (days)<NumberField className="num-5" min={1} value={form.refresh_days} onChange={(refresh_days) => setForm({ ...form, refresh_days })} /></label>
          <label className="field">Daily quota limit (units)<NumberField style={{ width: 110 }} min={1} value={form.daily_quota} onChange={(daily_quota) => setForm({ ...form, daily_quota })} /></label>
          <label className="field">Merge automatically within (s)<NumberField className="num-5" min={0} value={form.near_auto_seconds} onChange={(near_auto_seconds) => setForm({ ...form, near_auto_seconds })} /></label>
          <label className="field">Offer review within (s)<NumberField className="num-5" min={0} value={form.near_review_seconds} onChange={(near_review_seconds) => setForm({ ...form, near_review_seconds })} /></label>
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

const ACCENT_PRESETS = [
  { label: 'Green', value: '#5fe0a8' }, { label: 'Blue', value: '#5b9cf5' }, { label: 'Amber', value: '#f5a25b' },
  { label: 'Rose', value: '#f06b8f' }, { label: 'Violet', value: '#a78bfa' },
]
const SURFACE_PRESETS = [
  { label: 'Green', value: '#2f6f5a' }, { label: 'Neutral', value: '#5f6368' }, { label: 'Blue', value: '#3d5a80' }, { label: 'Plum', value: '#6a4c7a' },
]
const RADIUS_PRESETS = [{ label: 'Square', value: 0 }, { label: 'Small', value: 4 }, { label: 'Medium', value: 8 }, { label: 'Large', value: 12 }]
const OUTLINES: { label: string; value: Outline }[] = [{ label: 'None', value: 'none' }, { label: 'Subtle', value: 'subtle' }, { label: 'Strong', value: 'strong' }]
const CONTROL_CORNERS: { label: string; value: ControlCorners }[] = [
  { label: 'Match', value: 'match' }, { label: 'Square', value: 'square' }, { label: 'Small', value: 'small' },
  { label: 'Medium', value: 'medium' }, { label: 'Large', value: 'large' }, { label: 'Round', value: 'round' },
]
const CONTROL_BORDERS: { label: string; value: ControlBorder }[] = [{ label: 'None', value: 'none' }, { label: 'Subtle', value: 'subtle' }, { label: 'Strong', value: 'strong' }]
const MODES: { label: string; value: Mode }[] = [{ label: 'Match system', value: 'system' }, { label: 'Light', value: 'light' }, { label: 'Dark', value: 'dark' }]

function AppearanceCard() {
  const { state, error } = useAppearance()
  const [name, setName] = useState('')
  if (!state) return <section className="card" aria-label="Appearance"><div className="card-head"><h2>Appearance</h2></div><LoadingRows rows={3} /></section>
  const v: Effective = state.effective
  const customized = Object.keys(state.overrides).length > 0
  const themeName = state.themes.find((t) => t.id === state.theme)?.name ?? state.theme
  const set = (changes: Partial<Effective>) => customize(changes)
  return (
    <section className="card" aria-label="Appearance">
      <div className="card-head">
        <h2>Appearance</h2>
        <span className="hint" title={state.paths.active}>{state.follow === 'shared' ? 'Shared with other apps' : 'This app only'}</span>
      </div>
      <div className="stack">
        <div className="field-row">
          <span className="field-label">Sync</span>
          <label className="check">
            <input type="checkbox" checked={state.follow === 'shared'}
              onChange={(e) => void updateAppearance({ follow: e.target.checked ? 'shared' : 'app' })} />
            Use the appearance shared with other apps on this computer
          </label>
        </div>
        <div className="field-row">
          <label className="field-label" htmlFor="ap-theme">Theme</label>
          <div className="row">
            <select id="ap-theme" className="select" value={state.theme} onChange={(e) => void updateAppearance({ theme: e.target.value })}>
              {state.themes.map((t) => <option key={t.id} value={t.id}>{t.name}{t.source === 'user' ? ' (yours)' : ''}</option>)}
            </select>
            <button className="btn ghost" onClick={revealThemesFolder} title={state.paths.themes}>Open themes folder</button>
          </div>
        </div>
        <div className="field-row">
          <span className="field-label" id="ap-mode">Mode</span>
          <div className="seg" role="group" aria-labelledby="ap-mode">
            {MODES.map((m) => <button key={m.value} aria-pressed={state.mode === m.value} onClick={() => void updateAppearance({ mode: m.value })}>{m.label}</button>)}
          </div>
        </div>
        <div className="field-row">
          <span className="field-label" id="ap-contrast">Contrast</span>
          <div className="seg" role="group" aria-labelledby="ap-contrast">
            <button aria-pressed={state.contrast === 'standard'} onClick={() => void updateAppearance({ contrast: 'standard' })}>Standard</button>
            <button aria-pressed={state.contrast === 'more'} onClick={() => void updateAppearance({ contrast: 'more' })}>More</button>
          </div>
        </div>

        <h3 className="subhead">Customize {themeName}</h3>
        <div className="field-row">
          <span className="field-label" id="ap-material">Material</span>
          <div className="seg" role="group" aria-labelledby="ap-material">
            <button aria-pressed={v.material === 'glass'} onClick={() => set({ material: 'glass' })}>Glass</button>
            <button aria-pressed={v.material === 'solid'} onClick={() => set({ material: 'solid' })}>Solid</button>
          </div>
        </div>
        <div className="field-row">
          <span className="field-label" id="ap-accent">Accent</span>
          <div className="swatches" role="group" aria-labelledby="ap-accent">
            {ACCENT_PRESETS.map((x) => (
              <ColorSwatch key={x.value} label={x.label} color={x.value} selected={v.accent === x.value} onSelect={() => set({ accent: x.value })} />
            ))}
            <SavedColorMenu label="Accent color palette" selection={ACCENT_PRESETS.some((x) => x.value === v.accent) ? '' : v.accent}
              seed={v.accent} onSelect={(accent) => set({ accent })} />
          </div>
        </div>
        <div className="field-row">
          <span className="field-label" id="ap-surface">Surfaces</span>
          <div className="row" role="group" aria-labelledby="ap-surface">
            <div className="seg">
              {SURFACE_PRESETS.map((x) => <button key={x.value} aria-pressed={v.surface === x.value} onClick={() => set({ surface: x.value })}>{x.label}</button>)}
            </div>
            <SavedColorMenu label="Surface color palette" selection={SURFACE_PRESETS.some((x) => x.value === v.surface) ? '' : v.surface}
              seed={v.surface} onSelect={(surface) => set({ surface })} />
          </div>
        </div>
        <div className="field-row">
          <span className="field-label" id="ap-corners">Corners</span>
          <div className="seg" role="group" aria-labelledby="ap-corners">
            {RADIUS_PRESETS.map((r) => <button key={r.value} aria-pressed={v.radius === r.value} onClick={() => set({ radius: r.value })}>{r.label}</button>)}
          </div>
        </div>
        <div className="field-row">
          <span className="field-label" id="ap-outline">Outlines</span>
          <div className="seg" role="group" aria-labelledby="ap-outline">
            {OUTLINES.map((o) => <button key={o.value} aria-pressed={v.outline === o.value} onClick={() => set({ outline: o.value })}>{o.label}</button>)}
          </div>
        </div>

        <h3 className="subhead">Controls <span className="muted" title="Kept with this app's settings, not in the shared appearance">(this app)</span></h3>
        <div className="field-row">
          <span className="field-label" id="ap-ctl-corners">Corners</span>
          <div className="seg" role="group" aria-labelledby="ap-ctl-corners">
            {CONTROL_CORNERS.map((c) => <button key={c.value} aria-pressed={state.controls.corners === c.value}
              title={c.value === 'match' ? 'Follow the theme corners above' : undefined}
              onClick={() => void updateAppearance({ controls: { corners: c.value } })}>{c.label}</button>)}
          </div>
        </div>
        <div className="field-row">
          <span className="field-label" id="ap-field-border" title="Text fields, dropdowns, number fields and toggle bars">Field borders</span>
          <div className="seg" role="group" aria-labelledby="ap-field-border">
            {CONTROL_BORDERS.map((b) => <button key={b.value} aria-pressed={state.controls.field_border === b.value}
              onClick={() => void updateAppearance({ controls: { field_border: b.value } })}>{b.label}</button>)}
          </div>
          {state.controls.field_border !== 'strong' && <span className="muted">{state.contrast === 'more'
            ? 'More contrast keeps the full border.' : 'Below the 3:1 edge contrast guideline.'}</span>}
        </div>
        <div className="field-row">
          <span className="field-label" id="ap-button-border" title="Buttons and chips">Button borders</span>
          <div className="seg" role="group" aria-labelledby="ap-button-border">
            {CONTROL_BORDERS.map((b) => <button key={b.value} aria-pressed={state.controls.button_border === b.value}
              onClick={() => void updateAppearance({ controls: { button_border: b.value } })}>{b.label}</button>)}
          </div>
        </div>
        <div className="row appearance-preview" inert>
          <button className="btn primary">Primary</button>
          <button className="btn">Secondary</button>
          <span className="chip" aria-pressed="true">Selected</span>
          <span className="badge accent">12</span>
          <input className="input" style={{ width: 96 }} defaultValue="Text" aria-label="Sample text field" />
          <select className="select" aria-label="Sample dropdown" defaultValue="a"><option value="a">Dropdown</option><option value="b">Second</option></select>
          <NumberField className="num-5" value={12} onChange={() => {}} aria-label="Sample number field" />
          <label className="check"><input type="checkbox" defaultChecked />Check</label>
          <a className="accent-link">Link text</a>
        </div>
        {state.accent_moved > 0.1 && <p className="muted">The accent was adjusted so text and controls stay readable.</p>}
        <form className="row" onSubmit={(e) => { e.preventDefault(); if (name.trim()) { void saveThemeAs(name.trim()).then((saved) => { if (saved) toast(`Theme "${name.trim()}" saved`) }); setName('') } }}>
          <input className="input" value={name} maxLength={60} placeholder="New theme name" aria-label="New theme name" onChange={(e) => setName(e.target.value)} />
          <button className="btn" type="submit" disabled={!name.trim()}>Save as theme</button>
          {customized && <button className="btn ghost" type="button" onClick={() => customize({ accent: null, surface: null, material: null, radius: null, outline: null })}>
            Reset to {themeName}
          </button>}
        </form>
        {error && <ErrorBox error={error} />}
        {state.warnings.length > 0 && <ul className="theme-warnings" aria-label="Theme file problems">
          {state.warnings.map((w) => <li key={w}>{w}</li>)}
        </ul>}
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
            <AppearanceCard />
            <AccountsCard />
            <ApiKeyCard settings={settings.data} />
            {status.data && <LibraryCard status={status.data} />}
          </div>
          <div className="stack">
            <PreferencesCard key={JSON.stringify(PREFERENCE_FIELDS.map((field) => settings.data?.[field]))} settings={settings.data} />
            <section className="card" aria-label="Jobs"><div className="card-head"><h2>Jobs</h2></div><JobsPanel limit={10} /></section>
          </div>
        </div>
      )}
    </div>
  )
}
