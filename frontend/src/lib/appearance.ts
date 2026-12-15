import { useSyncExternalStore } from 'react'
import { api } from '../api/client'
import { sseTransport, startThemeClient } from '../theme-kit/theme-client'
import { isHexColor, type HexColor } from './colors'

/**
 * Appearance through theme-kit 2 (src/theme-kit, vendored from Libraries/theme-kit; see docs/DESIGN.md).
 * The backend owns the theme files and renders /api/theme.css; this module keeps the Settings state
 * and saves each change at once. Nothing about the theme is kept in browser storage.
 */
export type Mode = 'system' | 'light' | 'dark'
export type Follow = 'shared' | 'app'
export type Material = 'glass' | 'solid'
export type Outline = 'none' | 'subtle' | 'strong'
export type Contrast = 'standard' | 'more'
/**
 * Corners and borders this app adds to the theme (web/controls.py). `corners` is the control radius
 * in px, the borders are a share (0 to 100) of the control border color. null follows the theme,
 * and `defaults` says what that currently is.
 */
export interface ControlValues { corners: number | null; panel_border: number | null; field_border: number; button_border: number }
export interface Controls extends ControlValues { defaults: { corners: number; panel_border: number }; customized: boolean }

export interface ThemeSummary {
  id: string; name: string; description: string; source: 'bundled' | 'user'; accent: string; surface: string; material: Material
}
export interface Effective { accent: string; surface: string; material: Material; radius: number; outline: Outline }
export type OverrideKey = keyof Effective

export interface ThemeState {
  follow: Follow
  theme: string
  mode: Mode
  contrast: Contrast
  palette: HexColor[]
  overrides: Partial<Effective>
  effective: Effective
  controls: Controls
  transparency_available: boolean
  themes: ThemeSummary[]
  warnings: string[]
  accent_moved: number
  version: string
  paths: { active: string; themes: string; app: string; shared: string }
}

export interface ThemePatch {
  follow?: Follow; theme?: string; mode?: Mode; contrast?: Contrast
  palette_add?: string[]; palette_remove?: string[]
  overrides?: Record<string, Partial<Record<OverrideKey, string | number | null>>>
  controls?: Partial<Record<keyof ControlValues, number>>
  reset_controls?: boolean
}

export interface Appearance {
  state: ThemeState | null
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

function adopt(state: ThemeState) {
  publish({ state, palette: state.palette.filter(isHexColor), error: null })
}

async function refresh() {
  try {
    adopt(await api.get<ThemeState>('/api/theme'))
  } catch { /* server restarting: the next event or focus retries */ }
}

let requestSeq = 0
export async function updateAppearance(patch: ThemePatch) {
  const seq = ++requestSeq
  try {
    const state = await api.put<ThemeState>('/api/theme', patch)
    if (seq === requestSeq) adopt(state)
    await client.refresh()
  } catch (err) {
    clearPreview()
    if (seq === requestSeq) publish({ error: err instanceof Error ? err.message : String(err) })
  }
}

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

/** Change customizations of the active theme; saved at once as overrides (null removes one). */
export function customize(changes: Partial<Record<OverrideKey, string | number | null>>) {
  const state = current.state
  if (state) void updateAppearance({ overrides: { [state.theme]: changes } })
}

export async function saveThemeAs(name: string) {
  try {
    adopt(await api.post<ThemeState>('/api/theme/save-as', { name }))
    await client.refresh()
    return true
  } catch (err) {
    publish({ error: err instanceof Error ? err.message : String(err) })
    return false
  }
}

export function revealThemesFolder() {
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
