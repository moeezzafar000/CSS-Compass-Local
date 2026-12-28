import { Link } from 'react-router'
import { AppShell } from '@/components/layout/AppShell'
import { Button } from '@/components/ui/Button'
import { PageHeader } from '@/components/ui/PageHeader'
import { SelectField } from '@/components/ui/SelectField'
import { Breadcrumb } from '@/features/lectures/Breadcrumb'
import { useState } from 'react'

import { subjectNameMap } from './format'
import { ResourceList } from './ResourceList'
import { useListParams } from './useListParams'
import { useMaterialList, useSubjects, useTopics } from './useMaterials'

const FIRST_YEAR = 2016

function yearOptions(): { value: string; label: string }[] {
  const latest = new Date().getFullYear()
  const years = Array.from({ length: latest - FIRST_YEAR + 1 }, (_, i) => String(latest - i))
  return [{ value: '', label: 'All years' }, ...years.map((y) => ({ value: y, label: y }))]
}

/** LIB-04 and FR-007: past papers filtered by subject, year and topic. Filters apply on the button. */
export function PastPapersPage() {
  const { params } = useListParams()
  return <Catalogue key={params.toString()} />
}
function Catalogue() {
  const { params, page, update } = useListParams()
  const subject = params.get('subject') ?? ''
  const topic = params.get('topic') ?? ''
  const year = Number(params.get('year')) || undefined
  const subjects = useSubjects()
  const list = useMaterialList({
    type: 'PAPER',
    subject_id: subject || undefined,
    topic_id: topic || undefined,
    year,
    page,
  })
  const [draftSubject, setDraftSubject] = useState(subject)
  const [draftTopic, setDraftTopic] = useState(topic)
  const [draftYear, setDraftYear] = useState(year ? String(year) : '')
  // Topics belong to one subject, so they are offered once a subject is chosen.
  const topics = useTopics(draftSubject)

  return (
    <AppShell>
      <Breadcrumb
        crumbs={[
          { label: 'Library', to: '/study' },
          { label: 'Past papers', to: '/study/past-papers' },
          { label: 'All subjects' },
        ]}
      />
      <PageHeader
        title="Past papers"
        description="Choose a paper to open its PDF. Recent FPSC papers also open from this PC when available. Older copies may come from external archives."
      />
      <Link
        className="text-sm font-medium underline underline-offset-4"
        to="/study/syllabus?paper=alternative"
      >
        Comparative Study of Major Religions · Papers and books
      </Link>
      <form
        className="flex flex-wrap items-end gap-4"
        onSubmit={(event) => {
          event.preventDefault()
          update({ subject: draftSubject, topic: draftSubject ? draftTopic : '', year: draftYear })
        }}
      >
        <div className="w-56">
          <SelectField
            label="Subject"
            value={draftSubject}
            onChange={(event) => {
              setDraftSubject(event.target.value)
              setDraftTopic('')
            }}
            options={[
              { value: '', label: 'All subjects' },
              ...(subjects.data ?? []).map((s) => ({ value: s.id, label: s.name })),
            ]}
          />
        </div>
        <div className="w-64">
          <SelectField
            label="Topic"
            value={draftTopic}
            disabled={!draftSubject}
            onChange={(event) => setDraftTopic(event.target.value)}
            options={[
              { value: '', label: draftSubject ? 'All topics' : 'Choose a subject first' },
              ...(draftSubject ? (topics.data ?? []) : []).map((t) => ({
                value: t.id,
                label: t.name,
              })),
            ]}
          />
        </div>
        <div className="w-36">
          <SelectField
            label="Year"
            value={draftYear}
            onChange={(event) => setDraftYear(event.target.value)}
            options={yearOptions()}
          />
        </div>
        <Button type="submit">Apply filters</Button>
        <Button
          type="button"
          variant="secondary"
          onClick={() => {
            setDraftYear('')
            setDraftSubject('')
            setDraftTopic('')
            update({ subject: '', topic: '', year: '' })
          }}
        >
          Clear filters
        </Button>
      </form>
      <ResourceList
        state={list}
        page={page}
        onPage={(next) => update({ page: next > 1 ? String(next) : '' })}
        empty="No past papers match these filters."
        subjectNames={subjectNameMap(subjects.data)}
        footer="The source for each paper is shown on its page."
      />
    </AppShell>
  )
}
