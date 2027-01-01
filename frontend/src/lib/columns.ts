import { createElement, useEffect, useLayoutEffect, useRef, useState, type DragEvent, type KeyboardEvent, type PointerEvent, type ReactNode, type TableHTMLAttributes, type ThHTMLAttributes } from 'react'

const MIN_WIDTH = 56
const KEY_STEP = 16

function load<V>(key: string, fallback: V): V {
  try {
    const raw = localStorage.getItem(key)
    return raw ? (JSON.parse(raw) as V) : fallback
  } catch {
    return fallback
  }
}

function save(key: string, value: unknown, keep: boolean) {
  try {
    if (keep) localStorage.setItem(key, JSON.stringify(value))
    else localStorage.removeItem(key)
  } catch { /* storage unavailable: the layout lasts for this page only */ }
}

/**
 * User-arranged table columns, kept in this browser.
 * - Order (`memoir-columns-<table>`): drag a header onto another, or Alt+Left / Alt+Right on a
 *   focused header.
 * - Widths (`memoir-colwidths-<table>`): drag a header boundary, or use Alt+Shift+Left / Right.
 *   The boundary transfers space between adjacent columns. Saved pixel widths are projected
 *   onto the available width, including older layouts that could overflow.
 */
export function useColumnLayout<T extends string>(table: string, defaults: readonly T[]) {
  const orderKey = `memoir-columns-${table}`
  const widthKey = `memoir-colwidths-${table}`
  const [order, setOrder] = useState<T[]>(() => {
    const saved = load<string[]>(orderKey, [])
    const known = Array.isArray(saved) ? [...new Set(saved.filter((id): id is T => defaults.includes(id as T)))] : []
    return [...known, ...defaults.filter((id) => !known.includes(id))]
  })
  const [widths, setWidths] = useState<Partial<Record<T, number>> | null>(() => {
    const saved = load<Record<string, unknown> | null>(widthKey, null)
    if (!saved || typeof saved !== 'object') return null
    const out: Partial<Record<T, number>> = {}
    for (const id of defaults) {
      const w = saved[id]
      if (typeof w === 'number' && Number.isFinite(w)) out[id] = Math.min(Number.MAX_SAFE_INTEGER, Math.max(0, w))
    }
    return Object.keys(out).length ? out : null
  })
  const reordered = order.some((id, i) => id !== defaults[i])
  useEffect(() => save(orderKey, order, reordered), [orderKey, order, reordered])
  useEffect(() => save(widthKey, widths, widths !== null), [widthKey, widths])

  const customized = reordered || widths !== null
  const latest = useRef(customized)
  useEffect(() => { latest.current = customized }, [customized])

  const [tableNode, setTableNode] = useState<HTMLTableElement | null>(null)
  const [available, setAvailable] = useState(0)
  useLayoutEffect(() => {
    if (!tableNode) return
    const measure = () => setAvailable(tableNode.getBoundingClientRect().width)
    measure()
    const observer = new ResizeObserver(measure)
    observer.observe(tableNode)
    return () => observer.disconnect()
  }, [tableNode])

  const [dragging, setDragging] = useState<T | null>(null)
  const [drop, setDrop] = useState<{ id: T; after: boolean } | null>(null)
  const [resizing, setResizing] = useState<T | null>(null)
  const resize = useRef<{ id: T; startX: number; base: Partial<Record<T, number>> } | null>(null)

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

  /** Use rendered widths so a boundary tracks the pointer after the viewport changes. */
  const current = (row: Element | null): Partial<Record<T, number>> => {
    const out: Partial<Record<T, number>> = {}
    row?.querySelectorAll<HTMLElement>('th[data-col]').forEach((th) => {
      out[th.dataset.col as T] = th.getBoundingClientRect().width
    })
    return out
  }
  const isLast = (id: T) => id === order.at(-1)
  const resizeBy = (base: Partial<Record<T, number>>, id: T, delta: number) => {
    const neighbor = order[order.indexOf(id) + (isLast(id) ? -1 : 1)]
    const start = base[id]
    const adjacent = base[neighbor]
    if (start === undefined || adjacent === undefined) return
    const total = start + adjacent
    const min = Math.min(MIN_WIDTH, total / 2, start, adjacent)
    const next = Math.min(total - min, Math.max(min, start + delta))
    if (next !== start || widths) setWidths({ ...base, [id]: next, [neighbor]: total - next })
  }

  // Give each column a floor, then distribute the remaining room by the saved widths.
  const floor = Math.min(MIN_WIDTH, available / order.length)
  const weight = (id: T) => Math.max(0, (widths?.[id] ?? 120) - MIN_WIDTH)
  const weightTotal = order.reduce((sum, id) => sum + weight(id), 0)
  const fittedWidth = (id: T) => {
    const fraction = weightTotal ? weight(id) / weightTotal : 1 / order.length
    return `${(available ? (floor + (available - order.length * floor) * fraction) / available : fraction) * 100}%`
  }

  const headerProps = (id: T): ThHTMLAttributes<HTMLTableCellElement> & { 'data-col': string } => ({
    'data-col': id,
    draggable: resizing === null,
    'aria-keyshortcuts': 'Alt+ArrowLeft Alt+ArrowRight Alt+Shift+ArrowLeft Alt+Shift+ArrowRight',
    style: widths ? { width: fittedWidth(id) } : undefined,
    className: ['col-move', dragging === id ? 'dragging' : '', drop?.id === id ? (drop.after ? 'drop-after' : 'drop-before') : ''].join(' ').trim(),
    onDragStart: (e) => {
      if (resize.current) { e.preventDefault(); return }
      setDragging(id); e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', id)
    },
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
      if (e.shiftKey) {
        const base = current(e.currentTarget.parentElement)
        resizeBy(base, id, e.key === 'ArrowRight' ? KEY_STEP : -KEY_STEP)
        return
      }
      const i = order.indexOf(id)
      const j = e.key === 'ArrowLeft' ? i - 1 : i + 1
      if (j < 0 || j >= order.length) return
      move(id, order[j], e.key === 'ArrowRight')
      // Keep focus on the moved header's button once it re-renders in its new place.
      const control = e.currentTarget.querySelector('button') ?? e.currentTarget
      requestAnimationFrame(() => control.focus({ preventScroll: true }))
    },
  })

  /** The last column resizes from its left edge so the outer table boundary stays fixed. */
  const resizer = (id: T): ReactNode => createElement('span', {
    className: ['col-resize', isLast(id) ? 'start' : '', resizing === id ? 'active' : ''].join(' ').trim(),
    'aria-hidden': true,
    onPointerDown: (e: PointerEvent<HTMLSpanElement>) => {
      if (e.button !== 0) return
      e.preventDefault()
      e.stopPropagation()
      const th = e.currentTarget.parentElement
      resize.current = { id, startX: e.clientX, base: current(th?.parentElement ?? null) }
      e.currentTarget.setPointerCapture(e.pointerId)
      setResizing(id)
    },
    onPointerMove: (e: PointerEvent<HTMLSpanElement>) => {
      const r = resize.current
      if (!r) return
      resizeBy(r.base, r.id, (e.clientX - r.startX) * (isLast(r.id) ? -1 : 1))
    },
    onPointerUp: () => { resize.current = null; setResizing(null) },
    onPointerCancel: () => { resize.current = null; setResizing(null) },
    // A click on the handle must not reach the sort button underneath.
    onClick: (e: { stopPropagation: () => void }) => e.stopPropagation(),
  })

  const tableProps = (className: string): TableHTMLAttributes<HTMLTableElement> => ({
    className: resizing ? `${className} resizing` : className,
  })

  return {
    order,
    tableRef: setTableNode,
    headerProps,
    resizer,
    tableProps,
    customized,
    /** Returns what takes the reset back. */
    reset: () => {
      setOrder([...defaults])
      setWidths(null)
      return () => {
        if (latest.current) throw new Error('The columns have changed since, so the reset was not undone.')
        setOrder(order)
        setWidths(widths)
      }
    },
  }
}
