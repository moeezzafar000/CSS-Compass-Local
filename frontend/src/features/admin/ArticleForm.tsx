import { useState, type FormEvent } from 'react'

import { CATEGORIES, CATEGORY_LABELS, type ArticleCreate, type Category } from '@/api/news'
import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { SelectField } from '@/components/ui/SelectField'
import { TextAreaField } from '@/components/ui/TextAreaField'
import { TextField } from '@/components/ui/TextField'

/** Manual entry: the fallback when the feed is off. The admin writes the summary. */
export function ArticleForm({
  busy,
  errors,
  onSubmit,
  onCancel,
}: {
  busy: boolean
  errors: Record<string, string>
  onSubmit: (body: ArticleCreate) => void
  onCancel: () => void
}) {
  const [values, setValues] = useState({
    title: '',
    summary: '',
    source_name: '',
    source_url: '',
    date: '',
    category: '',
  })
  const set = (name: keyof typeof values) => (e: { target: { value: string } }) =>
    setValues((v) => ({ ...v, [name]: e.target.value }))

  function submit(event: FormEvent) {
    event.preventDefault()
    onSubmit({
      title: values.title,
      summary: values.summary,
      source_name: values.source_name,
      source_url: values.source_url,
      published_at: values.date ? `${values.date}T00:00:00Z` : '',
      categories: values.category ? [values.category as Category] : [],
    })
  }

  return (
    <Card className="space-y-4">
      <h2 className="text-xl">New current-affairs item</h2>
      <p className="text-[15px] text-muted">
        Write a short summary in your own words. Do not paste the article.
      </p>
      <form className="space-y-4" onSubmit={submit} noValidate>
        <TextField
          label="Headline"
          value={values.title}
          onChange={set('title')}
          error={errors.title}
        />
        <TextAreaField
          label="Summary"
          rows={3}
          value={values.summary}
          onChange={set('summary')}
          error={errors.summary}
        />
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField
            label="Source name"
            value={values.source_name}
            onChange={set('source_name')}
            error={errors.source_name}
          />
          <TextField
            label="Source link"
            type="url"
            value={values.source_url}
            onChange={set('source_url')}
            error={errors.source_url}
          />
          <TextField
            label="Source date"
            type="date"
            value={values.date}
            onChange={set('date')}
            error={errors.published_at}
          />
          <SelectField
            label="Category"
            value={values.category}
            onChange={set('category')}
            options={[
              { value: '', label: 'Choose later' },
              ...CATEGORIES.map((c) => ({ value: c, label: CATEGORY_LABELS[c] })),
            ]}
          />
        </div>
        <div className="flex gap-2">
          <Button type="submit" disabled={busy}>
            Save draft
          </Button>
          <Button type="button" variant="secondary" onClick={onCancel}>
            Cancel
          </Button>
        </div>
      </form>
    </Card>
  )
}
