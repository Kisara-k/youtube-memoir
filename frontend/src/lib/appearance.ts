import { useSyncExternalStore } from 'react'
import { api } from '../api/client'
import { sseTransport, startThemeClient } from '../theme-kit/theme-client'
import { isHexColor, type HexColor } from './colors'

/**
 * Appearance through theme-kit 3 (src/theme-kit, vendored from Libraries/theme-kit; see docs/DESIGN.md).
 * This app owns its appearance settings. A preset is a named set of settings that can be applied
 * here once, or kept in sync. The backend renders /api/theme.css; this module keeps the Settings
 * state and saves each change at once. Nothing about the appearance is kept in browser storage.
 */
export type Mode = 'system' | 'light' | 'dark'
export type Material = 'glass' | 'solid'
export type Outline = 'none' | 'subtle' | 'strong'
export type Contrast = 'standard' | 'more'
/** For animations and transparency: system follows Windows' "Animation effects" and "Transparency effects". */
export type SystemSwitch = 'system' | 'on' | 'off'
/**
 * Corners and borders this app adds to the kit's settings (web/controls.py). Corners are px, borders
 * a share (0 to 100) of the control border color. null is "linked": fields follow panels, buttons
 * follow fields. `effective` is what each has with the links followed.
 */
export interface ControlValues {
  field_corners: number | null; button_corners: number | null
  panel_border: number | null; field_border: number | null; button_border: number | null
}
export interface SystemSwitches { animations: SystemSwitch; transparency: SystemSwitch }
export type ControlKey = keyof ControlValues
export interface Controls extends ControlValues, SystemSwitches { effective: Record<ControlKey, number>; customized: boolean }

export interface Settings {
  mode: Mode; contrast: Contrast; accent: string; surface: string; material: Material; radius: number; outline: Outline
}
/** A preset may leave any setting out, so its colors can be missing. */
export interface PresetSummary { id: string; name: string; built_in: boolean; accent: string | null; surface: string | null }

export interface AppearanceState {
  settings: Settings
  /** The preset last applied here, or the one kept in sync. */
  preset: string | null
  synced: boolean
  /** The app's settings differ from the applied preset's. */
  modified: boolean
  presets: PresetSummary[]
  palette: HexColor[]
  controls: Controls
  /** Windows has its transparency effects on. */
  transparency_available: boolean
  warnings: string[]
  accent_moved: number
  version: string
  paths: { settings: string; presets: string }
}

export interface AppearancePatch {
  settings?: Partial<Settings>
  palette_add?: string[]; palette_remove?: string[]
  controls?: Partial<ControlValues & SystemSwitches>
  reset_controls?: boolean
}

export interface Appearance {
  state: AppearanceState | null
  error: string | null
  palette: HexColor[]
}

let current: Appearance = { state: null, error: null, palette: [] }
const listeners = new Set<() => void>()

function publish(next: Partial<Appearance>) {
  current = { ...current, ...next }
  listeners.forEach((l) => l())
}

const client = startThemeClient({
  href: '/api/theme.css',
  transport: (onVersion) => sseTransport('/api/theme/events')((version) => {
    onVersion(version)
    if (version !== current.state?.version) void refresh()
  }),
})

function adopt(state: AppearanceState) {
  publish({ state, palette: state.palette.filter(isHexColor), error: null })
}

async function refresh() {
  try {
    adopt(await api.get<AppearanceState>('/api/theme'))
  } catch { /* server restarting: the next event or focus retries */ }
}

let requestSeq = 0
/** Send one change; the answer is the new state. Returns false (and shows the error) if it failed. */
async function send(request: () => Promise<AppearanceState>) {
  const seq = ++requestSeq
  try {
    const state = await request()
    if (seq === requestSeq) adopt(state)
    await client.refresh()
    return true
  } catch (err) {
    clearPreview()
    if (seq === requestSeq) publish({ error: err instanceof Error ? err.message : String(err) })
    return false
  }
}

export const updateAppearance = (patch: AppearancePatch) => send(() => api.put<AppearanceState>('/api/theme', patch))
export const changeSettings = (settings: Partial<Settings>) => void updateAppearance({ settings })
/** Copy a preset's settings into this app's, once; null is "No preset" and changes no setting. */
export const applyPreset = (preset: string | null, sync = false) => send(() => api.post<AppearanceState>('/api/theme/preset', { preset, sync }))
export const setPresetSync = (on: boolean) => send(() => api.post<AppearanceState>('/api/theme/sync', { on }))
/** Save the current look as a new preset and select it. */
export const savePreset = (name: string) => send(() => api.post<AppearanceState>('/api/theme/presets', { name }))
export const renamePreset = (id: string, name: string) => send(() => api.patch<AppearanceState>(`/api/theme/presets/${id}`, { name }))
export const deletePreset = (id: string) => send(() => api.del<AppearanceState>(`/api/theme/presets/${id}`))

// Live look while a slider is dragged: variables set on <html> until the saved stylesheet arrives.
const previewed = new Set<string>()
export function previewVars(vars: Record<string, string>) {
  for (const [name, value] of Object.entries(vars)) {
    document.documentElement.style.setProperty(name, value)
    previewed.add(name)
  }
}
function clearPreview() {
  previewed.forEach((name) => document.documentElement.style.removeProperty(name))
  previewed.clear()
}
/** A border strength as the stylesheet writes it (web/controls.py `_edge`). */
export function edgeColor(share: number) {
  return share >= 100 ? 'var(--t-control-border)' : share <= 0 ? 'transparent' : `color-mix(in srgb, var(--t-control-border) ${share}%, transparent)`
}

export function revealPresetsFolder() {
  void api.post('/api/theme/reveal').catch(() => {})
}

export function rememberColor(color: HexColor) {
  if (!current.palette.includes(color)) {
    publish({ palette: [...current.palette, color] })
    void updateAppearance({ palette_add: [color] })
  }
}

export function forgetColor(color: HexColor) {
  publish({ palette: current.palette.filter((saved) => saved !== color) })
  void updateAppearance({ palette_remove: [color] })
}

function subscribe(l: () => void) {
  listeners.add(l)
  return () => listeners.delete(l)
}

export function useAppearance(): Appearance {
  return useSyncExternalStore(subscribe, () => current)
}

client.onChange(() => { clearPreview(); listeners.forEach((l) => l()) })

/** The mode the page shows now (follows the system when the mode is "system"). */
export function useResolvedTheme(): 'dark' | 'light' {
  return useSyncExternalStore(subscribe, () => client.mode())
}

const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)')
/** The system asks for no animations. */
export function useReducedMotion(): boolean {
  return useSyncExternalStore((l) => {
    reducedMotion.addEventListener('change', l)
    return () => reducedMotion.removeEventListener('change', l)
  }, () => reducedMotion.matches)
}

// One-time move from theme-kit 1.0.0 browser storage: saved colors go to the appearance file.
function migrateBrowserStorage() {
  try {
    const saved = JSON.parse(localStorage.getItem('memoir-palette') || 'null')
    if (Array.isArray(saved) && saved.some(isHexColor)) void updateAppearance({ palette_add: saved.filter(isHexColor) })
    for (const key of ['memoir-palette', 'memoir-theme-cache', 'memoir-appearance']) localStorage.removeItem(key)
  } catch { /* storage unavailable */ }
}

migrateBrowserStorage()
void refresh()
