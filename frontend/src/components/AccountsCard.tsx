import {
  DndContext, KeyboardSensor, PointerSensor, closestCenter, pointerWithin, rectIntersection,
  useSensor, useSensors, type CollisionDetection, type DragEndEvent,
} from '@dnd-kit/core'
import { SortableContext, arrayMove, sortableKeyboardCoordinates, useSortable, verticalListSortingStrategy } from '@dnd-kit/sortable'
import { CSS } from '@dnd-kit/utilities'
import { useIsMutating, useMutation, useQueryClient } from '@tanstack/react-query'
import { ArrowDown, ArrowUp, Check, GripVertical, RotateCcw } from 'lucide-react'
import { useId, useRef } from 'react'
import { api } from '../api/client'
import type { Account, Overview, Settings } from '../api/types'
import { fmtDay, fmtNumber, seriesColor } from '../lib/format'
import { useAccounts, useSettings } from '../state/queries'
import { ErrorBox, Ph } from './ui'

const PALETTE = ['Sky', 'Tangerine', 'Peacock', 'Gold', 'Flamingo', 'Basil', 'Lavender', 'Tomato']
const SAVE_KEY = ['account-appearance']
const SETTINGS_KEY = ['settings']
type AccountPatch = Partial<Pick<Settings, 'account_order' | 'account_colors'>>
type Activity = Overview['per_account'][number]

// Tempo's in-place collision order. Center distance also supports keyboard sorting.
const sortableHits: CollisionDetection = (args) => {
  const pointer = pointerWithin(args)
  if (pointer.length) return pointer
  return args.pointerCoordinates ? rectIntersection(args) : closestCenter(args)
}

function AccountRow({ account, slot, editable, index, count, onMove, onColor, activity, maxWatches, showStats, loadingStats, stale }: {
  account: Account; slot: number; editable: boolean; index: number; count: number
  onMove: (from: number, to: number) => void; onColor: (slot: number) => void
  activity?: Activity; maxWatches: number; showStats: boolean; loadingStats?: boolean; stale?: boolean
}) {
  const { attributes, listeners, setNodeRef, setActivatorNodeRef, transform, transition, isDragging } = useSortable({
    id: account.id, disabled: !editable || count < 2,
  })
  const pickerId = useId()
  const anchor = `--account-${pickerId.replace(/[^\w-]/g, '')}`
  const picker = useRef<HTMLDivElement>(null)
  const translation = transform && CSS.Translate.toString({ ...transform, x: 0 })
  const watchShare = (activity?.watches ?? 0) / maxWatches
  const date = activity?.first_day && activity.last_day
    ? `${fmtDay(activity.first_day)}${activity.last_day === activity.first_day ? '' : ` to ${fmtDay(activity.last_day)}`}`
    : 'No matching activity'

  return (
    <li ref={setNodeRef} className="account-row" data-dragging={isDragging || undefined}
      style={{ transform: translation ?? undefined, transition }}>
      <button type="button" ref={setActivatorNodeRef} className="btn ghost icon account-grip"
        {...attributes} {...listeners} aria-label={`Reorder ${account.label}`}>
        <GripVertical aria-hidden="true" />
      </button>
      <button type="button" className="btn ghost icon account-color" popoverTarget={pickerId} style={{ anchorName: anchor }}
        aria-label={`Account options for ${account.label}, ${PALETTE[slot - 1]}`} aria-disabled={!editable}
        onClick={(event) => { if (!editable) event.preventDefault() }}>
        <span className="account-sample" style={{ background: seriesColor(slot - 1) }} />
      </button>
      <div className="account-identity">
        <span className="account-name" title={account.label}>{account.label}</span>
        {showStats && <span className={`account-date${stale ? ' stale' : ''}`} title={loadingStats ? undefined : date}>
          {loadingStats ? <Ph width="10em" /> : date}
        </span>}
      </div>
      {showStats && <>
        <span className={`account-stat num${stale ? ' stale' : ''}`}><span className="sr-only">Searches </span>{loadingStats ? <Ph width="3em" /> : fmtNumber(activity?.searches ?? 0)}</span>
        <span className={`account-stat num${stale ? ' stale' : ''}`}>
          <span className="sr-only">Watches </span>{loadingStats ? <Ph width="3em" /> : fmtNumber(activity?.watches ?? 0)}
          {watchShare > 0 && <span className="account-watch-bar" aria-hidden="true"
            style={{ width: `${watchShare * 100}%`, background: seriesColor(slot - 1) }} />}
        </span>
      </>}
      <div ref={picker} id={pickerId} popover="auto" role="group" aria-label={`Options for ${account.label}`} className="account-picker"
        style={{ positionAnchor: anchor }}
        onToggle={(event) => {
          if (event.newState === 'open') event.currentTarget.querySelector<HTMLButtonElement>('[aria-pressed="true"]')?.focus()
        }}>
        <div className="account-picker-title">Account color</div>
        <div className="account-palette">
          {PALETTE.map((name, i) => (
            <button type="button" key={name} className="account-swatch" aria-pressed={i + 1 === slot}
              onClick={() => { picker.current?.hidePopover(); onColor(i + 1) }}>
              <span className="account-sample" style={{ background: seriesColor(i) }} />
              <span>{name}</span>{i + 1 === slot && <Check aria-hidden="true" />}
            </button>
          ))}
        </div>
        {count > 1 && <div className="account-picker-actions">
          <button type="button" className="btn ghost small" disabled={index === 0}
            onClick={() => { picker.current?.hidePopover(); onMove(index, index - 1) }}><ArrowUp />Move up</button>
          <button type="button" className="btn ghost small" disabled={index === count - 1}
            onClick={() => { picker.current?.hidePopover(); onMove(index, index + 1) }}><ArrowDown />Move down</button>
        </div>}
      </div>
    </li>
  )
}

export function AccountsCard({ stats }: { stats?: { data?: Activity[]; stale: boolean } }) {
  const accountQuery = useAccounts()
  const { accounts, slotFor } = accountQuery
  const settings = useSettings()
  const qc = useQueryClient()
  const isSaving = useIsMutating({ mutationKey: SAVE_KEY }) > 0
  const save = useMutation({
    mutationKey: SAVE_KEY,
    mutationFn: (patch: AccountPatch) => api.patch<Settings>('/api/settings', patch),
    onMutate: async (patch) => {
      await qc.cancelQueries({ queryKey: SETTINGS_KEY })
      const previous = qc.getQueryData<Settings>(SETTINGS_KEY)
      qc.setQueryData<Settings>(SETTINGS_KEY, (current) => current && { ...current, ...patch })
      return previous
    },
    onSuccess: (saved, patch) => {
      qc.setQueryData<Settings>(SETTINGS_KEY, (current) => current && {
        ...current,
        ...(patch.account_order ? { account_order: saved.account_order } : {}),
        ...(patch.account_colors ? { account_colors: saved.account_colors } : {}),
      })
    },
    onError: (_error, patch, previous) => {
      if (!previous) return
      qc.setQueryData<Settings>(SETTINGS_KEY, (current) => current && {
        ...current,
        ...(patch.account_order ? { account_order: previous.account_order } : {}),
        ...(patch.account_colors ? { account_colors: previous.account_colors } : {}),
      })
    },
    onSettled: () => qc.invalidateQueries({ queryKey: SETTINGS_KEY }),
  })
  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 6 } }),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }),
  )
  const edit = (patch: AccountPatch) => {
    if (settings.data && !qc.isMutating({ mutationKey: SAVE_KEY })) save.mutate(patch)
  }
  const ids = accounts.map((account) => account.id)
  const move = (from: number, to: number) => {
    if (from >= 0 && to >= 0 && from !== to) edit({ account_order: arrayMove(ids, from, to) })
  }
  const drop = ({ active, over }: DragEndEvent) => {
    if (over) move(ids.indexOf(Number(active.id)), ids.indexOf(Number(over.id)))
  }
  const changeColor = (id: number, slot: number) => {
    if (slot === slotFor(id)) return
    const latest = qc.getQueryData<Settings>(SETTINGS_KEY)
    if (latest) edit({ account_colors: { ...latest.account_colors, [id]: slot } })
  }
  const custom = settings.data && (settings.data.account_order.length > 0 || Object.keys(settings.data.account_colors).length > 0)
  const activity = new Map(stats?.data?.map((row) => [row.account_id, row]))
  const maxWatches = (stats?.data ?? []).reduce((max, row) => Math.max(max, row.watches), 1)
  const problem = save.error || accountQuery.error || settings.error
  const names = new Map(accounts.map((account) => [account.id, account.label]))
  const name = (id: string | number) => names.get(Number(id)) ?? 'Account'

  return (
    <section className={`card accounts-card${stats ? ' with-stats' : ''}`} aria-label="Accounts">
      <div className="card-head">
        <h2>Accounts</h2>
        {stats ? <span className="hint">Drag to reorder. Select a swatch to change color.</span> : (
          <button type="button" className="btn ghost small" disabled={!custom || isSaving}
            onClick={() => edit({ account_order: [], account_colors: {} })}><RotateCcw />Reset order and colors</button>
        )}
      </div>
      {stats && <div className="account-columns" aria-hidden="true"><span>Account</span><span>Searches</span><span>Watches</span></div>}
      <DndContext sensors={sensors} collisionDetection={sortableHits} onDragEnd={drop} accessibility={{
        announcements: {
          onDragStart: ({ active }) => `Picked up ${name(active.id)}.`,
          onDragOver: ({ active, over }) => over ? `${name(active.id)}, position ${ids.indexOf(Number(over.id)) + 1} of ${ids.length}.` : undefined,
          onDragEnd: ({ active, over }) => over ? `Placed ${name(active.id)} at position ${ids.indexOf(Number(over.id)) + 1}.` : `Reordering ${name(active.id)} canceled.`,
          onDragCancel: ({ active }) => `Reordering ${name(active.id)} canceled.`,
        },
      }}>
        <SortableContext items={ids} strategy={verticalListSortingStrategy}>
          <ol className="account-list" aria-label="Account display order" aria-busy={accountQuery.isPending}>
            {accountQuery.isPending && Array.from({ length: stats ? 10 : 3 }, (_, i) => (
              <li className="account-row account-placeholder" key={i}><Ph width="12em" /></li>
            ))}
            {accounts.map((account, index) => (
              <AccountRow key={account.id} account={account} slot={slotFor(account.id)} index={index} count={accounts.length}
                editable={!!settings.data && !isSaving} onMove={move} onColor={(slot) => changeColor(account.id, slot)}
                activity={activity.get(account.id)} maxWatches={maxWatches}
                showStats={!!stats} loadingStats={stats ? !stats.data : false} stale={stats?.stale} />
            ))}
          </ol>
        </SortableContext>
      </DndContext>
      {!accountQuery.isPending && !problem && !accounts.length && <p className="muted">No accounts yet.</p>}
      {problem && <ErrorBox error={problem} />}
    </section>
  )
}
