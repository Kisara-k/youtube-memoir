import { HexColorPicker } from 'react-colorful'
import { useEffect, useId, useRef, useState } from 'react'
import { normalizeHex, type HexColor } from '../lib/colors'

function ColorEditor({ initial, onApply, onCancel }: { initial: HexColor; onApply: (color: HexColor) => void; onCancel: () => void }) {
  const [color, setColor] = useState(initial)
  const [text, setText] = useState<string>(initial)
  const input = useRef<HTMLInputElement>(null)
  const errorId = useId()
  const hex = normalizeHex(text)
  useEffect(() => { input.current?.focus({ preventScroll: true }) }, [])

  return (
    <form className="color-editor" onSubmit={(event) => { event.preventDefault(); if (hex) onApply(hex) }}>
      <HexColorPicker color={color} onChange={(value) => {
        const next = normalizeHex(value)
        if (next) { setColor(next); setText(next) }
      }} />
      <div className="color-editor-field">
        <label>Hex color
          <input ref={input} className="input" value={text} autoComplete="off" spellCheck={false}
            aria-invalid={!hex} aria-describedby={!hex ? errorId : undefined}
            onChange={(event) => {
              const value = event.target.value
              setText(value)
              const next = normalizeHex(value)
              if (next) setColor(next)
            }} />
        </label>
        <span className="color-preview" style={{ background: color }} aria-hidden="true" />
      </div>
      {!hex && <p id={errorId} className="color-error">Enter a hex color like #336699.</p>}
      <div className="color-editor-actions">
        <button type="button" className="btn ghost" onClick={onCancel}>Cancel</button>
        <button type="submit" className="btn primary" disabled={!hex}>Apply color</button>
      </div>
    </form>
  )
}

export function CustomColorPicker({ label, seed, preset, onApply }: {
  label: string; seed: string; preset: boolean; onApply: (color: HexColor) => void
}) {
  const id = useId()
  const anchor = `--color-${id.replace(/[^\w-]/g, '')}`
  const popover = useRef<HTMLDivElement>(null)
  const trigger = useRef<HTMLButtonElement>(null)
  const restoreFocus = useRef(false)
  const [initial, setInitial] = useState<HexColor>()
  const close = () => popover.current?.hidePopover()
  const cssToken = seed.startsWith('--')
  const preview = cssToken ? `var(${seed})` : seed

  return (
    <>
      <button ref={trigger} type="button" className="btn custom-color" aria-label={label} data-custom={!preset || undefined}
        style={{ anchorName: anchor }} popoverTarget={id}>
        <span className="account-sample" style={{ background: preview }} aria-hidden="true" />
        <span>Custom</span>
        {!preset && <span className="color-hex">{seed.toUpperCase()}</span>}
      </button>
      <div ref={popover} id={id} role="group" aria-label={label} popover="auto" className="color-popover"
        style={{ positionAnchor: anchor }} onBeforeToggle={(event) => {
          if (event.newState === 'closed') restoreFocus.current = event.currentTarget.contains(document.activeElement)
        }} onToggle={(event) => {
          if (event.newState === 'open') {
            const value = cssToken ? getComputedStyle(document.documentElement).getPropertyValue(seed) : seed
            setInitial(normalizeHex(value) ?? '#426778')
          } else {
            setInitial(undefined)
            const focused = document.activeElement
            if (restoreFocus.current && (focused === document.body || event.currentTarget.contains(focused))) {
              trigger.current?.focus({ preventScroll: true })
            }
          }
        }}>
        <div className="color-popover-title">{label}</div>
        {initial && <ColorEditor initial={initial} onCancel={close} onApply={(color) => { close(); onApply(color) }} />}
      </div>
    </>
  )
}
