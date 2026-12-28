import { apiGet } from './client'
export type Pilot = {
  subject_id: string
  subject: string
  question_id: string
  title: string
  kind: string
  year: number | null
  number: number | null
}
type Row = {
  subject: string
  code: string
  years: number[]
  candidate_years: number[]
  missing: number[]
  notes: number
  exercises: number
  mcqs: number
  writing: number
  pilot: number
}
export const inventory = () =>
  apiGet<{ subjects: Row[]; choices: Pilot[]; model_enabled: boolean }>('/practice/inventory')
