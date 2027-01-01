import {
  DndContext, KeyboardSensor, PointerSensor, closestCenter, pointerWithin, rectIntersection,
  useSensor, useSensors, type CollisionDetection, type DragEndEvent,
} from '@dnd-kit/core'
import { SortableContext, arrayMove, sortableKeyboardCoordinates, useSortable, verticalListSortingStrategy } from '@dnd-kit/sortable'
import { CSS } from '@dnd-kit/utilities'
import { useIsMutating, useMutation, useQueryClient } from '@tanstack/react-query'
import { ArrowDown, ArrowUp, GripVertical, RotateCcw } from 'lucide-react'
import { useId, useRef, useState } from 'react'
import { api } from '../api/client'
import type { Account, AccountColor, Overview, Settings } from '../api/types'
import { fmtDay, fmtNumber, plural, seriesColor } from '../lib/format'
import { useAccounts, useSettings } from '../state/queries'
import { ColorPalette, ColorSwatch } from '../theme-kit/ui/ColorPicker'
import { toast } from '../theme-kit/ui/toast'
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

function AccountRow({ account, setting, color, editable, index, count, onMove, onColor, activity, maxWatches, showStats, loadingStats, stale }: {
  account: Account; setting: AccountColor; color: string; editable: boolean; index: number; count: number
  onMove: (from: number, to: number) => void; onColor: (color: AccountColor) => void
  activity?: Activity; maxWatches: number; showStats: boolean; loadingStats?: boolean; stale?: boolean
}) {
  const { attributes, listeners, setNodeRef, setActivatorNodeRef, transform, transition, isDragging } = useSortable({
    id: account.id, disabled: !editable || count < 2,
  })
  const pickerId = useId()
  const anchor = `--account-${pickerId.replace(/[^\w-]/g, '')}`
  const picker = useRef<HTMLDivElement>(null)
  const swatch = useRef<HTMLButtonElement>(null)
  const translation = transform && CSS.Translate.toString({ ...transform, x: 0 })
  const watchShare = (activity?.watches ?? 0) / maxWatches
  const preset = typeof setting === 'number'
  const selectColor = (next: AccountColor) => {
    picker.current?.hidePopover()
    swatch.current?.focus({ preventScroll: true })
    onColor(next)
  }
  const date = activity?.first_day && activity.last_day
    ? `${fmtDay(activity.first_day)}${activity.last_day === activity.first_day ? '' : ` to ${fmtDay(activity.last_day)}`}`
    : 'No matching activity'

  return (
    <li ref={setNodeRef} className="rank-row account-row" data-dragging={isDragging || undefined}
      style={{ transform: translation ?? undefined, transition: transition?.replace(/(\d+)ms/g, 'calc($1ms * var(--ui-motion-scale))') }}>
      {showStats && <span className={`fill${stale ? ' stale' : ''}`} style={{ width: `${watchShare * 100}%` }} aria-hidden="true" />}
      <button type="button" ref={setActivatorNodeRef} className="btn ghost icon account-grip"
        {...attributes} {...listeners} aria-label={`Reorder ${account.label}`}>
        <GripVertical aria-hidden="true" />
      </button>
      <button ref={swatch} type="button" className="btn ghost icon account-color" popoverTarget={pickerId} style={{ anchorName: anchor }}
        aria-label={`Account options for ${account.label}, ${preset ? PALETTE[setting - 1] : setting}`} aria-disabled={!editable}
        data-tooltip="Change account color" data-tooltip-color={color}
        onClick={(event) => { if (!editable) event.preventDefault() }}>
        <span className="account-sample" style={{ background: color }} />
      </button>
      <span className="label truncate account-name" title={account.label}>{account.label}</span>
      {showStats && <>
        <span className={`rank-meta muted num account-meta${stale ? ' stale' : ''}`}>
          {loadingStats ? <Ph width="6em" /> : activity ? plural(activity.searches, 'search', 'searches') : date}
        </span>
        {activity && <span className={`rank-meta muted truncate account-date${stale ? ' stale' : ''}`} title={date}>{date}</span>}
        <span className={`value${stale ? ' stale' : ''}`}>
          <span className="sr-only">Watches </span>{loadingStats ? <Ph width="3em" /> : fmtNumber(activity?.watches ?? 0)}
        </span>
      </>}
      <div ref={picker} id={pickerId} popover="auto" role="group" aria-label={`Options for ${account.label}`} className="popover account-picker"
        style={{ positionAnchor: anchor }}
        onToggle={(event) => {
          if (event.target === event.currentTarget && event.newState === 'open') {
            event.currentTarget.querySelector<HTMLButtonElement>('[aria-pressed="true"]')?.focus()
          }
        }}>
        <ColorPalette seed={preset ? `--s${setting}` : setting} selected={preset ? undefined : setting} onSelect={selectColor}>
          {PALETTE.map((name, i) => (
            <ColorSwatch key={name} label={name} color={seriesColor(i)} selected={i + 1 === setting} onSelect={() => selectColor(i + 1)} />
          ))}
        </ColorPalette>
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
  const { accounts: storedAccounts, settingFor, colorFor } = accountQuery
  const settings = useSettings()
  const qc = useQueryClient()
  const [pendingOrder, setPendingOrder] = useState<number[]>()
  const positions = new Map(pendingOrder?.map((id, index) => [id, index]))
  const rank = (id: number) => positions.get(id) ?? positions.size + id
  const accounts = pendingOrder ? [...storedAccounts].sort((a, b) => rank(a.id) - rank(b.id)) : storedAccounts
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
    onSuccess: async (saved, patch) => {
      // A settings read started during the write must not overwrite the confirmed order.
      await qc.cancelQueries({ queryKey: SETTINGS_KEY })
      qc.setQueryData<Settings>(SETTINGS_KEY, (current) => current && {
        ...current,
        ...(patch.account_order ? { account_order: saved.account_order } : {}),
        ...(patch.account_colors ? { account_colors: saved.account_colors } : {}),
      })
      setPendingOrder(undefined)
    },
    onError: async (_error, patch, previous) => {
      if (previous) {
        qc.setQueryData<Settings>(SETTINGS_KEY, (current) => current && {
          ...current,
          ...(patch.account_order ? { account_order: previous.account_order } : {}),
          ...(patch.account_colors ? { account_colors: previous.account_colors } : {}),
        })
      }
      setPendingOrder(undefined)
      await qc.invalidateQueries({ queryKey: SETTINGS_KEY })
    },
  })
  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 6 } }),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }),
  )
  const edit = (patch: AccountPatch, onSuccess?: () => void) => {
    if (!settings.data || qc.isMutating({ mutationKey: SAVE_KEY })) return
    // The drag preview is removed in this render, before the query cache notifies its subscribers.
    if (patch.account_order) setPendingOrder(patch.account_order)
    save.mutate(patch, { onSuccess })
  }
  const reset = () => {
    if (!settings.data) return
    const { account_order, account_colors } = settings.data
    edit({ account_order: [], account_colors: {} }, () => toast('Account order and colors reset', 'success', {
      undo: async () => {
        const now = await api.get<Settings>('/api/settings')
        if (now.account_order.length || Object.keys(now.account_colors).length) throw new Error('The order or colors have changed since, so the reset was not undone.')
        await save.mutateAsync({ account_order, account_colors })
      },
    }))
  }
  const ids = accounts.map((account) => account.id)
  const move = (from: number, to: number) => {
    if (from >= 0 && to >= 0 && from !== to) edit({ account_order: arrayMove(ids, from, to) })
  }
  const drop = ({ active, over }: DragEndEvent) => {
    if (over) move(ids.indexOf(Number(active.id)), ids.indexOf(Number(over.id)))
  }
  const changeColor = (id: number, color: AccountColor) => {
    if (color === settingFor(id)) return
    const latest = qc.getQueryData<Settings>(SETTINGS_KEY)
    if (latest) edit({ account_colors: { ...latest.account_colors, [id]: color } })
  }
  const custom = settings.data && (settings.data.account_order.length > 0 || Object.keys(settings.data.account_colors).length > 0)
  const activity = new Map(stats?.data?.map((row) => [row.account_id, row]))
  const maxWatches = (stats?.data ?? []).reduce((max, row) => Math.max(max, row.watches), 1)
  const problem = save.error || accountQuery.error || settings.error
  const names = new Map(accounts.map((account) => [account.id, account.label]))
  const name = (id: string | number) => names.get(Number(id)) ?? 'Account'

  return (
    <section className={`card accounts-card${stats ? ' with-stats' : ''}`} aria-label="Accounts" data-saving={isSaving || undefined}>
      <div className="card-head">
        <h2>Accounts</h2>
        {stats ? <span className="hint">Drag to reorder. Select a swatch to change color.</span> : (
          <button type="button" className="btn ghost small" disabled={!custom} aria-disabled={isSaving || undefined}
            onClick={reset}><RotateCcw />Reset order and colors</button>
        )}
      </div>
      <DndContext sensors={sensors} collisionDetection={sortableHits} onDragEnd={drop} accessibility={{
        announcements: {
          onDragStart: ({ active }) => `Picked up ${name(active.id)}.`,
          onDragOver: ({ active, over }) => over ? `${name(active.id)}, position ${ids.indexOf(Number(over.id)) + 1} of ${ids.length}.` : undefined,
          onDragEnd: ({ active, over }) => over ? `Placed ${name(active.id)} at position ${ids.indexOf(Number(over.id)) + 1}.` : `Reordering ${name(active.id)} canceled.`,
          onDragCancel: ({ active }) => `Reordering ${name(active.id)} canceled.`,
        },
      }}>
        <SortableContext items={ids} strategy={verticalListSortingStrategy}>
          <ol className={`rank account-list${stats ? ' rank-scroll' : ''}`} aria-label="Account display order" aria-busy={accountQuery.isPending}>
            {stats && <li className="rank-head" aria-hidden="true"><span>Account</span><span>Watches</span></li>}
            {accountQuery.isPending && Array.from({ length: stats ? 10 : 3 }, (_, i) => (
              <li className="rank-row account-row account-placeholder" key={i}><Ph width="12em" /></li>
            ))}
            {accounts.map((account, index) => (
              <AccountRow key={account.id} account={account} setting={settingFor(account.id)} color={colorFor(account.id)} index={index} count={accounts.length}
                editable={!!settings.data && !isSaving} onMove={move} onColor={(color) => changeColor(account.id, color)}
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
