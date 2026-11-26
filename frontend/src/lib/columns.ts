import { useEffect, useState, type DragEvent, type KeyboardEvent, type ThHTMLAttributes } from 'react'

/**
 * User-arranged table columns: drag a header onto another, or press Alt+Left / Alt+Right on a
 * focused header. The order is kept in this browser under `memoir-columns-<table>`.
 */
export function useColumnOrder<T extends string>(table: string, defaults: readonly T[]) {
  const key = `memoir-columns-${table}`
  const [order, setOrder] = useState<T[]>(() => {
    try {
      const saved = JSON.parse(localStorage.getItem(key) || '[]') as string[]
      const known = saved.filter((id): id is T => defaults.includes(id as T))
      return [...known, ...defaults.filter((id) => !known.includes(id))]
    } catch {
      return [...defaults]
    }
  })
  const customized = order.some((id, i) => id !== defaults[i])
  useEffect(() => {
    try {
      if (customized) localStorage.setItem(key, JSON.stringify(order))
      else localStorage.removeItem(key)
    } catch { /* storage unavailable: the order lasts for this page only */ }
  }, [key, order, customized])

  const [dragging, setDragging] = useState<T | null>(null)
  const [drop, setDrop] = useState<{ id: T; after: boolean } | null>(null)

  const move = (id: T, target: T, after: boolean) => {
    if (id === target) return
    setOrder((o) => {
      const rest = o.filter((x) => x !== id)
      const at = rest.indexOf(target) + (after ? 1 : 0)
      return [...rest.slice(0, at), id, ...rest.slice(at)]
    })
  }
  const side = (e: DragEvent<HTMLElement>) => {
    const r = e.currentTarget.getBoundingClientRect()
    return e.clientX > r.left + r.width / 2
  }

  const headerProps = (id: T): ThHTMLAttributes<HTMLTableCellElement> => ({
    draggable: true,
    'aria-keyshortcuts': 'Alt+ArrowLeft Alt+ArrowRight',
    className: ['col-move', dragging === id ? 'dragging' : '', drop?.id === id ? (drop.after ? 'drop-after' : 'drop-before') : ''].join(' ').trim(),
    onDragStart: (e) => { setDragging(id); e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', id) },
    onDragOver: (e) => {
      if (!dragging || dragging === id) return
      e.preventDefault()
      const after = side(e)
      if (drop?.id !== id || drop.after !== after) setDrop({ id, after })
    },
    onDragLeave: () => setDrop((d) => (d?.id === id ? null : d)),
    onDrop: (e) => { e.preventDefault(); if (dragging) move(dragging, id, side(e)); setDrop(null); setDragging(null) },
    onDragEnd: () => { setDrop(null); setDragging(null) },
    onKeyDown: (e: KeyboardEvent<HTMLTableCellElement>) => {
      if (!e.altKey || (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight')) return
      e.preventDefault()
      const i = order.indexOf(id)
      const j = e.key === 'ArrowLeft' ? i - 1 : i + 1
      if (j < 0 || j >= order.length) return
      move(id, order[j], e.key === 'ArrowRight')
      // Keep focus on the moved header's button once it re-renders in its new place.
      const button = e.currentTarget.querySelector('button')
      requestAnimationFrame(() => button?.focus())
    },
  })

  return { order, headerProps, customized, reset: () => setOrder([...defaults]) }
}
