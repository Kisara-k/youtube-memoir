import { useSyncExternalStore } from 'react'
import { isHexColor, type HexColor } from './colors'

/**
 * Appearance preferences: light or dark mode, accent and surface tone. They belong to this browser
 * (localStorage), are applied as data attributes on <html> and resolved by tokens.css. index.html
 * applies the saved values before first paint; keep its inline script in step with apply().
 */
export type Mode = 'system' | 'dark' | 'light'
export type Accent = 'tempo' | 'indigo' | 'blue' | 'teal' | 'green' | 'orange' | 'rose' | 'violet' | 'slate'
export type Surface = 'neutral' | 'cool' | 'warm'

export interface Appearance {
  mode: Mode
  accent: Accent | HexColor
  surface: Surface | HexColor
  palette: HexColor[]
}

/** Presets; `swatch` previews each one (the dark-mode --accent from tokens.css). */
export const ACCENTS: { value: Accent; label: string; swatch: string }[] = [
  { value: 'tempo', label: 'Tempo', swatch: '#426778' },
  { value: 'indigo', label: 'Indigo', swatch: '#5b5bf0' }, { value: 'blue', label: 'Blue', swatch: '#2f6fdf' },
  { value: 'teal', label: 'Teal', swatch: '#0b7d72' }, { value: 'green', label: 'Green', swatch: '#2a7d38' },
  { value: 'orange', label: 'Orange', swatch: '#b94f0c' }, { value: 'rose', label: 'Rose', swatch: '#d0335e' },
  { value: 'violet', label: 'Violet', swatch: '#8a4ee8' }, { value: 'slate', label: 'Slate', swatch: '#5a6676' },
]
export const SURFACES: { value: Surface; label: string }[] = [
  { value: 'neutral', label: 'Neutral' }, { value: 'cool', label: 'Cool' }, { value: 'warm', label: 'Warm' },
]
export const DEFAULT_APPEARANCE: Appearance = { mode: 'system', accent: 'tempo', surface: 'neutral', palette: [] }

const KEY = 'memoir-appearance'
const LEGACY_KEY = 'memoir-theme'

function load(): Appearance {
  try {
    const saved = JSON.parse(localStorage.getItem(KEY) || 'null') as Partial<Appearance> | null
    const legacy = localStorage.getItem(LEGACY_KEY) as Mode | null
    const a = { ...DEFAULT_APPEARANCE, ...(legacy ? { mode: legacy } : {}), ...(saved ?? {}) }
    return {
      mode: (['system', 'dark', 'light'] as Mode[]).includes(a.mode) ? a.mode : 'system',
      accent: isHexColor(a.accent) || ACCENTS.some((x) => x.value === a.accent) ? a.accent : DEFAULT_APPEARANCE.accent,
      surface: isHexColor(a.surface) || SURFACES.some((x) => x.value === a.surface) ? a.surface : DEFAULT_APPEARANCE.surface,
      palette: Array.isArray(a.palette) ? [...new Set(a.palette.filter(isHexColor).map((hex) => hex.toLowerCase() as HexColor))] : [],
    }
  } catch {
    return DEFAULT_APPEARANCE
  }
}

const media = typeof matchMedia === 'function' ? matchMedia('(prefers-color-scheme: dark)') : null
let current = load()
const listeners = new Set<() => void>()

export function resolvedTheme(a: Appearance = current): 'dark' | 'light' {
  if (a.mode === 'system') return media?.matches === false ? 'light' : 'dark'
  return a.mode
}

function apply() {
  const root = document.documentElement
  root.dataset.theme = resolvedTheme()
  for (const role of ['accent', 'surface'] as const) {
    const value = current[role]
    const custom = isHexColor(value)
    root.dataset[role] = custom ? 'custom' : value
    if (custom) root.style.setProperty(`--${role}-seed`, value)
    else root.style.removeProperty(`--${role}-seed`)
  }
}

media?.addEventListener('change', () => {
  if (current.mode !== 'system') return
  apply()
  listeners.forEach((l) => l())
})

export function setAppearance(next: Partial<Appearance>) {
  current = { ...current, ...next }
  try {
    localStorage.setItem(KEY, JSON.stringify(current))
    localStorage.removeItem(LEGACY_KEY)
  } catch { /* storage unavailable: the choice lasts for this page only */ }
  apply()
  listeners.forEach((l) => l())
}

export function rememberColor(color: HexColor) {
  if (!current.palette.includes(color)) setAppearance({ palette: [...current.palette, color] })
}

export function forgetColor(color: HexColor) {
  setAppearance({ palette: current.palette.filter((saved) => saved !== color) })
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

apply()
