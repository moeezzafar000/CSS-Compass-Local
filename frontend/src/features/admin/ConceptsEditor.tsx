import { CAUTION_KINDS, type CautionKind } from '@/api/admin'
import { Button } from '@/components/ui/Button'
import { SelectField } from '@/components/ui/SelectField'
import { TextAreaField } from '@/components/ui/TextAreaField'
import { TextField } from '@/components/ui/TextField'

import { choices } from './format'
import { PickMany } from './pickers'
import {
  CONCEPTS_MAX,
  CONCEPTS_MIN,
  RULES_MAX,
  blankConcept,
  blankRule,
  type ConceptValue,
  type RubricValues,
} from './rubricValues'
import type { Names } from './useNames'
import { parseList, type Errors } from './validation'

export function ConceptsEditor({
  values,
  resources,
  errors,
  onChange,
}: {
  values: RubricValues
  /** The subject's published study material. */
  resources: Names
  errors: Errors
  onChange: (concepts: ConceptValue[]) => void
}) {
  const { concepts } = values
  const update = (i: number, patch: Partial<ConceptValue>) =>
    onChange(concepts.map((c, at) => (at === i ? { ...c, ...patch } : c)))

  return (
    <fieldset className="space-y-4">
      <legend className="text-[15px] font-medium text-ink">
        Concepts ({concepts.length} of {CONCEPTS_MIN} to {CONCEPTS_MAX})
      </legend>
      <p className="text-[13px] text-muted">
        What a good answer should say. Weights need not add up to 1.
      </p>
      {errors.concepts && (
        <p role="alert" className="text-[13px] text-error">
          {errors.concepts}
        </p>
      )}
      {concepts.map((concept, i) => {
        const n = i + 1
        const error = (field: string) => errors[`concepts.${i}.${field}`]
        return (
          <div key={concept.id} className="space-y-3 rounded-md border border-line p-4">
            <div className="flex items-center justify-between">
              <h3 className="text-base font-semibold">Concept {n}</h3>
              <Button
                type="button"
                variant="secondary"
                aria-label={`Remove concept ${n}`}
                onClick={() => onChange(concepts.filter((_, at) => at !== i))}
              >
                Remove
              </Button>
            </div>
            <TextAreaField
              label={`Concept ${n} expected point`}
              rows={2}
              value={concept.description}
              error={error('description')}
              onChange={(e) => update(i, { description: e.target.value })}
            />
            <TextAreaField
              label={`Concept ${n} aliases`}
              hint="One per line, 1 to 10. Short sentences of the expected point work best."
              rows={3}
              value={concept.aliases}
              error={error('aliases')}
              onChange={(e) => update(i, { aliases: e.target.value })}
            />
            <div className="grid gap-3 sm:grid-cols-2">
              <TextField
                label={`Concept ${n} weight`}
                inputMode="decimal"
                value={concept.weight}
                error={error('weight')}
                onChange={(e) => update(i, { weight: e.target.value })}
              />
              <PickMany
                label={`Concept ${n} study resources`}
                list={resources}
                selected={parseList(concept.resource_ids)}
                unknown="Study material not in this list"
                empty={
                  values.subject_id
                    ? 'No published study material for this subject.'
                    : 'Choose a subject first.'
                }
                hint="Optional, up to 5."
                error={error('resource_ids')}
                onChange={(ids) => update(i, { resource_ids: ids.join(', ') })}
              />
            </div>
            {concept.rules.map((rule, j) => (
              <div key={rule.id} className="flex flex-wrap items-start gap-2">
                <SelectField
                  label={`Concept ${n} caution rule ${j + 1} kind`}
                  options={choices(CAUTION_KINDS)}
                  value={rule.kind}
                  onChange={(e) =>
                    update(i, {
                      rules: concept.rules.map((r, at) =>
                        at === j ? { ...r, kind: e.target.value as CautionKind } : r,
                      ),
                    })
                  }
                />
                <div className="min-w-48 flex-1">
                  <TextField
                    label={`Concept ${n} caution rule ${j + 1} phrase`}
                    value={rule.phrase}
                    onChange={(e) =>
                      update(i, {
                        rules: concept.rules.map((r, at) =>
                          at === j ? { ...r, phrase: e.target.value } : r,
                        ),
                      })
                    }
                  />
                </div>
                <Button
                  type="button"
                  variant="secondary"
                  className="mt-[1.625rem]"
                  aria-label={`Remove concept ${n} caution rule ${j + 1}`}
                  onClick={() => update(i, { rules: concept.rules.filter((_, at) => at !== j) })}
                >
                  Remove
                </Button>
              </div>
            ))}
            {error('rules') && <p className="text-[13px] text-error">{error('rules')}</p>}
            <Button
              type="button"
              variant="secondary"
              disabled={concept.rules.length >= RULES_MAX}
              onClick={() => update(i, { rules: [...concept.rules, blankRule(values)] })}
            >
              Add caution rule to concept {n}
            </Button>
          </div>
        )
      })}
      <Button
        type="button"
        variant="secondary"
        disabled={concepts.length >= CONCEPTS_MAX}
        onClick={() => onChange([...concepts, blankConcept(values)])}
      >
        Add concept
      </Button>
    </fieldset>
  )
}
