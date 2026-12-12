/* theme-kit 1.0.0 (C:\Dev\Agentic\Tooling\ui-theming\theme-kit). Vendored: change the canonical copy,
   then copy it into each app. Do not edit a vendored copy. No dependencies. */

export const THEME_KIT_VERSION = '1.0.0'
export const SCHEMA_VERSION = 1

export type ThemeMode = 'system' | 'light' | 'dark'
export type Material = 'glass' | 'solid'
export type BorderStrength = 'none' | 'subtle' | 'strong'
export type Hex = `#${string}`

/** Theme contract v1 (theme.schema.json). Every field has a default, so partial files stay valid. */
export interface Theme {
  schemaVersion: 1
  name?: string
  mode: ThemeMode
  accent: Hex
  surface: Hex
  material: Material
  radius: number
  border: BorderStrength
}

export const DEFAULT_THEME: Theme = {
  schemaVersion: 1,
  mode: 'system',
  accent: '#5fe0a8',
  surface: '#2f6f5a',
  material: 'glass',
  radius: 8,
  border: 'subtle',
}

/** Seed presets shared by every app, so the same theme file looks the same everywhere. */
export const ACCENT_PRESETS: { label: string; value: Hex }[] = [
  { label: 'Mint', value: '#5fe0a8' },
  { label: 'Tempo', value: '#6f9fb4' },
  { label: 'Indigo', value: '#8b8ff8' },
  { label: 'Blue', value: '#7aa7f5' },
  { label: 'Teal', value: '#4fd1c0' },
  { label: 'Orange', value: '#f59a5b' },
  { label: 'Rose', value: '#f47c9b' },
  { label: 'Violet', value: '#b794f6' },
  { label: 'Slate', value: '#aab4c3' },
]
export const SURFACE_PRESETS: { label: string; value: Hex }[] = [
  { label: 'Green', value: '#2f6f5a' },
  { label: 'Neutral', value: '#6b6b6b' },
  { label: 'Cool', value: '#3d5a80' },
  { label: 'Warm', value: '#7a5c3d' },
]
export const RADIUS_PRESETS: { label: string; value: number }[] = [
  { label: 'Sharp', value: 2 },
  { label: 'Small', value: 5 },
  { label: 'Medium', value: 8 },
  { label: 'Round', value: 12 },
]

export function isHex(value: unknown): value is Hex {
  return typeof value === 'string' && /^#[\da-f]{6}$/i.test(value)
}

const pick = <T extends string>(value: unknown, allowed: readonly T[], fallback: T): T =>
  allowed.includes(value as T) ? (value as T) : fallback

/**
 * Validate and migrate any parsed JSON into a complete v1 theme. Unknown fields are dropped and
 * invalid ones fall back to defaults, so a damaged or older file never breaks an app.
 */
export function parseTheme(input: unknown, base: Theme = DEFAULT_THEME): Theme {
  const raw = (input && typeof input === 'object' ? input : {}) as Record<string, unknown>
  const radius = typeof raw.radius === 'number' && Number.isFinite(raw.radius) ? Math.round(Math.min(20, Math.max(0, raw.radius))) : base.radius
  const theme: Theme = {
    schemaVersion: 1,
    mode: pick(raw.mode, ['system', 'light', 'dark'] as const, base.mode),
    accent: isHex(raw.accent) ? (raw.accent.toLowerCase() as Hex) : base.accent,
    surface: isHex(raw.surface) ? (raw.surface.toLowerCase() as Hex) : base.surface,
    material: pick(raw.material, ['glass', 'solid'] as const, base.material),
    radius,
    border: pick(raw.border, ['none', 'subtle', 'strong'] as const, base.border),
  }
  if (typeof raw.name === 'string' && raw.name.trim()) theme.name = raw.name.trim().slice(0, 80)
  return theme
}

export function resolveMode(mode: ThemeMode, prefersDark: boolean | undefined): 'light' | 'dark' {
  if (mode === 'system') return prefersDark === false ? 'light' : 'dark'
  return mode
}

/** Write a theme's inputs onto an element (normally <html>); theme-kit.css derives the rest. */
export function applyTheme(theme: Theme, root: HTMLElement, prefersDark?: boolean): void {
  root.dataset.theme = resolveMode(theme.mode, prefersDark)
  root.dataset.tMaterial = theme.material
  root.dataset.tBorder = theme.border
  root.style.setProperty('--t-accent-seed', theme.accent)
  root.style.setProperty('--t-surface-seed', theme.surface)
  root.style.setProperty('--t-radius', `${theme.radius}px`)
}

/**
 * The same as applyTheme, as source for an inline <script> in index.html that runs before first
 * paint. `cacheKey` is the localStorage key the app caches its effective theme under.
 */
export function prePaintScript(cacheKey: string): string {
  return `(function(){try{var t=JSON.parse(localStorage.getItem(${JSON.stringify(cacheKey)})||'null');if(!t)return;var r=document.documentElement,m=t.mode;var d=m==='dark'||(m!=='light'&&matchMedia('(prefers-color-scheme: dark)').matches);r.dataset.theme=d?'dark':'light';r.dataset.tMaterial=t.material;r.dataset.tBorder=t.border;var h=/^#[\\da-f]{6}$/i;if(h.test(t.accent))r.style.setProperty('--t-accent-seed',t.accent);if(h.test(t.surface))r.style.setProperty('--t-surface-seed',t.surface);if(typeof t.radius==='number')r.style.setProperty('--t-radius',t.radius+'px')}catch(e){}})();`
}
