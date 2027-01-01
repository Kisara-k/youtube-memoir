import type { Job, RuleNode } from '../api/types'

export const KIND_LABEL: Record<string, string> = {
  import: 'Import', details: 'Details download', images: 'Image download', rebuild: 'Rebuild history', reparse: 'Re-read import',
  refresh: 'Details download', archive_images: 'Image download',
}

export const isActive = (j: Job) => j.state === 'running' || j.state === 'queued'

/** Top-level rules are always edited as a group so conditions can be added. */
export const wrapRule = (n: RuleNode): RuleNode => ('op' in n && n.op !== 'not' ? n : { op: 'any', items: [n] })

/** How many conditions a rule holds, in all its groups. */
export const conditions = (n: RuleNode): number => {
  if (!('op' in n)) return 1
  const rule = n as { op: 'not'; item: RuleNode } | { op: 'any' | 'all'; items: RuleNode[] }
  return rule.op === 'not' ? conditions(rule.item) : rule.items.reduce((sum, item) => sum + conditions(item), 0)
}
