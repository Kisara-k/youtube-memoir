import { Plus } from 'lucide-react'
import { HexColorPicker } from 'react-colorful'
import { useEffect, useId, useRef, useState, type ReactNode } from 'react'
import { rememberColor, useAppearance } from '../lib/appearance'
import { isHexColor, normalizeHex, type HexColor } from '../lib/colors'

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
        <label><span>Hex color {!hex && <span id={errorId} className="color-error">Use #336699</span>}</span>
          <input ref={input} className="input" value={text} aria-label="Hex color" autoComplete="off" spellCheck={false}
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
      <div className="color-editor-actions">
        <button type="button" className="btn ghost" onClick={onCancel}>Cancel</button>
        <button type="submit" className="btn primary" disabled={!hex}>Add color</button>
      </div>
    </form>
  )
}

function ColorPopover({ label, color, seed, children }: {
  label: string; color?: HexColor; seed: string; children: (initial: HexColor, close: () => void) => ReactNode
}) {
  const id = useId()
  const anchor = `--color-${id.replace(/[^\w-]/g, '')}`
  const trigger = useRef<HTMLButtonElement>(null)
  const restoreFocus = useRef(false)
  const [initial, setInitial] = useState<HexColor>()
  const close = () => document.getElementById(id)?.hidePopover()
  const cssToken = seed.startsWith('--')

  return (
    <>
      <button ref={trigger} type="button" className={`swatch${color ? ' swatch-current' : ' swatch-add'}`} aria-label={label}
        style={{ anchorName: anchor, background: color }} popoverTarget={id}>
        {!color && <Plus aria-hidden="true" />}
      </button>
      <div id={id} role="group" aria-label={label} popover="auto" className="color-popover"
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
        {initial && children(initial, close)}
      </div>
    </>
  )
}

export function ColorSwatch({ label, color, selected, onSelect }: {
  label: string; color: string; selected: boolean; onSelect: () => void
}) {
  return <button type="button" className="swatch" aria-label={label} aria-pressed={selected}
    style={{ background: color }} onClick={onSelect} />
}

function applyNewColor(color: HexColor, close: () => void, onSelect: (color: HexColor) => void) {
  rememberColor(color)
  close()
  onSelect(color)
}

function AddColor({ seed, onSelect }: { seed: string; onSelect: (color: HexColor) => void }) {
  return <ColorPopover label="Add color" seed={seed}>
    {(initial, close) => <ColorEditor initial={initial} onCancel={close} onApply={(color) => applyNewColor(color, close, onSelect)} />}
  </ColorPopover>
}

export function ColorPalette({ seed, selected, onSelect, children }: {
  seed: string; selected?: HexColor; onSelect: (color: HexColor) => void; children?: ReactNode
}) {
  const { palette } = useAppearance()
  const selectedHex = selected && normalizeHex(selected)
  const colors = [...new Set([...palette, ...(selectedHex ? [selectedHex] : [])])]
  return <div className="palette-row">
    <div className="swatches palette-swatches">
      {children}
      {colors.map((hex) => <ColorSwatch key={hex} label={`Color ${hex.toUpperCase()}`} color={hex}
        selected={selectedHex === hex} onSelect={() => onSelect(hex)} />)}
    </div>
    <AddColor seed={seed} onSelect={onSelect} />
  </div>
}

export function SavedColorMenu({ label, seed, selection, onSelect }: {
  label: string; seed: string; selection: string; onSelect: (color: HexColor) => void
}) {
  const { palette } = useAppearance()
  const selected = isHexColor(selection) ? selection : undefined
  return <ColorPopover label={label} color={selected} seed={selected ?? seed}>
    {(initial, close) => palette.length || selected ? (
      <ColorPalette seed={selected ?? seed} selected={selected} onSelect={(color) => { close(); onSelect(color) }} />
    ) : (
      <ColorEditor initial={initial} onCancel={close} onApply={(color) => applyNewColor(color, close, onSelect)} />
    )}
  </ColorPopover>
}
