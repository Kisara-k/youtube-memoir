import { useCallback, useEffect, useRef } from 'react'
import { dismissToast, toast, type Undo } from '../theme-kit/ui/toast'

/** A notification with Undo for something only the open page holds; it closes when the page does. */
export function usePageUndo() {
  const shown = useRef<number[]>([])
  useEffect(() => {
    const ids = shown.current
    return () => ids.splice(0).forEach(dismissToast)
  }, [])
  return useCallback((text: string, undo: Undo) => { shown.current.push(toast(text, 'success', { undo })) }, [])
}
