import { Button } from '@/components/ui/Button'
import { TextAreaField } from '@/components/ui/TextAreaField'
import { TextField } from '@/components/ui/TextField'

import {
  CRITERIA_MAX,
  blankCriterion,
  isSemantic,
  withMax,
  type CriterionValue,
  type RubricValues,
} from './rubricValues'
import type { Errors } from './validation'

export function CriteriaEditor({
  values,
  errors,
  onChange,
}: {
  values: RubricValues
  errors: Errors
  onChange: (criteria: CriterionValue[]) => void
}) {
  const { criteria } = values
  const required = !isSemantic(values.question_type)
  const update = (i: number, next: CriterionValue) =>
    onChange(criteria.map((c, at) => (at === i ? next : c)))

  return (
    <fieldset className="space-y-4">
      <legend className="text-[15px] font-medium text-ink">
        Human criteria {required ? '(required, marked by a reviewer)' : '(optional)'}
      </legend>
      {errors.criteria && (
        <p role="alert" className="text-[13px] text-error">
          {errors.criteria}
        </p>
      )}
      {criteria.map((criterion, i) => {
        const n = i + 1
        const error = (field: string) => errors[`criteria.${i}.${field}`]
        return (
          <div key={criterion.id} className="space-y-3 rounded-md border border-line p-4">
            <div className="flex items-center justify-between">
              <h3 className="text-base font-semibold">Criterion {n}</h3>
              <Button
                type="button"
                variant="secondary"
                aria-label={`Remove criterion ${n}`}
                onClick={() => onChange(criteria.filter((_, at) => at !== i))}
              >
                Remove
              </Button>
            </div>
            <div className="grid gap-3 sm:grid-cols-[1fr_8rem]">
              <TextField
                label={`Criterion ${n} name`}
                value={criterion.name}
                error={error('name')}
                onChange={(e) => update(i, { ...criterion, name: e.target.value })}
              />
              <TextField
                label={`Criterion ${n} max marks`}
                inputMode="numeric"
                hint="1 to 10"
                value={criterion.max}
                error={error('max')}
                onChange={(e) => update(i, withMax(criterion, e.target.value))}
              />
            </div>
            {error('anchors') && <p className="text-[13px] text-error">{error('anchors')}</p>}
            {Number.isInteger(Number(criterion.max)) &&
              Number(criterion.max) >= 1 &&
              Number(criterion.max) <= 10 &&
              criterion.anchors.map((text, score) => (
                <TextAreaField
                  key={score}
                  label={`Criterion ${n} score ${score}`}
                  rows={2}
                  value={text}
                  onChange={(e) =>
                    update(i, {
                      ...criterion,
                      anchors: criterion.anchors.map((a, at) =>
                        at === score ? e.target.value : a,
                      ),
                    })
                  }
                />
              ))}
          </div>
        )
      })}
      <Button
        type="button"
        variant="secondary"
        disabled={criteria.length >= CRITERIA_MAX}
        onClick={() => onChange([...criteria, blankCriterion(values)])}
      >
        Add criterion
      </Button>
    </fieldset>
  )
}
