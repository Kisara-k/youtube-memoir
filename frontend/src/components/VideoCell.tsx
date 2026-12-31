import { Music2 } from 'lucide-react'
import { Link } from 'react-router'
import type { Archived } from '../api/types'
import { fmtDuration } from '../lib/format'
import { Availability, Changed, Thumb } from './ui'

/** The first column of every video table: thumbnail, title, then channel, length and inline marks. */
export function VideoCell({ videoId, title, channel, durationS, availability, titleChanged, music, archived, search }: {
  videoId: string; title: string | null; channel: string | null; durationS?: number | null; availability?: string
  titleChanged?: boolean; music?: boolean; archived?: Archived; search: string
}) {
  const second = title ? (channel ?? 'Channel unknown') : (channel ?? videoId)
  return (
    <Link to={`/videos/${videoId}${search}`} className="cell-video">
      <Thumb videoId={videoId} archived={archived} />
      <span className="text">
        <span className={`t truncate${title ? '' : ' muted'}`} title={title ?? undefined}>{title ?? 'Title not downloaded yet'}</span>
        <span className="c">
          <span className="c-text truncate">{second}{durationS ? `, ${fmtDuration(durationS)}` : ''}</span>
          {music && <span className="badge mini" title="Music video: played on YouTube Music at least once"><Music2 aria-hidden="true" />Music</span>}
          {availability && <Availability value={availability} />}
          {titleChanged && <Changed label="Title changed" />}
        </span>
      </span>
    </Link>
  )
}

/** A row's video facts as the list endpoints send them. */
export function ListVideo({ row, search, none = 'Not on a video' }: { row: {
  video_id: string | null; video_title: string | null; video_channel_name: string | null; availability: string
  title_changed: boolean; duration_s: number | null; archived?: Archived
}; search: string; none?: string }) {
  if (!row.video_id) return <span className="muted">{none}</span>
  return <VideoCell videoId={row.video_id} title={row.video_title} channel={row.video_channel_name} durationS={row.duration_s}
    availability={row.availability} titleChanged={row.title_changed} archived={row.archived} search={search} />
}
