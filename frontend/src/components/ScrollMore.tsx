import { useEffect, useRef, type RefObject } from 'react'
import type { Paging } from '../state/paging'

export function ScrollMore({ paging, box }: { paging: Paging<unknown>; box?: RefObject<HTMLDivElement | null> }) {
  const marker = useRef<HTMLDivElement>(null)
  const { isFetching, isFetchingNextPage, isFetchNextPageError, isPlaceholderData, hasNextPage, fetchNextPage, error } = paging
  const ready = hasNextPage && !isPlaceholderData
  useEffect(() => {
    const end = marker.current
    if (!ready || isFetching || isFetchNextPageError || !end || (box && !box.current)) return
    const observer = new IntersectionObserver(([entry]) => {
      if (entry.isIntersecting) void fetchNextPage({ cancelRefetch: false })
    }, { root: box?.current ?? null, rootMargin: '0px 0px 240px 0px' })
    observer.observe(end)
    return () => observer.disconnect()
  }, [box, ready, isFetching, isFetchNextPageError, fetchNextPage])
  if (!ready) return null
  return <div className="scroll-more" ref={marker}>
    {isFetchNextPageError ? <>
      <span role="status">{error?.message || 'Could not load more rows.'}</span>
      <button className="btn small" type="button" onClick={() => void fetchNextPage()}>Retry</button>
    </> : isFetchingNextPage ? <span role="status">Loading more</span> : null}
  </div>
}
