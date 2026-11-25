import { useCallback, useMemo } from 'react'
import { useSearchParams } from 'react-router'
import type { Filters, Platform } from '../api/types'

/** Shared insight filters, kept in the URL so views are linkable and survive reloads. */
export function useFilters(): [Filters, (next: Partial<Filters>) => void] {
  const [params, setParams] = useSearchParams()
  const filters = useMemo<Filters>(() => ({
    accounts: (params.get('accounts') || '').split(',').filter(Boolean).map(Number),
    start: params.get('start'),
    end: params.get('end'),
    platform: (params.get('platform') as Platform) || 'all',
    ads: params.get('ads') === 'true',
  }), [params])

  const update = useCallback((next: Partial<Filters>) => {
    setParams((prev) => {
      const p = new URLSearchParams(prev)
      const merged = { ...filters, ...next }
      const set = (k: string, v: string | null) => (v ? p.set(k, v) : p.delete(k))
      set('accounts', merged.accounts.length ? merged.accounts.join(',') : null)
      set('start', merged.start)
      set('end', merged.end)
      set('platform', merged.platform === 'all' ? null : merged.platform)
      set('ads', merged.ads ? 'true' : null)
      p.delete('page')
      return p
    }, { replace: true })
  }, [filters, setParams])

  return [filters, update]
}

/** A single URL parameter (page, sort, q) with a default. */
export function useParam(name: string, fallback: string): [string, (v: string | null) => void] {
  const [params, setParams] = useSearchParams()
  const value = params.get(name) ?? fallback
  const set = useCallback((v: string | null) => {
    setParams((prev) => {
      const p = new URLSearchParams(prev)
      if (v === null || v === '' || v === fallback) p.delete(name)
      else p.set(name, v)
      if (name !== 'page') p.delete('page')
      return p
    }, { replace: true })
  }, [name, fallback, setParams])
  return [value, set]
}

/** Carry the current filters into a link (so drilling into a video keeps the account selection). */
export function useFilterSearch(): string {
  const [params] = useSearchParams()
  const keep = new URLSearchParams()
  for (const k of ['accounts', 'start', 'end', 'platform', 'ads']) {
    const v = params.get(k)
    if (v) keep.set(k, v)
  }
  const s = keep.toString()
  return s ? `?${s}` : ''
}
