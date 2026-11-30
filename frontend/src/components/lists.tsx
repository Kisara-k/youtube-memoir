import { Link } from 'react-router'
import type { Archived, Segment } from '../api/types'
import { useAccounts } from '../state/queries'
import { AccountDot, Availability, Changed, Thumb } from './ui'

/** Account dots with the names in a tooltip, in the user's account order. */
export function AccountMarks({ ids, names = false }: { ids: number[]; names?: boolean }) {
  const { labelFor, positionOf } = useAccounts()
  const sorted = [...ids].sort((a, b) => positionOf(a) - positionOf(b))
  return (
    <span className="account-marks" data-tooltip={names ? undefined : sorted.map(labelFor).join(', ')}>
      {sorted.map((id) => <AccountDot key={id} id={id} />)}
      {names && sorted.map(labelFor).join(', ')}
    </span>
  )
}

/** A video in a list row: thumbnail, title (or that it is not downloaded yet) and channel. */
export function ListVideoCell({ videoId, title, channel, availability, titleChanged, archived, search, sub }: {
  videoId: string; title: string | null; channel: string | null; availability?: string; titleChanged?: boolean
  archived?: Archived; search: string; sub?: string | null
}) {
  return (
    <Link to={`/videos/${videoId}${search}`} className="cell-video">
      <Thumb videoId={videoId} archived={archived} />
      <span className="text">
        <span className={title ? 't' : 't muted'}>{title ?? 'Title not downloaded yet'}</span>
        <span className="c">{sub ?? channel ?? videoId}</span>
      </span>
      {availability && <Availability value={availability} />}
      {titleChanged && <Changed label="Title changed" />}
    </Link>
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
