import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Check, Circle } from 'lucide-react'
import {
  hasCompared,
  isGuideDismissed,
  sampleGuideSteps,
  setGuideDismissed,
} from '@/lib/sample'
import type { ProjectOut } from '@/lib/types'
import { Button } from '@/components/ui/button'

const ACTIONS: Record<string, { label: string; path: string; hint: string }> = {
  criteria: {
    label: 'Open the criteria',
    path: 'criteria',
    hint: 'Already filled in from the published review. You can edit them.',
  },
  screen: {
    label: 'Go to screening',
    path: 'screening',
    hint: 'The AI checks each abstract against the criteria. It asks you to confirm first.',
  },
  compare: {
    label: 'Open the comparison',
    path: 'label-check',
    hint: 'See how many of the 29 relevant records the AI kept. Available once screening has results.',
  },
}

/** Three-step guide on the Overview of a sample review. Dismissible per review. */
export function SampleGuide({ project }: { project: ProjectOut }) {
  const [dismissed, setDismissed] = useState(() => isGuideDismissed(project.id))
  const steps = sampleGuideSteps({
    hasCriteria: project.has_criteria,
    screenedCount: project.screened_count,
    compared: hasCompared(project.id),
  })

  if (dismissed) {
    return (
      <div className="mb-6">
        <Button
          variant="ghost"
          className="min-h-11"
          onClick={() => {
            setGuideDismissed(project.id, false)
            setDismissed(false)
          }}
        >
          Show the sample guide
        </Button>
      </div>
    )
  }

  return (
    <section
      aria-labelledby="sample-guide"
      className="mb-6 rounded-xl border border-line bg-surface p-5"
    >
      <div className="mb-3 flex items-start justify-between gap-3">
        <div>
          <h2 id="sample-guide" className="text-base font-semibold text-ink">
            Sample guide: three steps
          </h2>
          <p className="text-[13px] text-text-2">
            Practice review with 150 real records. Take your time, nothing here is final.
          </p>
        </div>
        <Button
          variant="ghost"
          className="min-h-11"
          onClick={() => {
            setGuideDismissed(project.id, true)
            setDismissed(true)
          }}
        >
          Hide guide
        </Button>
      </div>
      <ol className="space-y-3">
        {steps.map((step, i) => {
          const action = ACTIONS[step.key]
          return (
            <li key={step.key} className="flex flex-wrap items-center gap-3">
              {step.done ? (
                <Check className="size-5 shrink-0 text-include-fg" aria-hidden="true" />
              ) : (
                <Circle className="size-5 shrink-0 text-text-2" aria-hidden="true" />
              )}
              <div className="min-w-0 flex-1">
                <p className="font-medium text-ink">
                  {i + 1}. {step.title}
                  <span className="sr-only">{step.done ? ' (done)' : ' (to do)'}</span>
                </p>
                <p className="text-[13px] text-text-2">{action.hint}</p>
              </div>
              <Button asChild variant="outline" className="min-h-11">
                <Link to={`/projects/${project.id}/${action.path}`}>{action.label}</Link>
              </Button>
            </li>
          )
        })}
      </ol>
    </section>
  )
}
