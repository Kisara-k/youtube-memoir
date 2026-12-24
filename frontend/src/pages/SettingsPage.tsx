import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { KeyRound, Link2, Link2Off, MoreHorizontal } from 'lucide-react'
import { useEffect, useId, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router'
import { api } from '../api/client'
import type { Settings, Status } from '../api/types'
import { AccountsCard } from '../components/AccountsCard'
import { ColorSwatch, SavedColorMenu } from '../components/CustomColorPicker'
import { JobsPanel } from '../components/jobs'
import { PageHead } from '../components/layout'
import { ErrorBox, LoadingRows } from '../components/ui'
import {
  applyPreset, changeSettings, deletePreset, edgeColor, previewVars, renamePreset, revealPresetsFolder, savePreset, setPresetSync,
  updateAppearance, useAppearance, useReducedMotion, type AppearanceState, type ControlKey, type ControlValues, type Mode, type PresetSummary,
  type SystemSwitch, type SystemSwitches,
} from '../lib/appearance'
import { fmtBytes, fmtNumber } from '../lib/format'
import { Combobox, Select } from '../ui-kit/Combobox'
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

const ACCENT_PRESETS = [
  { label: 'Green', value: '#5fe0a8' }, { label: 'Blue', value: '#5b9cf5' }, { label: 'Amber', value: '#f5a25b' },
  { label: 'Rose', value: '#f06b8f' }, { label: 'Violet', value: '#a78bfa' },
]
const BACKGROUND_PRESETS = [
  { label: 'Green', value: '#2f6f5a' }, { label: 'Neutral', value: '#5f6368' }, { label: 'Blue', value: '#3d5a80' }, { label: 'Plum', value: '#6a4c7a' },
]
const MODES: { label: string; value: Mode }[] = [{ label: 'System', value: 'system' }, { label: 'Light', value: 'light' }, { label: 'Dark', value: 'dark' }]
const SYSTEM_SWITCH: { label: string; value: SystemSwitch }[] = [{ label: 'System', value: 'system' }, { label: 'On', value: 'on' }, { label: 'Off', value: 'off' }]
/** Rename, delete and the folder for the chosen preset, in a popover beside the preset list. */
function PresetMenu({ preset, folder }: { preset: PresetSummary | null; folder: string }) {
  const id = useId()
  const anchor = `--preset-menu-${id.replace(/[^a-zA-Z0-9]/g, '')}`
  const menu = useRef<HTMLDivElement>(null)
  const [name, setName] = useState(preset?.name ?? '')
  const [seen, setSeen] = useState(preset)
  if (preset !== seen) { setSeen(preset); setName(preset?.name ?? '') }
  const editable = preset && !preset.built_in
  const close = () => menu.current?.hidePopover()
  return (
    <>
      <button type="button" className="btn ghost icon" popoverTarget={id} style={{ anchorName: anchor }} aria-label="Preset options" title="Preset options">
        <MoreHorizontal aria-hidden="true" />
      </button>
      <div ref={menu} id={id} popover="auto" className="popover menu preset-menu" style={{ positionAnchor: anchor }}>
        {editable && <form className="row" onSubmit={(e) => {
          e.preventDefault()
          if (name.trim() && name.trim() !== preset.name) void renamePreset(preset.id, name.trim()).then((ok) => { if (ok) toast('Preset renamed') })
          close()
        }}>
          <input className="input" value={name} maxLength={60} aria-label="Preset name" onChange={(e) => setName(e.target.value)} />
          <button className="btn" type="submit" disabled={!name.trim() || name.trim() === preset.name}>Rename</button>
        </form>}
        {editable && <button type="button" className="menu-item danger" onClick={() => {
          close()
          void deletePreset(preset.id).then((ok) => { if (ok) toast(`Preset "${preset.name}" deleted`) })
        }}>Delete preset</button>}
        {preset?.built_in && <p className="muted">{preset.name} is built in, so it cannot be renamed or deleted.</p>}
        <button type="button" className="menu-item" title={folder} onClick={() => { close(); revealPresetsFolder() }}>Open presets folder</button>
      </div>
    </>
  )
}

function PresetRows({ state }: { state: AppearanceState }) {
  const preset = state.presets.find((p) => p.id === state.preset) ?? null
  return (
    <>
      <div className="field-row">
        <label className="field-label" htmlFor="ap-preset">Preset</label>
        <div className="row">
          <Select id="ap-preset" value={preset?.id ?? ''} onChange={(id) => void applyPreset(id || null, state.synced)}
            options={[{ value: '', label: 'No preset' }, ...state.presets.map((p) => ({ value: p.id, label: p.name }))]} />
          <PresetMenu preset={preset} folder={state.paths.presets} />
          {preset && (state.modified || state.controls.customized) && <span className="muted">Changed</span>}
        </div>
      </div>
      <div className="field-row">
        <label className="field-label" htmlFor="ap-sync">Sync with preset</label>
        <input id="ap-sync" type="checkbox" role="switch" className="switch" checked={state.synced} disabled={!preset}
          aria-describedby="ap-sync-note" onChange={(e) => void setPresetSync(e.target.checked)} />
        <span className="muted" id="ap-sync-note">
          {!preset ? 'Choose a preset first'
            : state.synced ? `Changes here and in ${preset.name} stay the same`
              : `${preset.name} was applied once`}
        </span>
      </div>
    </>
  )
}

/**
 * A Fields or Buttons row: the slider, then a link toggle. Linked (the default), the value follows
 * the row above and the slider only shows it; unlinking keeps the value it has and frees the slider. `above` is what the
 * row above shows, also while it is dragged, and `onDrag` tells the row below about this one.
 */
function LinkedSlider({ controls, name, label, what, follows, above, max, unit, preview, onDrag, locked }: {
  controls: AppearanceState['controls']; name: Exclude<ControlKey, 'panel_border'>; label: string; what: string; follows: string
  above: number; max: number; unit: string; preview: (value: number) => Record<string, string>; onDrag?: (value: number) => void; locked?: string
}) {
  const linked = controls[name] === null
  const value = locked && name === 'field_border' ? 100 : linked ? above : controls.effective[name]
  const save = (next: number | null) => void updateAppearance({ controls: { [name]: next } })
  const subject = label.toLowerCase()
  return (
    <div className="field-row">
      <span className="field-label">{label}</span>
      <Slider aria-label={`${label.slice(0, -1)} ${what}`} min={0} max={max} unit={unit} value={value} disabled={linked || !!locked}
        onPreview={(next) => { previewVars(preview(next)); onDrag?.(next) }} onChange={save} />
      <button type="button" className="link-toggle" aria-pressed={linked}
        aria-label={`Link ${subject} ${what} to ${follows}`}
        data-tooltip={linked ? `Linked: ${subject} use the same ${what} as ${follows}. Click to set it separately.`
          : `Not linked. Click to make ${subject} use the same ${what} as ${follows}.`}
        onClick={() => save(linked ? controls.effective[name] : null)}>
        {linked ? <Link2 aria-hidden="true" /> : <Link2Off aria-hidden="true" />}
      </button>
      {locked && <span className="muted field-note">{locked}</span>}
    </div>
  )
}

const SAMPLE_OPTIONS = ['Option 1', 'Option 2', 'Option 3'].map((label) => ({ value: label, label }))

/** Working sample controls: hover, focus, press and choose show what the settings above do. Nothing here is saved. */
function AppearancePreview() {
  const [selected, setSelected] = useState(true)
  const [option, setOption] = useState(SAMPLE_OPTIONS[0].value)
  return (
    <div className="row appearance-preview" role="group" aria-label="Preview">
      <button type="button" className="btn primary">Primary</button>
      <button type="button" className="btn">Secondary</button>
      <button type="button" className="chip" aria-pressed={selected} onClick={() => setSelected(!selected)}>Toggle</button>
      <span className="badge accent">12</span>
      <input className="input" style={{ width: 96 }} defaultValue="Text" autoComplete="off" aria-label="Sample text field" />
      <Select aria-label="Sample dropdown" value={option} onChange={setOption} options={SAMPLE_OPTIONS} />
      <label className="check"><input type="checkbox" defaultChecked />Check</label>
    </div>
  )
}

/** System, On, Off for something Windows also has a switch for. */
function SystemSwitchRow({ name, label, value, systemOff }: { name: keyof SystemSwitches; label: string; value: SystemSwitch; systemOff: boolean }) {
  return (
    <div className="field-row">
      <span className="field-label" id={`ap-${name}`}>{label}</span>
      <div className="seg" role="group" aria-labelledby={`ap-${name}`}>
        {SYSTEM_SWITCH.map((o) => (
          <button key={o.value} aria-pressed={value === o.value} onClick={() => void updateAppearance({ controls: { [name]: o.value } })}>{o.label}</button>
        ))}
      </div>
      {value === 'system' && systemOff && <span className="muted">Turned off in Windows settings</span>}
    </div>
  )
}

function AppearanceCard() {
  const { state, error } = useAppearance()
  const [name, setName] = useState('')
  const reducedMotion = useReducedMotion()
  // Values being dragged, so linked rows move along; the saved state replaces them on release.
  const [dragged, setDragged] = useState<Partial<Record<'panel_corners' | 'field_corners' | 'panel_border' | 'field_border', number>>>({})
  const [seen, setSeen] = useState(state)
  if (state !== seen) { setSeen(state); setDragged({}) }
  if (!state) return <section className="card" aria-label="Appearance"><div className="card-head"><h2>Appearance</h2></div><LoadingRows rows={3} /></section>
  const v = state.settings
  const c = state.controls
  const preset = state.presets.find((p) => p.id === state.preset) ?? null
  const canReset = (preset && state.modified) || c.customized
  const set = changeSettings
  const setControl = (changes: Partial<ControlValues>) => void updateAppearance({ controls: changes })
  const moreContrast = v.contrast === 'more'
  const drag = (changes: typeof dragged) => setDragged((d) => ({ ...d, ...changes }))
  const panelCorners = dragged.panel_corners ?? v.radius
  const fieldCorners = dragged.field_corners ?? (c.field_corners === null ? panelCorners : c.effective.field_corners)
  const panelBorder = dragged.panel_border ?? c.effective.panel_border
  const fieldBorder = dragged.field_border ?? (c.field_border === null ? panelBorder : c.effective.field_border)
  return (
    <section className="card" aria-label="Appearance">
      <div className="card-head"><h2>Appearance</h2></div>
      <div className="stack">
        <PresetRows state={state} />
        <div className="field-row">
          <span className="field-label" id="ap-mode">Mode</span>
          <div className="seg" role="group" aria-labelledby="ap-mode">
            {MODES.map((m) => <button key={m.value} aria-pressed={v.mode === m.value} onClick={() => set({ mode: m.value })}>{m.label}</button>)}
          </div>
        </div>
        <SystemSwitchRow name="animations" label="Animations" value={c.animations} systemOff={reducedMotion} />
        <SystemSwitchRow name="transparency" label="Transparency effects" value={c.transparency} systemOff={!state.transparency_available} />
        <div className="field-row">
          <label className="field-label" htmlFor="ap-contrast">Increase contrast</label>
          <input id="ap-contrast" type="checkbox" role="switch" className="switch" checked={moreContrast}
            onChange={(e) => set({ contrast: e.target.checked ? 'more' : 'standard' })} />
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
            onPreview={(r) => {
              previewVars({ '--t-radius': `${r}px`, '--t-radius-lg': `${r * 1.5}px`, '--t-radius-sm': `${r * 0.625}px`, '--t-radius-xs': `${r * 0.5}px` })
              drag({ panel_corners: r })
            }}
            onChange={(radius) => set({ radius })} />
        </div>
        <LinkedSlider controls={c} name="field_corners" label="Fields" what="corner rounding" follows="panels" max={20} unit="px"
          above={panelCorners} preview={(r) => ({ '--t-field-radius': `${r}px` })} onDrag={(field_corners) => drag({ field_corners })} />
        <LinkedSlider controls={c} name="button_corners" label="Buttons" what="corner rounding" follows="fields" max={20} unit="px"
          above={fieldCorners} preview={(r) => ({ '--t-button-radius': `${r}px` })} />

        <h3 className="subhead">Border strength</h3>
        <div className="field-row">
          <span className="field-label">Panels</span>
          <Slider aria-label="Panel border strength" min={0} max={100} unit="%" value={c.effective.panel_border}
            onPreview={(n) => { previewVars({ '--t-outline': edgeColor(n) }); drag({ panel_border: n }) }} onChange={(panel_border) => setControl({ panel_border })} />
        </div>
        <LinkedSlider controls={c} name="field_border" label="Fields" what="border strength" follows="panels" max={100} unit="%"
          above={panelBorder} preview={(n) => ({ '--t-field-border-color': edgeColor(n) })} onDrag={(field_border) => drag({ field_border })}
          locked={moreContrast ? 'Set by Increase contrast' : undefined} />
        <LinkedSlider controls={c} name="button_border" label="Buttons" what="border strength" follows="fields" max={100} unit="%"
          above={fieldBorder} preview={(n) => ({ '--t-button-border-color': edgeColor(n) })} />

        <h3 className="subhead">Preview</h3>
        <AppearancePreview />
        <form className="row" onSubmit={(e) => {
          e.preventDefault()
          const saved = name.trim()
          if (saved) { void savePreset(saved).then((ok) => { if (ok) toast(`Preset "${saved}" saved`) }); setName('') }
        }}>
          <input className="input" value={name} maxLength={60} placeholder="New preset name" aria-label="New preset name" onChange={(e) => setName(e.target.value)} />
          <button className="btn" type="submit" disabled={!name.trim()}>Save as new preset</button>
          {canReset && <button className="btn ghost" type="button" onClick={() => {
            if (preset && state.modified) void applyPreset(preset.id).then(() => updateAppearance({ reset_controls: true }))
            else void updateAppearance({ reset_controls: true })
          }}>
            {preset ? `Reset to ${preset.name}` : 'Reset corners and borders'}
          </button>}
        </form>
        {error && <ErrorBox error={error} />}
        {state.warnings.length > 0 && <ul className="theme-warnings" aria-label="Settings file problems">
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
