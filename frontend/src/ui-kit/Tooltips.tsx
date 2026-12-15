import { useEffect, useId, useLayoutEffect, useRef, useState, type CSSProperties } from 'react'
import { createPortal } from 'react-dom'

const triggerSelector = '[data-tooltip], [title]'
const delay = 350
const hideDelay = 120
const gap = 8

type Target = { anchor: Element; text: string }
type Placement = { left: number; top: number; arrow: number; below: boolean }

/** Give built-in titles and explicit data-tooltip triggers one themed, delegated tooltip. */
export function Tooltips() {
  const id = useId()
  const [target, setTarget] = useState<Target | null>(null)
  const [placement, setPlacement] = useState<Placement | null>(null)
  const tooltip = useRef<HTMLDivElement>(null)

  useEffect(() => {
    let hovered: Element | null = null
    let focused: Element | null = null
    let pending: Element | null = null
    let dismissed: Element | null = null
    let suppressedTitle: string | null = null
    let timer = 0
    let closeTimer = 0

    const removeDescription = (anchor: Element) => {
      const ids = (anchor.getAttribute('aria-describedby') ?? '').split(/\s+/).filter((value) => value && value !== id)
      if (ids.length) anchor.setAttribute('aria-describedby', ids.join(' '))
      else anchor.removeAttribute('aria-describedby')
    }

    const show = (anchor: Element | null) => {
      window.clearTimeout(closeTimer)
      if (anchor === pending) return
      window.clearTimeout(timer)
      if (pending) {
        removeDescription(pending)
        if (suppressedTitle !== null && !pending.hasAttribute('title')) pending.setAttribute('title', suppressedTitle)
      }
      pending = anchor
      suppressedTitle = null
      setTarget(null)
      setPlacement(null)
      if (!anchor || anchor === dismissed) return

      const content = anchor.getAttribute('data-tooltip') ?? anchor.getAttribute('title')
      if (!content?.trim()) return
      suppressedTitle = anchor.getAttribute('title')
      anchor.removeAttribute('title')
      timer = window.setTimeout(() => {
        if (!anchor.isConnected) return
        const ids = anchor.getAttribute('aria-describedby')
        anchor.setAttribute('aria-describedby', ids ? `${ids} ${id}` : id)
        setTarget({ anchor, text: content })
      }, focused === anchor ? 0 : delay)
    }

    const findTrigger = (node: EventTarget | null) => {
      if (!(node instanceof Element)) return null
      // A native title is suppressed while active. Keep its trigger discoverable during that time.
      if (pending?.contains(node)) return pending
      if (tooltip.current?.contains(node)) return pending
      return node.closest(triggerSelector)
    }

    const onPointerOver = (event: PointerEvent) => {
      if (event.pointerType === 'touch') return
      const next = findTrigger(event.target)
      if (next === hovered) return
      hovered = next
      show(hovered ?? focused)
    }
    const onPointerOut = (event: PointerEvent) => {
      if (event.pointerType === 'touch') return
      const next = findTrigger(event.relatedTarget)
      if (next === hovered) return
      if (hovered === dismissed && focused !== dismissed) dismissed = null
      hovered = next
      if (hovered || focused) show(hovered ?? focused)
      else if (tooltip.current) closeTimer = window.setTimeout(() => show(null), hideDelay)
      else show(null)
    }
    const onFocusIn = (event: FocusEvent) => {
      // Only keyboard focus shows a tooltip. A click also focuses a button, and that focus would
      // otherwise hold the tooltip open after the pointer has left, until something else is clicked.
      const keyboard = event.target instanceof Element && event.target.matches(':focus-visible')
      focused = keyboard ? findTrigger(event.target) : null
      show(focused ?? hovered)
    }
    const dismiss = () => {
      if (!pending) return
      dismissed = pending
      window.clearTimeout(timer)
      removeDescription(pending)
      setTarget(null)
      setPlacement(null)
    }
    // Pressing a control answers the question its tooltip was answering: hide it until the pointer
    // leaves and comes back.
    const onPointerDown = () => dismiss()
    const onFocusOut = () => {
      if (focused === dismissed && hovered !== dismissed) dismissed = null
      focused = null
      show(hovered)
    }
    const onEscape = (event: KeyboardEvent) => {
      if (event.key === 'Escape') dismiss()
    }
    const onBlur = () => {
      hovered = null
      focused = null
      dismissed = null
      show(null)
    }

    document.addEventListener('pointerover', onPointerOver)
    document.addEventListener('pointerout', onPointerOut)
    document.addEventListener('focusin', onFocusIn)
    document.addEventListener('pointerdown', onPointerDown, true)
    document.addEventListener('focusout', onFocusOut)
    document.addEventListener('keydown', onEscape, true)
    window.addEventListener('blur', onBlur)
    return () => {
      document.removeEventListener('pointerover', onPointerOver)
      document.removeEventListener('pointerout', onPointerOut)
      document.removeEventListener('focusin', onFocusIn)
      document.removeEventListener('pointerdown', onPointerDown, true)
      document.removeEventListener('focusout', onFocusOut)
      document.removeEventListener('keydown', onEscape, true)
      window.removeEventListener('blur', onBlur)
      window.clearTimeout(timer)
      window.clearTimeout(closeTimer)
      if (pending) {
        removeDescription(pending)
        if (suppressedTitle !== null && !pending.hasAttribute('title')) pending.setAttribute('title', suppressedTitle)
      }
    }
  }, [id])

  useLayoutEffect(() => {
    if (!target || !tooltip.current) return
    const element = tooltip.current
    const update = () => {
      if (!target.anchor.isConnected) {
        setTarget(null)
        return
      }
      const anchor = target.anchor.getBoundingClientRect()
      const viewportWidth = document.documentElement.clientWidth
      const viewportHeight = document.documentElement.clientHeight
      if (anchor.bottom <= 0 || anchor.top >= viewportHeight || anchor.right <= 0 || anchor.left >= viewportWidth) {
        setPlacement(null)
        return
      }
      const { offsetWidth: width, offsetHeight: height } = element
      const center = anchor.left + anchor.width / 2
      const left = Math.min(Math.max(gap, center - width / 2), viewportWidth - width - gap)
      const below = anchor.bottom + height + 2 * gap <= viewportHeight
      const top = below ? anchor.bottom + gap : Math.max(gap, anchor.top - height - gap)
      const arrow = Math.max(gap, Math.min(width - gap, center - left))
      setPlacement({ left, top, arrow, below })
    }
    update()
    const observer = new ResizeObserver(update)
    observer.observe(element)
    observer.observe(target.anchor)
    window.addEventListener('resize', update)
    window.addEventListener('scroll', update, true)
    return () => {
      observer.disconnect()
      window.removeEventListener('resize', update)
      window.removeEventListener('scroll', update, true)
    }
  }, [target])

  if (!target) return null
  const color = target.anchor.getAttribute('data-tooltip-color')
  const style = { left: placement?.left, top: placement?.top, '--tooltip-arrow': `${placement?.arrow ?? 0}px`, '--tooltip-color': color ?? undefined } as CSSProperties
  return createPortal(
    <div id={id} ref={tooltip} role="tooltip" className="tooltip anchored-tooltip"
      data-below={placement?.below || undefined} data-ready={!!placement} style={style}>
      {color && <span className="tooltip-color" aria-hidden="true" />}
      {target.text}
    </div>,
    document.body,
  )
}
