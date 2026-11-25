import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import { api } from '../api/client'
import type { Account, Job, Status } from '../api/types'
import { seriesColor } from '../lib/format'

export function useAccounts() {
  const q = useQuery({ queryKey: ['accounts'], queryFn: () => api.get<Account[]>('/api/accounts') })
  const list = q.data ?? []
  const index = new Map(list.map((a, i) => [a.id, i]))
  const colorFor = (id: number) => seriesColor(index.get(id) ?? 0)
  const labelFor = (id: number) => list.find((a) => a.id === id)?.label ?? `Account ${id}`
  return { ...q, accounts: list, colorFor, labelFor }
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
