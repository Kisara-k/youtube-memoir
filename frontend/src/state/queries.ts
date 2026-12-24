import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useMemo, useRef, useState } from 'react'
import { api } from '../api/client'
import type { Account, Job, Settings, Status } from '../api/types'
import { isHexColor } from '../theme-kit/ui/colors'
import { seriesColor } from '../lib/format'

export function useSettings() {
  return useQuery({ queryKey: ['settings'], queryFn: () => api.get<Settings>('/api/settings') })
}

/** Default series slot (1 to 8) of each account: by account id order, as before customization. */
export function defaultSlot(id: number, ids: number[]): number {
  const i = [...ids].sort((a, b) => a - b).indexOf(id)
  return (Math.max(0, i) % 8) + 1
}

/** Accounts in the chosen display order, with their chosen colors. */
export function useAccounts() {
  const q = useQuery({ queryKey: ['accounts'], queryFn: () => api.get<Account[]>('/api/accounts') })
  const settings = useSettings()
  const raw = q.data
  const order = settings.data?.account_order
  const colors = settings.data?.account_colors ?? {}
  // A stable array while neither query changes, so it can serve as a memo dependency.
  const list = useMemo(() => {
    const o = order ?? []
    const rank = (id: number) => {
      const i = o.indexOf(id)
      return i < 0 ? o.length + id : i
    }
    return [...(raw ?? [])].sort((a, b) => rank(a.id) - rank(b.id) || a.id - b.id)
  }, [raw, order])
  const ids = list.map((a) => a.id)
  const settingFor = (id: number) => {
    const color = colors[String(id)]
    if (isHexColor(color)) return color
    return typeof color === 'number' && color >= 1 && color <= 8 ? color : defaultSlot(id, ids)
  }
  const colorFor = (id: number) => {
    const color = settingFor(id)
    return typeof color === 'number' ? seriesColor(color - 1)
      : `oklch(from ${color} clamp(var(--app-series-lightness-min), l, var(--app-series-lightness-max)) c h)`
  }
  const labelFor = (id: number) => list.find((a) => a.id === id)?.label ?? `Account ${id}`
  /** Sort key for showing several accounts in the chosen order. */
  const positionOf = (id: number) => {
    const i = list.findIndex((a) => a.id === id)
    return i < 0 ? list.length + id : i
  }
  return { ...q, accounts: list, colorFor, settingFor, labelFor, positionOf }
}

/**
 * placeholderData for a detail query keyed [name, id, ...]: keeps showing the same item while its
 * filters change (no collapse to a loading state), but never shows another item's data.
 */
export function keepSameItem<T>(prev: T | undefined, prevQuery: { queryKey: readonly unknown[] } | undefined, key: readonly unknown[]): T | undefined {
  return prevQuery && prevQuery.queryKey[0] === key[0] && prevQuery.queryKey[1] === key[1] ? prev : undefined
}

export function useStatus() {
  return useQuery({ queryKey: ['status'], queryFn: () => api.get<Status>('/api/status'), refetchInterval: 15000 })
}

/** Jobs, polled while any is active. Refreshes data queries when a job finishes. */
export function useJobs() {
  const qc = useQueryClient()
  const q = useQuery({
    queryKey: ['jobs'],
    queryFn: () => api.get<Job[]>('/api/jobs'),
    refetchInterval: (query) => (query.state.data?.some((j) => j.state === 'running' || j.state === 'queued') ? 1000 : 10000),
  })
  const seen = useRef<Set<number> | null>(null)
  useEffect(() => {
    const jobs = q.data
    if (!jobs) return
    const finished = jobs.filter((j) => j.state !== 'running' && j.state !== 'queued').map((j) => j.id)
    if (seen.current && finished.some((id) => !seen.current!.has(id))) {
      qc.invalidateQueries({ predicate: (query) => query.queryKey[0] !== 'jobs' })
    }
    seen.current = new Set(finished)
  }, [q.data, qc])
  return q
}

export function useDebounced<T>(value: T, ms = 300): T {
  const [v, setV] = useState(value)
  useEffect(() => {
    const t = setTimeout(() => setV(value), ms)
    return () => clearTimeout(t)
  }, [value, ms])
  return v
}
