import { Link } from 'react-router'

import { PublicLayout } from '@/components/layout/PublicLayout'
import { buttonClass } from '@/components/ui/buttonClass'
import { Card } from '@/components/ui/Card'

const SUBJECTS = [
  'English Essay',
  'Précis and Composition',
  'General Science and Ability',
  'Current Affairs',
  'Pakistan Affairs',
  'Islamic Studies',
]

const FEATURES = [
  {
    title: 'Study library',
    text: 'Notes, past papers, books and lectures for the compulsory subjects, each with its source.',
  },
  {
    title: 'Timed practice',
    text: 'MCQ quizzes and written questions with a timer, saved as you go.',
  },
  {
    title: 'Written-answer feedback',
    text: 'Compare passages from your answer with sourced reading, then request a review and revise.',
  },
  {
    title: 'Topic trends',
    text: 'See which topics come up most often in past papers, and how recently.',
  },
  {
    title: 'What to study next',
    text: 'Recommendations and progress charts built from your own marked practice.',
  },
  {
    title: 'Current affairs',
    text: 'Explore current affairs readings and any news items released by the editorial team.',
  },
]

const STEPS = [
  { title: 'Create an account', text: 'Pick your target exam year and optional subjects.' },
  {
    title: 'Study and practise',
    text: 'Read by subject and topic, then take a quiz or answer a question.',
  },
  {
    title: 'Review and repeat',
    text: 'Read your feedback, check your progress and follow the next steps.',
  },
]

/** Public landing page at "/" for visitors who are not signed in. */
export function LandingPage() {
  return (
    <PublicLayout>
      <section className="border-b border-line">
        <div className="mx-auto max-w-6xl space-y-6 px-6 py-12 md:px-10">
          <p className="eyebrow">CSS Compass AI</p>
          <h1 className="max-w-3xl text-5xl">Prepare for all six CSS compulsory papers.</h1>
          <p className="max-w-2xl text-lg text-muted">
            Read a past paper, practise under time and use feedback on your own words to plan your
            next revision.
          </p>
          <div className="flex flex-wrap gap-3">
            <Link to="/register" className={buttonClass('primary')}>
              Create a free account
            </Link>
            <Link to="/login" className={buttonClass('secondary')}>
              Sign in
            </Link>
          </div>
        </div>
      </section>

      <section
        aria-labelledby="features"
        className="mx-auto max-w-6xl space-y-6 px-6 py-16 md:px-10"
      >
        <h2 id="features">What you can do</h2>
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {FEATURES.map((f) => (
            <Card key={f.title} className="space-y-2">
              <h3>{f.title}</h3>
              <p className="text-muted">{f.text}</p>
            </Card>
          ))}
        </div>
      </section>

      <section aria-labelledby="subjects" className="bg-sage">
        <div className="mx-auto max-w-6xl space-y-4 px-6 py-16 md:px-10">
          <h2 id="subjects">The six compulsory subjects</h2>
          <ul className="flex flex-wrap gap-2">
            {SUBJECTS.map((s) => (
              <li
                key={s}
                className="rounded-md border border-line bg-surface px-3 py-1.5 text-[15px] text-heading"
              >
                {s}
              </li>
            ))}
          </ul>
          <p className="max-w-2xl text-muted">
            Essay and précis get word-count and structure checks, outlines and reference material,
            never an automatic grade.
          </p>
        </div>
      </section>

      <section aria-labelledby="how" className="mx-auto max-w-6xl space-y-6 px-6 py-16 md:px-10">
        <h2 id="how">How it works</h2>
        <ol className="grid gap-4 md:grid-cols-3">
          {STEPS.map((step, i) => (
            <li key={step.title} className="space-y-1">
              <p className="font-display text-3xl text-brass-text">{i + 1}</p>
              <h3>{step.title}</h3>
              <p className="text-muted">{step.text}</p>
            </li>
          ))}
        </ol>
        <Link to="/register" className={buttonClass('primary')}>
          Get started
        </Link>
      </section>
    </PublicLayout>
  )
}
