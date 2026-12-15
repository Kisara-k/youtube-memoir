/**
 * Notifications (ui-kit README, "Toast"). Call `toast('Saved')` from anywhere; mount <Toasts />
 * (Toasts.tsx) once near the root. Success and info close after a few seconds, errors stay until dismissed.
 */
export type ToastKind = 'success' | 'info' | 'error'
export interface ToastItem { id: number; text: string; kind: ToastKind }

let items: ToastItem[] = []
let nextId = 1
const listeners = new Set<() => void>()
const publish = (next: ToastItem[]) => { items = next; listeners.forEach((l) => l()) }

export function dismissToast(id: number) {
  publish(items.filter((item) => item.id !== id))
}

export function toast(text: string, kind: ToastKind = 'success') {
  const id = nextId++
  publish([...items.slice(-3), { id, text, kind }])
  if (kind !== 'error') window.setTimeout(() => dismissToast(id), 4500)
  return id
}

export function subscribeToasts(listener: () => void) {
  listeners.add(listener)
  return () => { listeners.delete(listener) }
}

export const currentToasts = () => items
