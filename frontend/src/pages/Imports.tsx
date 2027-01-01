import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Check, Pencil, Upload, X } from 'lucide-react'
import { useRef, useState } from 'react'
import { api } from '../api/client'
import type { Account, ImportInfo, Staged } from '../api/types'
import { JobsPanel } from '../components/jobs'
import { PageHead } from '../components/layout'
import { AccountDot, ErrorBox, LoadingRows, SortHeader } from '../components/ui'
import { Notice } from '../theme-kit/ui/Notice'
import { useSort } from '../state/filters'
import { useAccounts, useStatus } from '../state/queries'
import { fmtDate, fmtDay, fmtNumber, plural } from '../lib/format'
import { usePageUndo } from '../lib/undo'
import { Select } from '../theme-kit/ui/Combobox'
import { toast } from '../theme-kit/ui/toast'

interface Choice { label: string; account_id: number | null }

const LIST_NAMES: [string, string, string][] = [
  ['playlist', 'playlist', 'playlists'], ['playlist_video', 'playlist entry', 'playlist entries'],
  ['subscription', 'subscription', 'subscriptions'], ['comment', 'comment', 'comments'],
  ['live_chat', 'live chat message', 'live chat messages'], ['clip', 'clip', 'clips'],
  ['music', 'library song', 'library songs'], ['upload', 'upload', 'uploads'],
]

/** "3 playlists, 120 comments": what an archive's other lists hold. */
function describeLists(counts: Record<string, number> | undefined): string {
  return LIST_NAMES.filter(([k]) => counts?.[k]).map(([k, one, many]) => plural(counts![k], one, many)).join(', ')
}

/** Account table columns: the sort key, the header and the direction a first click sorts in. */
const ACCOUNT_COLUMNS: { field: string; label: string; value: (a: Account) => string | number | null; right?: boolean; firstDesc: boolean }[] = [
  { field: 'account', label: 'Account', value: (a) => a.label, firstDesc: false },
  { field: 'imports', label: 'Imports', value: (a) => a.imports, right: true, firstDesc: true },
  { field: 'watches', label: 'Watches', value: (a) => a.watches, right: true, firstDesc: true },
  { field: 'searches', label: 'Searches', value: (a) => a.searches, right: true, firstDesc: true },
  { field: 'first', label: 'First activity', value: (a) => a.first_day, firstDesc: true },
  { field: 'last', label: 'Last activity', value: (a) => a.last_day, firstDesc: true },
]

/** Sorted copy of the accounts. Accounts with no activity stay last; ties keep the display order. */
function sortAccounts(accounts: Account[], field: string, desc: boolean): Account[] {
  const value = (ACCOUNT_COLUMNS.find((c) => c.field === field) ?? ACCOUNT_COLUMNS[5]).value
  return [...accounts].sort((a, b) => {
    const x = value(a)
    const y = value(b)
    if (x === null || y === null) return x === y ? 0 : x === null ? 1 : -1
    const order = typeof x === 'string' ? x.localeCompare(String(y), undefined, { sensitivity: 'base', numeric: true }) : x - Number(y)
    return desc ? -order : order
  })
}

const importableStage = (s: Staged) => (s.has_history || s.has_lists) && !s.duplicate_of

function ReadListsNotice() {
  const qc = useQueryClient()
  const status = useStatus()
  const read = useMutation({
    mutationFn: () => api.post('/api/jobs', { kind: 'lists' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['jobs'] }),
  })
  const pending = status.data?.lists_pending ?? 0
  if (!pending) return null
  return (
    <>
      <Notice action={
        <button className="btn primary" onClick={() => read.mutate()} disabled={read.isPending || read.isSuccess}>
          {read.isSuccess ? 'Reading' : 'Read lists'}
        </button>
      }>
        {plural(pending, 'imported archive has', 'imported archives have')} not been read for playlists, subscriptions, comments and other lists yet.
        Reading them takes a moment and does not change your history.
      </Notice>
      {read.error && <ErrorBox error={read.error} />}
    </>
  )
}

function StagedItem({ s, choice, onChange, onRemove }: { s: Staged; choice: Choice; onChange: (c: Choice) => void; onRemove: () => void }) {
  const { accounts } = useAccounts()
  const lists = describeLists(s.lists)
  const records = [s.files.map((f) => `${plural(f.records, `${f.kind} record`)} (${f.format.toUpperCase()})`).join(', '), lists].filter(Boolean).join('; ')
  return (
    <div className="card" style={{ background: 'var(--t-raised)' }}>
      <div className="row" style={{ alignItems: 'flex-start' }}>
        <div style={{ flex: 1, minWidth: 0 }}>
          <b style={{ overflowWrap: 'anywhere' }}>{s.name}</b>
          <div className="secondary" style={{ fontSize: 'var(--ui-text-md)' }}>{s.has_history || s.has_lists ? records : 'No watch or search history in this archive'}</div>
          {!s.has_history && s.has_lists && <div className="hint">No watch or search history; only the lists are imported.</div>}
          {s.channel_title && <div className="hint">Channel in archive: {s.channel_title}</div>}
        </div>
        <button className="btn ghost icon" onClick={onRemove} aria-label={`Remove ${s.name}`}><X /></button>
      </div>
      {s.duplicate_of && <Notice className="below">Already imported (import {s.duplicate_of}). Importing again changes nothing.</Notice>}
      {s.lists_only && <Notice className="below">This history is already imported, but its lists are newer. Importing adds only the lists.</Notice>}
      {importableStage(s) && !s.lists_only && (
        <div className="row" style={{ marginTop: 'var(--ui-space-md)', gap: 'var(--ui-space-lg)' }}>
          {s.matched_account ? (
            <span className="secondary">Belongs to account <b>{s.matched_account.label}</b> (matched by channel)</span>
          ) : (
            <>
              <label className="field">Account
                <Select value={String(choice.account_id ?? 'new')} onChange={(id) => onChange({ ...choice, account_id: id === 'new' ? null : Number(id) })}
                  options={[{ value: 'new', label: 'New account' }, ...accounts.map((a) => ({ value: String(a.id), label: a.label }))]} />
              </label>
              {choice.account_id === null && (
                <label className="field">New account name
                  <input className="input" style={{ width: 200 }} value={choice.label} onChange={(e) => onChange({ ...choice, label: e.target.value })} />
                </label>
              )}
            </>
          )}
        </div>
      )}
      {s.overlap.length > 0 && choice.account_id === null && !s.matched_account && (
        <Notice kind="warn" className="below">
          {Math.round(s.overlap[0].share * 100)}% of these watches already exist in account <b>{s.overlap[0].label}</b>.
          If this is the same account, choose it above so totals are not doubled.
        </Notice>
      )}
    </div>
  )
}

function AccountRow({ id, label, imports, watches, searches, first, last }: { id: number; label: string; imports: number; watches: number; searches: number; first: string | null; last: string | null }) {
  const qc = useQueryClient()
  const [editing, setEditing] = useState(false)
  const [value, setValue] = useState(label)
  const editButton = useRef<HTMLButtonElement>(null)
  const close = () => {
    setEditing(false)
    requestAnimationFrame(() => editButton.current?.focus({ preventScroll: true }))
  }
  const rename = useMutation({
    mutationFn: (name: string) => api.patch(`/api/accounts/${id}`, { label: name }),
    onSuccess: async (_, name) => {
      toast('Account renamed', 'success', {
        undo: async () => {
          await api.patch(`/api/accounts/${id}`, { label, was: name })
          void qc.invalidateQueries({ queryKey: ['accounts'] })
        },
      })
      await qc.invalidateQueries({ queryKey: ['accounts'] })
      close()
    },
  })
  const canSave = value.trim() !== '' && value.trim() !== label && !rename.isPending
  return (
    <tr>
      <td><div className="account-rename">
        <AccountDot id={id} />
        {editing ? (
          <form className="rename-form" onSubmit={(e) => { e.preventDefault(); if (canSave) rename.mutate(value.trim()) }}
            onKeyDown={(e) => { if (e.key === 'Escape' && !rename.isPending) close() }}>
            <input className="input" value={value} onChange={(e) => setValue(e.target.value)} autoFocus aria-label="Account name"
              maxLength={80} disabled={rename.isPending} aria-invalid={!!rename.error} />
            <button className="btn icon primary" type="submit" aria-label="Save name" disabled={!canSave}><Check /></button>
            <button className="btn ghost icon" type="button" onClick={close} aria-label="Cancel" disabled={rename.isPending}><X /></button>
            {rename.error && <span className="field-error" role="alert">{rename.error.message}</span>}
          </form>
        ) : (
          <>
            <b className="truncate" title={label}>{label}</b>
            <button ref={editButton} className="btn ghost icon" onClick={() => { setValue(label); rename.reset(); setEditing(true) }}
              aria-label={`Rename ${label}`}><Pencil /></button>
          </>
        )}
      </div></td>
      <td className="r num">{imports}</td>
      <td className="r num">{fmtNumber(watches)}</td>
      <td className="r num">{fmtNumber(searches)}</td>
      {first ? <>
        <td className="num">{fmtDay(first)}</td>
        <td className="num">{fmtDay(last)}</td>
      </> : <td colSpan={2} className="muted">No activity</td>}
    </tr>
  )
}

export function Imports() {
  const qc = useQueryClient()
  const { accounts, isLoading } = useAccounts()
  const [sort, desc, setSort] = useSort('last')
  const fileInput = useRef<HTMLInputElement>(null)
  const [over, setOver] = useState(false)
  const [staged, setStaged] = useState<Staged[]>([])
  const [choices, setChoices] = useState<Record<string, Choice>>({})
  const [path, setPath] = useState('')
  const imports = useQuery({ queryKey: ['imports'], queryFn: () => api.get<ImportInfo[]>('/api/imports') })

  const addStaged = (items: Staged[]) => {
    setStaged((prev) => [...prev, ...items])
    setChoices((prev) => ({ ...prev, ...Object.fromEntries(items.map((s) => [s.id, { label: s.suggested_label, account_id: null }])) }))
  }
  const offerUndo = usePageUndo()
  const takeOff = (removed: Staged[]) => {
    const before = staged
    const ids = new Set(removed.map((s) => s.id))
    setStaged(before.filter((s) => !ids.has(s.id)))
    offerUndo(`${removed.length === 1 ? 'Archive' : plural(removed.length, 'archive')} removed from the list`, () => {
      // Back in their places; what was added or removed since stays so.
      setStaged((now) => [...before.filter((s) => ids.has(s.id) || now.includes(s)), ...now.filter((s) => !before.includes(s))])
    })
  }
  const upload = useMutation({ mutationFn: (files: File[]) => api.upload<Staged[]>('/api/import/upload', files), onSuccess: addStaged })
  const stagePath = useMutation({ mutationFn: (p: string) => api.post<Staged[]>('/api/import/path', { path: p }), onSuccess: (s) => { addStaged(s); setPath('') } })
  const start = useMutation({
    mutationFn: () => api.post('/api/import', {
      items: staged.filter(importableStage).map((s) => ({
        id: s.id, label: s.matched_account ? null : choices[s.id]?.label, account_id: s.matched_account ? null : choices[s.id]?.account_id,
      })),
    }),
    onSuccess: () => { setStaged([]); qc.invalidateQueries({ queryKey: ['jobs'] }) },
  })
  const moveTo = (importId: number, accountId: number, was?: number) => api.post(`/api/imports/${importId}/move`, { account_id: accountId, was })
  const move = useMutation({
    mutationFn: ({ importId, to }: { importId: number; from: number; to: number }) => moveTo(importId, to),
    onSuccess: (_, { importId, from, to }) => {
      void qc.invalidateQueries()
      toast(`Archive moved to ${accounts.find((a) => a.id === to)?.label ?? 'the other account'}`, 'success', {
        undo: async () => { await moveTo(importId, from, to); void qc.invalidateQueries() },
      })
    },
  })
  const importable = staged.filter(importableStage)

  const onFiles = (files: FileList | null) => {
    const list = Array.from(files ?? []).filter((f) => f.name.toLowerCase().endsWith('.zip'))
    if (list.length) upload.mutate(list)
  }

  return (
    <div className="page">
      <PageHead title="Imports and accounts" sub="Add Google Takeout archives. Re-importing an archive never doubles counts." />
      <ReadListsNotice />
      <div className="grid-2" style={{ alignItems: 'start' }}>
        <section className="card" aria-label="Add archives">
          <div className="card-head"><h2>Add archives</h2></div>
          <div className={`drop${over ? ' over' : ''}`} onDragOver={(e) => { e.preventDefault(); setOver(true) }} onDragLeave={() => setOver(false)}
            onDrop={(e) => { e.preventDefault(); setOver(false); onFiles(e.dataTransfer.files) }}>
            <Upload aria-hidden="true" />
            <div>Drop Takeout <b>.zip</b> archives here</div>
            <button className="btn" onClick={() => fileInput.current?.click()} disabled={upload.isPending}>{upload.isPending ? 'Reading archives' : 'Choose files'}</button>
            <input ref={fileInput} type="file" accept=".zip" multiple hidden onChange={(e) => { onFiles(e.target.files); e.target.value = '' }} />
          </div>
          <form className="row" style={{ marginTop: 'var(--ui-space-lg)' }} onSubmit={(e) => { e.preventDefault(); if (path.trim()) stagePath.mutate(path) }}>
            <input className="input" style={{ flex: 1 }} placeholder="Or a path to a zip file or extracted Takeout folder" value={path} onChange={(e) => setPath(e.target.value)} aria-label="Archive path" />
            <button className="btn" type="submit" disabled={!path.trim() || stagePath.isPending}>Add</button>
          </form>
          {(upload.error || stagePath.error) && <div style={{ marginTop: 'var(--ui-space-lg)' }}><ErrorBox error={upload.error || stagePath.error} /></div>}
          {staged.length > 0 && (
            <div className="stack" style={{ marginTop: 'var(--ui-space-xl)' }}>
              {staged.map((s) => (
                <StagedItem key={s.id} s={s} choice={choices[s.id] ?? { label: s.suggested_label, account_id: null }}
                  onChange={(c) => setChoices((p) => ({ ...p, [s.id]: c }))} onRemove={() => takeOff([s])} />
              ))}
              <div className="row">
                <span className="spacer" />
                <button className="btn ghost" onClick={() => takeOff(staged)}>Clear</button>
                <button className="btn primary" disabled={!importable.length || start.isPending} onClick={() => start.mutate()}>
                  Import {importable.length ? plural(importable.length, 'archive') : ''}
                </button>
              </div>
              {start.error && <ErrorBox error={start.error} />}
            </div>
          )}
        </section>
        <section className="card" aria-label="Import jobs">
          <div className="card-head"><h2>Import jobs</h2><span className="hint">Imports started here, and re-reads</span></div>
          <JobsPanel kinds={['import', 'reparse', 'rebuild', 'lists']} limit={6} />
        </section>
      </div>

      <section className="card flush" aria-label="Accounts">
        <div className="card-head" style={{ padding: 'var(--ui-space-xl) var(--ui-space-xl) 0' }}><h2>Accounts</h2></div>
        {isLoading ? <LoadingRows rows={3} /> : (
          <div className="table-wrap">
            <table className="data imports-accounts">
              <colgroup><col span={1} /><col span={3} className="count-column" /><col span={2} className="date-column" /></colgroup>
              <thead><tr>
                {ACCOUNT_COLUMNS.map((c) => (
                  <SortHeader key={c.field} field={c.field} label={c.label} sort={sort} desc={desc} onSort={setSort} right={c.right} firstDesc={c.firstDesc} />
                ))}
              </tr></thead>
              <tbody>
                {sortAccounts(accounts, sort, desc).map((a) => <AccountRow key={a.id} id={a.id} label={a.label} imports={a.imports} watches={a.watches} searches={a.searches} first={a.first_day} last={a.last_day} />)}
                {!accounts.length && <tr><td colSpan={6} className="muted">No accounts yet. Import an archive to create one.</td></tr>}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="card flush" aria-label="Imported archives">
        <div className="card-head" style={{ padding: 'var(--ui-space-xl) var(--ui-space-xl) 0' }}><h2>Imported archives</h2><span className="hint">Original archives are kept in the library</span></div>
        {imports.error && <div style={{ padding: 'var(--ui-space-xl)' }}><ErrorBox error={imports.error} /></div>}
        {imports.data && (
          <div className="table-wrap">
            <table className="data">
              <thead><tr><th>Archive</th><th>Account</th><th>Exported</th><th>Covers</th><th className="r">Records</th></tr></thead>
              <tbody>
                {imports.data.map((i) => (
                  <tr key={i.id}>
                    <td style={{ maxWidth: 320, overflowWrap: 'anywhere' }}>{i.source_name}<div className="hint">{[i.summary.files.map((f) => `${f.kind} ${f.format.toUpperCase()}`).join(', '), describeLists(i.summary.lists)].filter(Boolean).join('; ')}</div></td>
                    <td>
                      <Select value={String(i.account_id)} aria-label={`Account for ${i.source_name}`}
                        onChange={(id) => { if (Number(id) !== i.account_id) move.mutate({ importId: i.id, from: i.account_id, to: Number(id) }) }}
                        options={accounts.map((a) => ({ value: String(a.id), label: a.label }))} />
                    </td>
                    <td className="num">{fmtDate(i.export_time)}</td>
                    <td className="num" style={{ fontSize: 'var(--ui-text-sm)' }}>
                      {i.coverage.map((c) => <div key={c.kind}>{c.kind}: {fmtDate(c.min_s)} to {fmtDate(c.max_s)}</div>)}
                    </td>
                    <td className="r num">{fmtNumber(i.coverage.reduce((s, c) => s + c.records, 0))}</td>
                  </tr>
                ))}
                {!imports.data.length && <tr><td colSpan={5} className="muted">Nothing imported yet.</td></tr>}
              </tbody>
            </table>
          </div>
        )}
        {move.error && <div style={{ padding: 'var(--ui-space-xl)' }}><ErrorBox error={move.error} /></div>}
      </section>
    </div>
  )
}
