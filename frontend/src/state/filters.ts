import { useCallback, useMemo, useState } from 'react'
import { useLocation, useSearchParams } from 'react-router'
import type { Filters, Platform } from '../api/types'

/** Shared insight filters, kept in the URL so views are linkable and survive reloads. */
export function useFilters(): [Filters, (next: Partial<Filters>) => void] {
  const [params, setParams] = useSearchParams()
  const filters = useMemo<Filters>(() => {
    const raw = params.get('accounts') || ''
    return {
      accounts: raw === 'none' ? [] : raw.split(',').filter(Boolean).map(Number),
      none: raw === 'none',
      start: params.get('start'),
      end: params.get('end'),
      platform: (params.get('platform') as Platform) || 'all',
      ads: params.get('ads') === 'true',
    }
  }, [params])

  const update = useCallback((next: Partial<Filters>) => {
    setParams((prev) => {
      const p = new URLSearchParams(prev)
      const merged = { ...filters, ...next }
      const set = (k: string, v: string | null) => (v ? p.set(k, v) : p.delete(k))
      set('accounts', merged.none ? 'none' : merged.accounts.length ? merged.accounts.join(',') : null)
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

export interface AccountSelection {
  /** Whether one account is selected (every account is, by default). */
  isSelected: (id: number) => boolean
  /** Every account selected: the All chip shows active. */
  all: boolean
  /** The filter change for clicking one account's chip. */
  toggle: (id: number) => Pick<Filters, 'accounts' | 'none'>
  /** The filter change for clicking All: select every account, or deselect every one when all are. */
  toggleAll: () => Pick<Filters, 'accounts' | 'none'>
}

/**
 * Account chips as a set of toggles. Every account starts selected; the URL stores only a strict
 * subset (or "none"), so "every account" stays correct when an account is added later.
 */
export function accountSelection(filters: Pick<Filters, 'accounts' | 'none'>, allIds: number[]): AccountSelection {
  const chosen = new Set(filters.none ? [] : filters.accounts.length ? filters.accounts : allIds)
  const all = allIds.every((id) => chosen.has(id))
  const result = (ids: Set<number>) => {
    const kept = allIds.filter((id) => ids.has(id))
    if (kept.length === allIds.length) return { accounts: [], none: false }
    if (!kept.length) return { accounts: [], none: true }
    return { accounts: kept, none: false }
  }
  return {
    isSelected: (id) => chosen.has(id),
    all,
    toggle: (id) => {
      const next = new Set(chosen)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return result(next)
    },
    toggleAll: () => (all ? { accounts: [], none: true } : { accounts: [], none: false }),
  }
}

/**
 * Table sort (`sort` and `dir` in the URL), changed in one URL update. Two setters called in one
 * event would lose the first change: react-router hands a functional update the params of the last
 * render, not the latest ones (react-router 7, `useSearchParams`).
 */
export function useSort(fallback: string, fallbackDesc = true): [string, boolean, (field: string, desc: boolean) => void] {
  const [params, setParams] = useSearchParams()
  const sort = params.get('sort') ?? fallback
  const dir = params.get('dir')
  const desc = dir === null ? fallbackDesc : dir !== 'asc'
  const set = useCallback((field: string, d: boolean) => {
    setParams((prev) => {
      const p = new URLSearchParams(prev)
      if (field === fallback) p.delete('sort')
      else p.set('sort', field)
      if (d === fallbackDesc) p.delete('dir')
      else p.set('dir', d ? 'desc' : 'asc')
      p.delete('page')
      return p
    }, { replace: true })
  }, [fallback, fallbackDesc, setParams])
  return [sort, desc, set]
}

/** A single URL parameter (page, q, view) with a default. Call at most one setter per event (see useSort). */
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

const sidebarPaths = new Set(['/', '/videos', '/channels', '/searches', '/playlists', '/subscriptions', '/comments', '/saved',
  '/imports', '/review', '/downloads', '/settings'])

/** Keep each sidebar view's URL in Shell memory for as long as the app is open. */
export function useSidebarSearch(): (path: string, inheritFilters?: boolean) => string {
  const { pathname, search } = useLocation()
  const sharedSearch = useFilterSearch()
  const [saved, setSaved] = useState<Partial<Record<string, string>>>({})
  if (sidebarPaths.has(pathname) && saved[pathname] !== search) {
    setSaved({ ...saved, [pathname]: search })
  }
  return (path, inheritFilters = false) => saved[path] ?? (inheritFilters ? sharedSearch : '')
}
