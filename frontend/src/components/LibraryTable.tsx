import { useEffect, useRef, useState, type ReactNode } from 'react'
import { useColumnLayout } from '../lib/columns'
import { usePageUndo } from '../lib/undo'
import { useParam } from '../state/filters'
import type { Paging } from '../state/paging'
import { SearchField } from '../theme-kit/ui/SearchField'
import { ScrollMore } from './ScrollMore'
import { Empty, ErrorBox, LoadingRows, SortHeader } from './ui'

export type TableColumn<T> = {
  id: string
  label: string
  width: number
  sort?: 'asc' | 'desc'
  right?: boolean
  cellClass?: string
  title?: string
  /** Header content in place of the label (the label still names the column for layout and assistive tech). */
  header?: ReactNode
  cell: (row: T) => ReactNode
}

export function LibrarySearch({ label, placeholder }: { label: string; placeholder: string }) {
  const [q, setQ] = useParam('q', '')
  const [draft, setDraft] = useState({ q, text: q })
  if (draft.q !== q) setDraft({ q, text: q })
  const text = draft.q === q ? draft.text : q
  useEffect(() => {
    if (text === q) return
    const timer = setTimeout(() => setQ(text), 300)
    return () => clearTimeout(timer)
  }, [q, setQ, text])
  return <SearchField className="library-search" label={label} placeholder={placeholder} value={text}
    onChange={(next) => setDraft({ q, text: next })} />
}

export function LibraryTable<T>({ name, label, columns, paging, rowKey, rowSelected, sorting, toolbar, emptyTitle, emptyText }: {
  name: string; label: string; columns: TableColumn<T>[]; paging: Paging<T>; rowKey: (row: T) => string | number
  rowSelected?: (row: T) => boolean
  sorting?: [string, boolean, (field: string, desc: boolean) => void]; toolbar: ReactNode; emptyTitle: string; emptyText?: string
}) {
  const offerUndo = usePageUndo()
  const layout = useColumnLayout(name, columns.map((column) => column.id))
  const section = useRef<HTMLElement>(null)
  const resultKey = useRef(paging.resetKey)
  useEffect(() => {
    if (paging.isPlaceholderData || resultKey.current === paging.resetKey) return
    resultKey.current = paging.resetKey
    const card = section.current
    if (!card) return
    const top = parseFloat(getComputedStyle(card).getPropertyValue('--filterbar-height')) || 0
    if (card.getBoundingClientRect().top < top) card.scrollIntoView({ block: 'start' })
  }, [paging.resetKey, paging.isPlaceholderData])
  const byId = new Map(columns.map((column) => [column.id, column]))
  const ordered = layout.order.map((id) => byId.get(id)!)
  const [sort, desc, onSort] = sorting ?? []

  return <section className="card flush library-card" ref={section} aria-label={label}>
    <div className="toolbar">
      {toolbar}
      {layout.customized && <button className="btn ghost small reset-columns" type="button" onClick={() => offerUndo('Columns reset', layout.reset())}>Reset columns</button>}
    </div>
    {paging.error && !paging.isFetchNextPageError && <div className="table-message"><ErrorBox error={paging.error} /></div>}
    {!paging.rows && !paging.error && <div className="library-loading"><LoadingRows /></div>}
    {paging.rows?.length === 0 && <Empty title={emptyTitle}>{emptyText}</Empty>}
    {paging.rows && paging.rows.length > 0 && (
      <div className={paging.isPlaceholderData ? 'stale' : undefined}
        role="region" aria-label={`${label} results`} aria-busy={paging.isPlaceholderData}>
        <table ref={layout.tableRef} {...layout.tableProps('data library-table')}>
          <thead><tr>{ordered.map((column) => {
            const props = layout.headerProps(column.id)
            const thProps = { ...props, style: props.style ?? { width: `${column.width}%` } }
            const handle = layout.resizer(column.id)
            return column.sort && onSort ? (
              <SortHeader key={column.id} field={column.id} label={column.label} sort={sort ?? ''} desc={!!desc} onSort={onSort}
                right={column.right} firstDesc={column.sort === 'desc'} title={column.title} thProps={thProps}>{handle}</SortHeader>
            ) : (
              <th key={column.id} {...thProps} className={`${props.className}${column.right ? ' r' : ''}`} tabIndex={0} title={column.title}
                aria-label={column.header ? column.label : undefined}>
                {column.header ?? column.label}{handle}
              </th>
            )
          })}</tr></thead>
          <tbody>{paging.rows.map((row) => <tr key={rowKey(row)} className={rowSelected?.(row) ? 'selected' : undefined}>{ordered.map((column) => (
            <td key={column.id} className={[column.cellClass, column.right ? 'r' : ''].filter(Boolean).join(' ')}>{column.cell(row)}</td>
          ))}</tr>)}</tbody>
        </table>
        <ScrollMore paging={paging} />
      </div>
    )}
  </section>
}
