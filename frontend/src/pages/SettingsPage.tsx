import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { KeyRound } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router'
import { api } from '../api/client'
import type { Settings, Status } from '../api/types'
import { AccountsCard } from '../components/AccountsCard'
import { ColorSwatch, SavedColorMenu } from '../components/CustomColorPicker'
import { JobsPanel } from '../components/jobs'
import { PageHead } from '../components/layout'
import { ErrorBox, LoadingRows } from '../components/ui'
import {
  customize, edgeColor, previewVars, revealThemesFolder, saveThemeAs, updateAppearance, useAppearance,
  type ControlValues, type Effective, type Mode,
} from '../lib/appearance'
import { fmtBytes, fmtNumber } from '../lib/format'
import { Combobox } from '../ui-kit/Combobox'
import { NumberField } from '../ui-kit/NumberField'
import { Slider } from '../ui-kit/Slider'
import { toast } from '../ui-kit/toast'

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
      {test.data && <div className={`notice${test.data.ok ? '' : ' warn'}`} style={{ marginTop: 8 }} role="status">{test.data.message}</div>}
      {(save.error || clear.error || test.error) && <div style={{ marginTop: 8 }}><ErrorBox error={save.error || clear.error || test.error} /></div>}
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
        <div className="row" style={{ gap: 16 }}>
          <label className="field" title="Starting value of 'last checked more than N days ago' on the Downloads page">Recheck downloads older than
            <NumberField style={{ width: 110 }} min={1} unit="days" value={form.refresh_days} onChange={(refresh_days) => setForm({ ...form, refresh_days })} /></label>
          <label className="field" title="YouTube Data API quota this app may use per day">Daily API quota
            <NumberField style={{ width: 130 }} min={1} unit="units" value={form.daily_quota} onChange={(daily_quota) => setForm({ ...form, daily_quota })} /></label>
        </div>
        <div className="row" style={{ gap: 16 }}>
          <label className="field" title="Two records of the same watch closer than this are merged without asking">Merge duplicates within
            <NumberField style={{ width: 110 }} min={0} unit="sec" value={form.near_auto_seconds} onChange={(near_auto_seconds) => setForm({ ...form, near_auto_seconds })} /></label>
          <label className="field" title="Records closer than this are listed on the Duplicate review page">Ask about duplicates within
            <NumberField style={{ width: 110 }} min={0} unit="sec" value={form.near_review_seconds} onChange={(near_review_seconds) => setForm({ ...form, near_review_seconds })} /></label>
        </div>
        <p className="muted" style={{ margin: 0 }}>Duplicate settings take effect at the next import or rebuild.</p>
        {save.error && <ErrorBox error={save.error} />}
      </div>
    </section>
  )
}

const ACCENT_PRESETS = [
  { label: 'Green', value: '#5fe0a8' }, { label: 'Blue', value: '#5b9cf5' }, { label: 'Amber', value: '#f5a25b' },
  { label: 'Rose', value: '#f06b8f' }, { label: 'Violet', value: '#a78bfa' },
]
const BACKGROUND_PRESETS = [
  { label: 'Green', value: '#2f6f5a' }, { label: 'Neutral', value: '#5f6368' }, { label: 'Blue', value: '#3d5a80' }, { label: 'Plum', value: '#6a4c7a' },
]
const MODES: { label: string; value: Mode }[] = [{ label: 'System', value: 'system' }, { label: 'Light', value: 'light' }, { label: 'Dark', value: 'dark' }]
const RESET = { accent: null, surface: null, material: null, radius: null, outline: null }

function AppearanceCard() {
  const { state, error } = useAppearance()
  const [name, setName] = useState('')
  if (!state) return <section className="card" aria-label="Appearance"><div className="card-head"><h2>Appearance</h2></div><LoadingRows rows={3} /></section>
  const v: Effective = state.effective
  const c = state.controls
  const customized = Object.keys(state.overrides).length > 0 || c.customized
  const themeName = state.themes.find((t) => t.id === state.theme)?.name ?? state.theme
  const set = (changes: Partial<Effective>) => customize(changes)
  const setControl = (changes: Partial<Record<keyof ControlValues, number>>) => void updateAppearance({ controls: changes })
  const moreContrast = state.contrast === 'more'
  return (
    <section className="card" aria-label="Appearance">
      <div className="card-head"><h2>Appearance</h2></div>
      <div className="stack">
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
          <label className="field-label" htmlFor="ap-contrast">Increase contrast</label>
          <input id="ap-contrast" type="checkbox" role="switch" className="switch" checked={moreContrast}
            onChange={(e) => void updateAppearance({ contrast: e.target.checked ? 'more' : 'standard' })} />
        </div>
        <div className="field-row">
          <label className="field-label" htmlFor="ap-glass">Transparency effects</label>
          <input id="ap-glass" type="checkbox" role="switch" className="switch" checked={v.material === 'glass' && state.transparency_available}
            disabled={!state.transparency_available} onChange={(e) => set({ material: e.target.checked ? 'glass' : 'solid' })} />
          {!state.transparency_available && <span className="muted">Turned off in Windows settings</span>}
        </div>

        <h3 className="subhead">Colors</h3>
        <div className="field-row">
          <span className="field-label" id="ap-accent">Accent color</span>
          <div className="swatches" role="group" aria-labelledby="ap-accent">
            {ACCENT_PRESETS.map((x) => (
              <ColorSwatch key={x.value} label={x.label} color={x.value} selected={v.accent === x.value} onSelect={() => set({ accent: x.value })} />
            ))}
            <SavedColorMenu label="Custom accent color" selection={ACCENT_PRESETS.some((x) => x.value === v.accent) ? '' : v.accent}
              seed={v.accent} onSelect={(accent) => set({ accent })} />
          </div>
        </div>
        <div className="field-row">
          <span className="field-label" id="ap-background">Background color</span>
          <div className="swatches" role="group" aria-labelledby="ap-background">
            {BACKGROUND_PRESETS.map((x) => (
              <ColorSwatch key={x.value} label={x.label} color={x.value} selected={v.surface === x.value} onSelect={() => set({ surface: x.value })} />
            ))}
            <SavedColorMenu label="Custom background color" selection={BACKGROUND_PRESETS.some((x) => x.value === v.surface) ? '' : v.surface}
              seed={v.surface} onSelect={(surface) => set({ surface })} />
          </div>
        </div>

        <h3 className="subhead">Corner rounding</h3>
        <div className="field-row">
          <span className="field-label">Panels</span>
          <Slider aria-label="Panel corner rounding" min={0} max={20} unit="px" value={v.radius}
            onPreview={(r) => previewVars({ '--t-radius': `${r}px`, '--t-radius-lg': `${r * 1.5}px`, '--t-radius-sm': `${r * 0.625}px`, '--t-radius-xs': `${r * 0.5}px` })}
            onChange={(radius) => set({ radius })} />
        </div>
        <div className="field-row">
          <span className="field-label">Buttons and fields</span>
          <Slider aria-label="Button and field corner rounding" min={0} max={15} unit="px" value={c.corners ?? c.defaults.corners}
            onPreview={(r) => previewVars({ '--t-control-radius': `${r}px` })} onChange={(corners) => setControl({ corners })} />
        </div>

        <h3 className="subhead">Border strength</h3>
        <div className="field-row">
          <span className="field-label">Panels</span>
          <Slider aria-label="Panel border strength" min={0} max={100} unit="%" value={c.panel_border ?? c.defaults.panel_border}
            onPreview={(n) => previewVars({ '--t-outline': edgeColor(n) })} onChange={(panel_border) => setControl({ panel_border })} />
        </div>
        <div className="field-row">
          <span className="field-label">Fields</span>
          <Slider aria-label="Field border strength" min={0} max={100} unit="%" value={moreContrast ? 100 : c.field_border} disabled={moreContrast}
            onPreview={(n) => previewVars({ '--t-field-border-color': edgeColor(n) })} onChange={(field_border) => setControl({ field_border })} />
          {moreContrast && <span className="muted field-note">Set by Increase contrast</span>}
        </div>
        <div className="field-row">
          <span className="field-label">Buttons</span>
          <Slider aria-label="Button border strength" min={0} max={100} unit="%" value={c.button_border}
            onPreview={(n) => previewVars({ '--t-button-border-color': edgeColor(n) })} onChange={(button_border) => setControl({ button_border })} />
        </div>

        <h3 className="subhead">Preview</h3>
        <div className="row appearance-preview" inert>
          <button className="btn primary">Primary</button>
          <button className="btn">Secondary</button>
          <span className="chip" aria-pressed="true">Selected</span>
          <span className="badge accent">12</span>
          <input className="input" style={{ width: 96 }} defaultValue="Text" aria-label="Sample text field" />
          <select className="select" aria-label="Sample dropdown" defaultValue="a"><option value="a">Dropdown</option><option value="b">Second</option></select>
          <label className="check"><input type="checkbox" defaultChecked />Check</label>
        </div>
        <form className="row" onSubmit={(e) => { e.preventDefault(); if (name.trim()) { void saveThemeAs(name.trim()).then((saved) => { if (saved) toast(`Theme "${name.trim()}" saved`) }); setName('') } }}>
          <input className="input" value={name} maxLength={60} placeholder="New theme name" aria-label="New theme name" onChange={(e) => setName(e.target.value)} />
          <button className="btn" type="submit" disabled={!name.trim()}>Save as theme</button>
          {customized && <button className="btn ghost" type="button"
            onClick={() => void updateAppearance({ overrides: { [state.theme]: RESET }, reset_controls: true })}>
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
            <PreferencesCard settings={settings.data} />
            <section className="card" aria-label="Jobs"><div className="card-head"><h2>Jobs</h2></div><JobsPanel limit={10} /></section>
          </div>
        </div>
      )}
    </div>
  )
}
