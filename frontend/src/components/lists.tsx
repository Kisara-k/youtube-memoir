import type { Segment } from '../api/types'
import { useAccounts } from '../state/queries'
import { AccountDot } from './ui'

/** Account dots with the names in a tooltip, in the user's account order. */
export function AccountMarks({ ids, names = false }: { ids: number[]; names?: boolean }) {
  const { labelFor, positionOf } = useAccounts()
  const sorted = [...ids].sort((a, b) => positionOf(a) - positionOf(b))
  return (
    <span className="account-marks" data-tooltip={names ? undefined : sorted.map(labelFor).join(', ')}>
      {sorted.map((id) => <AccountDot key={id} id={id} />)}
      {names && <span className="truncate">{sorted.map(labelFor).join(', ')}</span>}
    </span>
  )
}

/** Comment and chat text as Takeout stores it: mentions, links and video times stay links. */
export function RichText({ segments, fallback }: { segments: Segment[]; fallback?: string }) {
  if (!segments.length) return <>{fallback}</>
  return <>{segments.map((s, i) => {
    const text = s.text ?? ''
    if (s.videoLink?.externalVideoId) {
      const t = s.videoLink.startTimeSeconds ? `&t=${s.videoLink.startTimeSeconds}s` : ''
      return <a key={i} href={`https://www.youtube.com/watch?v=${s.videoLink.externalVideoId}${t}`} target="_blank" rel="noreferrer noopener">{text}</a>
    }
    if (s.link?.linkUrl && /^https?:\/\//i.test(s.link.linkUrl)) {
      return <a key={i} href={s.link.linkUrl} target="_blank" rel="noreferrer noopener">{text}</a>
    }
    if (s.mention?.externalChannelId) {
      return <a key={i} className="mention" href={`https://www.youtube.com/channel/${s.mention.externalChannelId}`} target="_blank" rel="noreferrer noopener">{text}</a>
    }
    if (s.hashtag) return <span key={i} className="hashtag">{text}</span>
    return <span key={i}>{text}</span>
  })}</>
}
