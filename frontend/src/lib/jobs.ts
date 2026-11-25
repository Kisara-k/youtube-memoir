import type { Job, RuleNode } from '../api/types'

export const KIND_LABEL: Record<string, string> = {
  import: 'Import', details: 'Details download', images: 'Image download', rebuild: 'Rebuild history', reparse: 'Re-read import',
  refresh: 'Details download', archive_images: 'Image download',
}

export const isActive = (j: Job) => j.state === 'running' || j.state === 'queued'

/** Top-level rules are always edited as a group so conditions can be added. */
export const wrapRule = (n: RuleNode): RuleNode => ('op' in n && n.op !== 'not' ? n : { op: 'any', items: [n] })
