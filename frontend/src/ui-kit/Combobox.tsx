import { ChevronDown } from 'lucide-react'
import { useEffect, useId, useRef, useState, type CSSProperties } from 'react'

export interface ComboboxOption { value: string; label: string }

const fold = (text: string) => text.toLowerCase().replace(/[\s_/,.-]+/g, ' ').trim()

/**
 * Searchable dropdown (ui-kit README, "Searchable dropdown"): for a list too long to scroll, where
 * `<select class="select">` would make people hunt. Type to filter, Up/Down to move, Enter to
 * choose, Escape to close. The field shows the chosen option; the text typed is only a search.
 */
export function Combobox({ value, onChange, options, id, className = '', style, disabled, 'aria-label': label, 'aria-labelledby': labelledBy }: {
  value: string; onChange: (value: string) => void; options: ComboboxOption[]
  id?: string; className?: string; style?: CSSProperties; disabled?: boolean; 'aria-label'?: string; 'aria-labelledby'?: string
}) {
  const uid = useId().replace(/[^\w-]/g, '')
  const anchor = `--combobox-${uid}`
  const listId = `combobox-${uid}`
  const input = useRef<HTMLInputElement>(null)
  const list = useRef<HTMLDivElement>(null)
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState('')
  const [active, setActive] = useState(0)

  const selected = options.find((option) => option.value === value)
  const words = fold(query).split(' ').filter(Boolean)
  const shown = words.length ? options.filter((option) => { const text = fold(option.label); return words.every((word) => text.includes(word)) }) : options
  const current = Math.min(active, shown.length - 1)

  useEffect(() => {
    const element = list.current
    if (!element) return
    if (open && !element.matches(':popover-open')) element.showPopover()
    if (!open && element.matches(':popover-open')) element.hidePopover()
  }, [open])
  useEffect(() => {
    if (open) list.current?.querySelector('[data-active]')?.scrollIntoView({ block: 'nearest' })
  }, [open, current, query])

  const show = () => {
    if (open) return
    setQuery('')
    setActive(Math.max(0, options.findIndex((option) => option.value === value)))
    setOpen(true)
  }
  const close = () => { setOpen(false); setQuery('') }
  const choose = (option: ComboboxOption | undefined) => {
    close()
    if (option && option.value !== value) onChange(option.value)
  }
  const move = (to: number) => setActive(Math.max(0, Math.min(shown.length - 1, to)))

  return (
    <span className={`combobox ${className}`.trimEnd()} style={{ anchorName: anchor, ...style } as CSSProperties}>
      <input ref={input} id={id} className="input" type="text" role="combobox" autoComplete="off" spellCheck={false} disabled={disabled}
        aria-label={label} aria-labelledby={labelledBy} aria-expanded={open} aria-controls={listId} aria-autocomplete="list"
        aria-activedescendant={open && shown[current] ? `${listId}-${current}` : undefined}
        value={open ? query : selected?.label ?? ''} placeholder={open ? selected?.label ?? 'Search' : undefined}
        onChange={(event) => { setQuery(event.target.value); setActive(0); setOpen(true) }}
        onMouseDown={show} onBlur={close}
        onKeyDown={(event) => {
          if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
            event.preventDefault()
            if (!open) show()
            else move(current + (event.key === 'ArrowDown' ? 1 : -1))
          } else if (open && event.key === 'PageDown') { event.preventDefault(); move(current + 8) }
          else if (open && event.key === 'PageUp') { event.preventDefault(); move(current - 8) }
          else if (open && event.key === 'Enter') { event.preventDefault(); choose(shown[current]) }
          else if (open && event.key === 'Escape') { event.preventDefault(); event.stopPropagation(); close() }
          else if (!open && event.key.length === 1 && !event.ctrlKey && !event.metaKey && !event.altKey) show()
        }} />
      <ChevronDown className="combobox-icon" aria-hidden="true" />
      <div ref={list} id={listId} popover="manual" role="listbox" aria-label={label} aria-labelledby={labelledBy}
        className="popover menu combobox-list" style={{ positionAnchor: anchor } as CSSProperties}
        onMouseDown={(event) => event.preventDefault() /* keep focus in the field */}>
        {open && shown.map((option, index) => (
          <div key={option.value} id={`${listId}-${index}`} role="option" className="menu-item" aria-selected={option.value === value}
            data-active={index === current ? '' : undefined} onMouseMove={() => { if (index !== current) setActive(index) }}
            onClick={() => choose(option)}>{option.label}</div>
        ))}
        {open && shown.length === 0 && <div className="combobox-empty" role="status">No matches</div>}
      </div>
    </span>
  )
}
