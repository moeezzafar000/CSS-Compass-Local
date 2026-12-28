import { Link } from 'react-router'

import type { Lecture } from '@/api/lectures'

import { detailLine } from './format'
import { PlayIcon } from './PlayIcon'

export function LectureCard({ lecture }: { lecture: Lecture }) {
  return (
    <li className="flex">
      <Link
        to={`/lectures/${lecture.id}`}
        className="flex w-full flex-col overflow-hidden rounded-md border border-line bg-surface hover:border-edge"
      >
        <div className="relative flex aspect-video overflow-hidden items-center justify-center bg-[#183d32]">
          {lecture.youtube_video_id && (
            <img
              loading="lazy"
              referrerPolicy="no-referrer"
              alt=""
              src={'https://i.ytimg.com/vi/' + lecture.youtube_video_id + '/hqdefault.jpg'}
              onError={(event) => {
                event.currentTarget.hidden = true
              }}
              className="absolute inset-0 h-full w-full object-cover opacity-70"
            />
          )}
          <span className="relative rounded-full bg-black/40">
            <PlayIcon size={64} />
          </span>
        </div>
        <div className="space-y-1.5 px-5 pt-4 pb-4">
          <h3>{lecture.title}</h3>
          <p className="text-[13px] text-muted">{detailLine(lecture)}</p>
          {lecture.channel && <p className="text-[13px] text-muted">{lecture.channel}</p>}
        </div>
      </Link>
    </li>
  )
}
