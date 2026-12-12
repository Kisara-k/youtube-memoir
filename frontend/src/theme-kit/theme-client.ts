/**
 * theme-kit browser client (DESIGN D11, D12). Framework-free; copy into the app with prepaint.html.
 *
 * - The stylesheet link (id "theme-kit-css") is server-rendered CSS; this client swaps it to a new
 *   version only after the new one has loaded, so there is no flash.
 * - `data-theme` on <html> mirrors the CSS `--t-mode` for app tokens and JS that key on it.
 * - Transports are pluggable: `sseTransport` for an HTTP backend, a Tauri `listen` wrapper later.
 */

export type Unsubscribe = () => void;
export type Transport = (onVersion: (version: string) => void) => Unsubscribe;

export interface ThemeClient {
  /** Check for a new version now (after a save, on focus). */
  refresh(): Promise<void>;
  /** The resolved mode currently shown. */
  mode(): 'light' | 'dark';
  /** Called after each applied change (new version, system mode change). */
  onChange(listener: () => void): Unsubscribe;
  stop(): void;
}

const LINK_ID = 'theme-kit-css';

/** Copy the stylesheet's `--t-mode` into `data-theme`. */
export function syncMode(): 'light' | 'dark' {
  const root = document.documentElement;
  const mode = getComputedStyle(root).getPropertyValue('--t-mode').trim() === 'light' ? 'light' : 'dark';
  if (root.dataset.theme !== mode) root.dataset.theme = mode;
  return mode;
}

export function startThemeClient(options: { href: string; transport?: Transport }): ThemeClient {
  const listeners = new Set<() => void>();
  let version: string | null = null;
  let swapping = 0;

  const changed = () => {
    syncMode();
    listeners.forEach((l) => l());
  };

  const swap = (next: string) => {
    if (next === version) return;
    version = next;
    const token = ++swapping;
    const old = document.getElementById(LINK_ID) as HTMLLinkElement | null;
    const link = document.createElement('link');
    link.rel = 'stylesheet';
    link.href = `${options.href}?v=${encodeURIComponent(next)}`;
    link.onload = () => {
      if (token !== swapping) {
        link.remove();
        return;
      }
      old?.remove();
      link.id = LINK_ID;
      changed();
    };
    link.onerror = () => link.remove();
    (old ?? document.head.lastChild)?.after(link);
  };

  const refresh = async () => {
    try {
      const res = await fetch(options.href, { cache: 'no-cache' });
      const etag = res.headers.get('ETag')?.replace(/"/g, '');
      if (res.ok && etag) {
        if (version === null) version = etag; // first check: what the page loaded with
        else swap(etag);
      }
    } catch {
      // offline or server restarting: the next event or focus will retry
    }
  };

  const queries = ['(prefers-color-scheme: dark)', '(prefers-contrast: more)', '(prefers-reduced-transparency: reduce)', '(forced-colors: active)'].map(
    (q) => window.matchMedia(q),
  );
  queries.forEach((q) => q.addEventListener('change', changed));
  const onFocus = () => void refresh();
  window.addEventListener('focus', onFocus);
  const unsubscribe = options.transport?.((v) => (version === null ? (version = v) : swap(v)));
  void refresh();
  syncMode();

  return {
    refresh,
    mode: syncMode,
    onChange(listener) {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    stop() {
      queries.forEach((q) => q.removeEventListener('change', changed));
      window.removeEventListener('focus', onFocus);
      unsubscribe?.();
    },
  };
}

/** Server-sent events; closed while the tab is hidden, reopened (and so re-sent the current version) when shown. */
export function sseTransport(url: string): Transport {
  return (onVersion) => {
    let source: EventSource | null = null;
    const open = () => {
      if (source || document.visibilityState === 'hidden') return;
      source = new EventSource(url);
      source.addEventListener('version', (e) => onVersion((e as MessageEvent<string>).data));
    };
    const close = () => {
      source?.close();
      source = null;
    };
    const onVisibility = () => (document.visibilityState === 'hidden' ? close() : open());
    document.addEventListener('visibilitychange', onVisibility);
    open();
    return () => {
      document.removeEventListener('visibilitychange', onVisibility);
      close();
    };
  };
}
