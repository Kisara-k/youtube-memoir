import { useSyncExternalStore } from 'react'
import { api } from '../api/client'
import {
  ACCENT_PRESETS, applyTheme, DEFAULT_THEME, parseTheme, RADIUS_PRESETS, resolveMode, SURFACE_PRESETS,
  type Theme, type ThemeMode,
} from '../theme-kit/theme'
import { isHexColor, type HexColor } from './colors'

/**
 * Appearance through theme-kit (src/theme-kit, vendored; see docs/DESIGN.md). The backend keeps the
 * theme: this app's own (`local`) or the theme shared with other apps on this computer (`shared`).
 * localStorage holds only a pre-paint cache of the effective theme, read by index.html before the
 * first paint, and the saved color palette.
 */
export type Mode = ThemeMode
export type Source = 'local' | 'shared'
export { ACCENT_PRESETS, RADIUS_PRESETS, SURFACE_PRESETS }

interface ThemeState { source: Source; theme: Theme; local: Theme | null; shared: Theme | null; shared_path: string }

export interface Appearance extends Theme {
  source: Source
  sharedPath: string
  hasShared: boolean
  palette: HexColor[]
}

const CACHE_KEY = 'memoir-theme-cache'
const PALETTE_KEY = 'memoir-palette'
const LEGACY_KEY = 'memoir-appearance'
const POLL_MS = 15_000

function readJson(key: string): unknown {
  try { return JSON.parse(localStorage.getItem(key) || 'null') } catch { return null }
}

function initialPalette(): HexColor[] {
  const saved = readJson(PALETTE_KEY) ?? (readJson(LEGACY_KEY) as { palette?: unknown } | null)?.palette
  return Array.isArray(saved) ? [...new Set(saved.filter(isHexColor).map((hex) => hex.toLowerCase() as HexColor))] : []
}

const media = typeof matchMedia === 'function' ? matchMedia('(prefers-color-scheme: dark)') : null
let current: Appearance = {
  ...parseTheme(readJson(CACHE_KEY)), source: 'local', sharedPath: '', hasShared: false, palette: initialPalette(),
}
let state: ThemeState | null = null
let requestSeq = 0
const listeners = new Set<() => void>()

function themeOf(a: Appearance): Theme {
  return parseTheme(a)
}

function publish(next: Appearance) {
  current = next
  applyTheme(themeOf(next), document.documentElement, media?.matches)
  try { localStorage.setItem(CACHE_KEY, JSON.stringify(themeOf(next))) } catch { /* cache only */ }
  listeners.forEach((l) => l())
}

function adopt(s: ThemeState) {
  state = s
  const same = JSON.stringify(themeOf(current)) === JSON.stringify(s.theme)
  if (same && current.source === s.source && current.hasShared === !!s.shared && current.sharedPath === s.shared_path) return
  publish({ ...current, ...s.theme, source: s.source, sharedPath: s.shared_path, hasShared: !!s.shared })
}

async function save(source: Source, theme: Theme) {
  const seq = ++requestSeq
  try {
    const s = await api.put<ThemeState>('/api/theme', { source, theme })
    if (seq === requestSeq) adopt(s)
  } catch { /* keep the applied theme; the next refresh reconciles */ }
}

async function refresh() {
  const seq = requestSeq
  try {
    const s = await api.get<ThemeState>('/api/theme')
    if (seq !== requestSeq) return
    // First run after the move from browser storage: carry over the saved light or dark choice.
    const legacy = readJson(LEGACY_KEY) as { mode?: unknown } | null
    if (legacy && s.source === 'local' && !s.local) {
      try { localStorage.removeItem(LEGACY_KEY); localStorage.setItem(PALETTE_KEY, JSON.stringify(current.palette)) } catch { /* ignore */ }
      await save('local', parseTheme({ ...DEFAULT_THEME, mode: legacy.mode }))
      return
    }
    adopt(s)
  } catch { /* offline or server restarting: keep the cached theme */ }
}

export function setAppearance(patch: Partial<Theme>) {
  const theme = parseTheme({ ...themeOf(current), ...patch })
  publish({ ...current, ...theme })
  void save(current.source, theme)
}

/** Switch between this app's own theme and the shared one. Joining adopts the shared theme if any. */
export function setSource(source: Source) {
  if (source === current.source) return
  const theme = source === 'shared' ? state?.shared ?? themeOf(current) : state?.local ?? themeOf(current)
  publish({ ...current, ...theme, source })
  void save(source, theme)
}

function setPalette(palette: HexColor[]) {
  try { localStorage.setItem(PALETTE_KEY, JSON.stringify(palette)) } catch { /* this page only */ }
  current = { ...current, palette }
  listeners.forEach((l) => l())
}

export function rememberColor(color: HexColor) {
  if (!current.palette.includes(color)) setPalette([...current.palette, color])
}

export function forgetColor(color: HexColor) {
  setPalette(current.palette.filter((saved) => saved !== color))
}

export function resolvedTheme(a: Appearance = current): 'dark' | 'light' {
  return resolveMode(a.mode, media?.matches)
}

function subscribe(l: () => void) {
  listeners.add(l)
  return () => listeners.delete(l)
}

export function useAppearance(): Appearance {
  return useSyncExternalStore(subscribe, () => current)
}

/** Re-render on system light or dark changes too (for "system" mode). */
export function useResolvedTheme(): 'dark' | 'light' {
  return useSyncExternalStore(subscribe, () => resolvedTheme())
}

media?.addEventListener('change', () => {
  if (current.mode === 'system') publish(current)
})

// Follow changes other apps make to the shared theme: on return to the window, and while visible.
if (typeof window !== 'undefined') {
  window.addEventListener('focus', () => void refresh())
  document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') void refresh() })
  setInterval(() => {
    if (current.source === 'shared' && document.visibilityState === 'visible') void refresh()
  }, POLL_MS)
}

applyTheme(themeOf(current), document.documentElement, media?.matches)
void refresh()
