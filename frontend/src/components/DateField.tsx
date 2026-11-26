import { CalendarDays } from 'lucide-react'
import { useId, useRef, useState } from 'react'

function parseDay(input: string) {
  const day = input.trim().replace(/ +/g, '-')
  if (!day) return ''
  if (!/^\d{4}-\d{2}-\d{2}$/.test(day) || day.startsWith('0000')) return undefined
  const date = new Date(`${day}T00:00:00Z`)
  return Number.isFinite(date.getTime()) && date.toISOString().slice(0, 10) === day ? day : undefined
}

export function DateField({ label, value, onChange }: { label: string; value: string; onChange: (day: string) => void }) {
  const [draft, setDraft] = useState(value)
  const [previousValue, setPreviousValue] = useState(value)
  const [invalid, setInvalid] = useState(false)
  const native = useRef<HTMLInputElement>(null)
  const errorId = useId()
  if (value !== previousValue) {
    setPreviousValue(value)
    setDraft(value)
    setInvalid(false)
  }
  const commit = () => {
    const day = parseDay(draft)
    setInvalid(day === undefined)
    if (day !== undefined) {
      setDraft(day)
      if (day !== value) onChange(day)
    }
  }
  return <span className="date-field">
    <input className="input date" aria-label={label} placeholder="YYYY-MM-DD" value={draft}
      autoComplete="off" spellCheck={false} aria-invalid={invalid} aria-describedby={invalid ? errorId : undefined}
      onChange={(event) => { setDraft(event.target.value); setInvalid(false) }} onBlur={commit}
      onKeyDown={(event) => {
        if (event.key === 'Enter') { event.preventDefault(); commit() }
        if (event.key === 'Escape') { setDraft(value); setInvalid(false) }
      }} />
    <input className="date-native" type="date" ref={native} value={value} aria-hidden="true" tabIndex={-1}
      onChange={(event) => { setDraft(event.target.value); setInvalid(false); onChange(event.target.value) }} />
    <button className="btn ghost icon date-trigger" type="button" aria-label={`Choose ${label.toLowerCase()} date`}
      onClick={() => native.current?.showPicker?.()}><CalendarDays aria-hidden="true" /></button>
    {invalid && <span id={errorId} className="field-error" role="status">Enter a valid date as YYYY-MM-DD.</span>}
  </span>
}
