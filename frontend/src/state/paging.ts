import { keepPreviousData, useInfiniteQuery } from '@tanstack/react-query'
import { useEffect, useMemo, useRef } from 'react'
import { api, qs } from '../api/client'
import type { Filters, Page } from '../api/types'
import { useParam } from './filters'

type Params = Parameters<typeof qs>[1]

export function useStartingPage() {
  const [value] = useParam('page', '1')
  const page = Number(value)
  return Number.isSafeInteger(page) && page > 0 ? page : 1
}

export function usePagedRows<T>(path: string, filters: Filters, extra?: Params, pageSize = 50, initialPage = 1, enabled = true) {
  const url = `${path}${qs(filters, { ...extra, page_size: pageSize })}`
  const query = useInfiniteQuery({
    queryKey: ['paged', url, initialPage],
    queryFn: ({ pageParam, signal }) => api.get<Page<T>>(`${url}&page=${pageParam}`, signal),
    initialPageParam: initialPage,
    getNextPageParam: (last) => last.page * last.page_size < last.total ? last.page + 1 : undefined,
    placeholderData: keepPreviousData,
    enabled,
  })
  const rows = useMemo(() => query.data?.pages.flatMap((page) => page.rows), [query.data])
  return { ...query, rows, total: query.data?.pages[0]?.total, resetKey: `${url}&page=${initialPage}` }
}

export type Paging<T> = ReturnType<typeof usePagedRows<T>>

export function useScrollBox(resetKey: string, stale: boolean) {
  const box = useRef<HTMLDivElement>(null)
  useEffect(() => { if (!stale) box.current?.scrollTo({ top: 0 }) }, [resetKey, stale])
  return box
}
