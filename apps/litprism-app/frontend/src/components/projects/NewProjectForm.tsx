import { useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { toast } from 'sonner'
import { Plus, X } from 'lucide-react'
import { useCreateReview } from '@/hooks/useProjects'
import { StepIndicator } from '@/components/common/StepIndicator'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import { draftCriteria } from '@/lib/draftCriteria'
import { REVIEW_TYPES } from '@/lib/reviewTypes'
import { cn } from '@/lib/utils'
import type { ReviewType } from '@/lib/types'

const STEPS = ['Review', 'Question (PICO)', 'Draft criteria']

function Field({
  id,
  label,
  hint,
  children,
}: {
  id: string
  label: string
  hint?: string
  children: React.ReactNode
}) {
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className="text-[13px] font-medium text-ink">
        {label}
      </label>
      {children}
      {hint && (
        <p id={`${id}-hint`} className="text-xs text-text-2">
          {hint}
        </p>
      )}
    </div>
  )
}

function CriteriaEditor({
  title,
  idPrefix,
  items,
  onChange,
}: {
  title: string
  idPrefix: string
  items: string[]
  onChange: (next: string[]) => void
}) {
  const refs = useRef<(HTMLInputElement | null)[]>([])
  return (
    <fieldset className="rounded-lg border border-line p-3">
      <legend className="px-1 text-[13px] font-semibold text-ink">{title}</legend>
      {items.length === 0 && <p className="mb-2 text-[13px] text-text-2">None yet.</p>}
      <ul className="space-y-2">
        {items.map((text, i) => (
          <li key={i} className="flex items-center gap-2">
            <label htmlFor={`${idPrefix}-${i}`} className="sr-only">
              {title} {i + 1}
            </label>
            <Input
              id={`${idPrefix}-${i}`}
              ref={(el) => {
                refs.current[i] = el
              }}
              value={text}
              onChange={(e) => onChange(items.map((t, j) => (j === i ? e.target.value : t)))}
              className="h-11"
            />
            <Button
              type="button"
              variant="ghost"
              size="icon"
              className="size-11 shrink-0"
              aria-label={`Remove ${title.toLowerCase()} ${i + 1}`}
              onClick={() => {
                onChange(items.filter((_, j) => j !== i))
                // Keep focus in the list instead of dropping it to the page.
                setTimeout(() => refs.current[Math.max(0, i - 1)]?.focus(), 0)
              }}
            >
              <X aria-hidden="true" />
            </Button>
          </li>
        ))}
      </ul>
      <Button
        type="button"
        variant="ghost"
        className="mt-2 min-h-9"
        onClick={() => {
          onChange([...items, ''])
          setTimeout(() => refs.current[items.length]?.focus(), 0)
        }}
      >
        <Plus aria-hidden="true" />
        Add a rule
      </Button>
    </fieldset>
  )
}

export function NewProjectForm() {
  const navigate = useNavigate()
  const { mutateAsync: createReview, isPending } = useCreateReview()

  const [step, setStep] = useState(1)
  const [name, setName] = useState('')
  const [reviewType, setReviewType] = useState<ReviewType>('systematic')
  const [question, setQuestion] = useState('')
  const [population, setPopulation] = useState('')
  const [intervention, setIntervention] = useState('')
  const [comparison, setComparison] = useState('')
  const [outcome, setOutcome] = useState('')
  const [designs, setDesigns] = useState('')
  const [inclusion, setInclusion] = useState<string[]>([])
  const [exclusion, setExclusion] = useState<string[]>([])

  function goToCriteria() {
    // Draft from the PICO each time the user arrives, so going back and forth stays in sync.
    const draft = draftCriteria({
      population,
      intervention,
      comparison,
      outcome,
      studyDesigns: designs,
    })
    setInclusion(draft.inclusion)
    setExclusion(draft.exclusion)
    setStep(3)
  }

  async function create(withCriteria: boolean) {
    const picoLines = [
      population && `Population: ${population.trim()}`,
      intervention && `Intervention: ${intervention.trim()}`,
      comparison && `Comparison: ${comparison.trim()}`,
      outcome && `Outcome: ${outcome.trim()}`,
      designs && `Study designs: ${designs.trim()}`,
    ].filter(Boolean)
    const keep = (list: string[]) => list.map((t) => t.trim()).filter(Boolean)

    try {
      const { project, criteriaError } = await createReview({
        project: {
          name: name.trim(),
          review_type: reviewType,
          research_question: question.trim() || undefined,
          description: picoLines.length ? picoLines.join('\n') : undefined,
        },
        criteria:
          withCriteria && (keep(inclusion).length || keep(exclusion).length)
            ? { inclusion: keep(inclusion), exclusion: keep(exclusion) }
            : undefined,
      })
      if (criteriaError) {
        toast.error(
          `Your review was created, but the criteria were not saved (${criteriaError}). Add them on the Criteria page.`,
        )
      }
      navigate(`/projects/${project.id}`)
    } catch (err) {
      toast.error(
        `We couldn't create your review: ${err instanceof Error ? err.message : 'unknown error'}. Nothing was saved. Try again.`,
      )
    }
  }

  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_320px]">
      <div className="rounded-xl border border-line bg-surface p-5 sm:p-6">
        <StepIndicator steps={STEPS} current={step} />

        {step === 1 && (
          <form
            className="space-y-5"
            onSubmit={(e) => {
              e.preventDefault()
              if (name.trim()) setStep(2)
            }}
          >
            <h2 className="text-lg font-semibold text-ink">Name your review</h2>
            <Field id="review-name" label="Name">
              <Input
                id="review-name"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="e.g. Probiotics in Crohn's disease"
                required
                autoFocus
                className="h-11"
              />
            </Field>

            <fieldset>
              <legend className="mb-2 text-[13px] font-medium text-ink">What kind of review?</legend>
              <div className="grid gap-2" role="radiogroup">
                {REVIEW_TYPES.map((t) => (
                  <label
                    key={t.value}
                    className={cn(
                      'flex min-h-11 cursor-pointer gap-3 rounded-lg border p-3 has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-ring',
                      reviewType === t.value
                        ? 'border-primary bg-accent'
                        : 'border-line hover:border-line-strong',
                    )}
                  >
                    <input
                      type="radio"
                      name="review-type"
                      value={t.value}
                      checked={reviewType === t.value}
                      onChange={() => setReviewType(t.value)}
                      className="mt-1 accent-primary"
                    />
                    <span>
                      <span className="block font-semibold text-ink">{t.label}</span>
                      <span className="block text-[13px] text-text-2">{t.blurb}</span>
                    </span>
                  </label>
                ))}
              </div>
            </fieldset>

            <Button type="submit" size="lg" disabled={!name.trim()}>
              Next: your question
            </Button>
          </form>
        )}

        {step === 2 && (
          <form
            className="space-y-4"
            onSubmit={(e) => {
              e.preventDefault()
              goToCriteria()
            }}
          >
            <div>
              <h2 className="text-lg font-semibold text-ink">What do you want to find out?</h2>
              <p className="mt-1 text-[13px] text-text-2">
                PICO splits a question into Population, Intervention, Comparison and Outcome. Fill in
                what you know. Everything here is optional, and you can edit it later.
              </p>
            </div>
            <Field id="q" label="Research question">
              <Textarea
                id="q"
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                placeholder="Do probiotics help adults with Crohn's disease stay in remission?"
                rows={3}
                autoFocus
              />
            </Field>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field id="p" label="Population: who?">
                <Input
                  id="p"
                  value={population}
                  onChange={(e) => setPopulation(e.target.value)}
                  placeholder="adults with Crohn's disease"
                  className="h-11"
                />
              </Field>
              <Field id="i" label="Intervention: what is done?">
                <Input
                  id="i"
                  value={intervention}
                  onChange={(e) => setIntervention(e.target.value)}
                  placeholder="probiotic supplements"
                  className="h-11"
                />
              </Field>
              <Field id="c" label="Comparison: compared with?">
                <Input
                  id="c"
                  value={comparison}
                  onChange={(e) => setComparison(e.target.value)}
                  placeholder="placebo"
                  className="h-11"
                />
              </Field>
              <Field id="o" label="Outcome: what is measured?">
                <Input
                  id="o"
                  value={outcome}
                  onChange={(e) => setOutcome(e.target.value)}
                  placeholder="remission"
                  className="h-11"
                />
              </Field>
            </div>
            <Field id="d" label="Study designs (optional)">
              <Input
                id="d"
                value={designs}
                onChange={(e) => setDesigns(e.target.value)}
                placeholder="randomised controlled trials"
                className="h-11"
              />
            </Field>
            <div className="flex flex-wrap gap-2">
              <Button type="button" variant="outline" size="lg" onClick={() => setStep(1)}>
                Back
              </Button>
              <Button type="submit" size="lg">
                Next: draft criteria
              </Button>
            </div>
          </form>
        )}

        {step === 3 && (
          <form
            className="space-y-4"
            onSubmit={(e) => {
              e.preventDefault()
              void create(true)
            }}
          >
            <div>
              <h2 className="text-lg font-semibold text-ink">Check your eligibility criteria</h2>
              <p className="mt-1 text-[13px] text-text-2">
                We drafted these from your question. Each article is checked against every rule, so
                edit them until they say exactly what you mean.
              </p>
            </div>
            <CriteriaEditor
              title="Include if"
              idPrefix="inc"
              items={inclusion}
              onChange={setInclusion}
            />
            <CriteriaEditor
              title="Exclude if"
              idPrefix="exc"
              items={exclusion}
              onChange={setExclusion}
            />
            <div className="flex flex-wrap items-center gap-2">
              <Button type="button" variant="outline" size="lg" onClick={() => setStep(2)} disabled={isPending}>
                Back
              </Button>
              <Button type="submit" size="lg" disabled={isPending}>
                {isPending ? 'Creating…' : 'Create review'}
              </Button>
              <Button
                type="button"
                variant="ghost"
                size="lg"
                disabled={isPending}
                onClick={() => void create(false)}
              >
                Skip for now
              </Button>
            </div>
          </form>
        )}
      </div>

      <aside className="h-fit rounded-xl border border-line bg-accent-soft p-5">
        <h2 className="mb-2 text-base font-semibold text-ink">Why this first</h2>
        <p className="text-[13px] text-text-2">
          Reviews are more trustworthy when you decide who and what counts <em>before</em> you
          search. The Cochrane Handbook and PRISMA both ask for it. It also means the same rules are
          applied to every article.
        </p>
        <p className="mt-3 text-[13px] text-text-2">
          Nothing is final: you can edit the criteria later, and every version is kept.
        </p>
      </aside>
    </div>
  )
}
