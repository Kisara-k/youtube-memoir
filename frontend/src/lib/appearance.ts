import { useSyncExternalStore } from 'react'
import { api } from '../api/client'
import { sseTransport, startThemeClient } from '../theme-kit/theme-client'
import { isHexColor, type HexColor } from './colors'

/**
 * Appearance through theme-kit 2 (src/theme-kit, vendored from Tooling/ui-theming; see docs/DESIGN.md).
 * The backend owns the theme files and renders /api/theme.css; this module keeps the Settings state,
 * sends changes, and previews unsaved ones. Nothing about the theme is kept in browser storage.
 */
export type Mode = 'system' | 'light' | 'dark'
export type Follow = 'shared' | 'app'
export type Material = 'glass' | 'solid'
export type Outline = 'none' | 'subtle' | 'strong'
export type Contrast = 'standard' | 'more'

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
}

export interface Appearance {
  state: ThemeState | null
  /** Unsaved changes shown as a preview. */
  draft: Partial<Effective>
  error: string | null
  palette: HexColor[]
}

const COMMIT_IDLE_MS = 400
let current: Appearance = { state: null, draft: {}, error: null, palette: [] }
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
    if (seq === requestSeq) publish({ error: err instanceof Error ? err.message : String(err) })
    client.setPreview(null)
  }
}

// Live preview: render unsaved values server-side, show them at once, commit after a pause.
let previewSeq = 0
let commitTimer: ReturnType<typeof setTimeout> | undefined
export function previewAppearance(changes: Partial<Effective>) {
  const state = current.state
  if (!state) return
  const draft = { ...current.draft, ...changes }
  publish({ draft })
  const seq = ++previewSeq
  void fetch('/api/theme/preview', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-Memoir': '1' },
    body: JSON.stringify({ overrides: { [state.theme]: draft } }),
  }).then(async (res) => { if (res.ok && seq === previewSeq) client.setPreview(await res.text()) }).catch(() => {})
  clearTimeout(commitTimer)
  commitTimer = setTimeout(() => void commitDraft(), COMMIT_IDLE_MS)
}

export async function commitDraft() {
  clearTimeout(commitTimer)
  const state = current.state
  const draft = current.draft
  if (!state || !Object.keys(draft).length) return
  previewSeq++ // ignore late previews
  publish({ draft: {} })
  await updateAppearance({ overrides: { [state.theme]: draft } })
}

/** Remove one customization of the active theme (back to the theme file's value). */
export function resetOverride(key: OverrideKey) {
  const state = current.state
  if (state) void updateAppearance({ overrides: { [state.theme]: { [key]: null } } })
}

export async function saveThemeAs(name: string) {
  await commitDraft()
  try {
    adopt(await api.post<ThemeState>('/api/theme/save-as', { name }))
    await client.refresh()
  } catch (err) {
    publish({ error: err instanceof Error ? err.message : String(err) })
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

client.onChange(() => listeners.forEach((l) => l()))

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
