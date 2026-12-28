import { useNavigate } from 'react-router-dom'
import { toast } from 'sonner'
import { useCreateSampleProject, useProjects } from '@/hooks/useProjects'
import { sampleCardState } from '@/lib/sample'
import { Button } from '@/components/ui/button'

/** One click to a ready-made practice review: 150 real records, criteria filled in. */
export function SampleReviewCard() {
  const navigate = useNavigate()
  const { data: projects } = useProjects()
  const create = useCreateSampleProject()
  const state = sampleCardState(projects)

  function open(fresh: boolean) {
    create.mutate(
      { fresh },
      {
        onSuccess: (project) => navigate(`/projects/${project.id}`),
        onError: (err) => toast.error(err.message),
      },
    )
  }

  const existing = state.kind === 'existing'
  return (
    <section aria-labelledby="sample-heading" className="rounded-xl border border-line bg-surface p-4">
      <h2 id="sample-heading" className="mb-1 text-base font-semibold text-ink">
        New to systematic reviews? Try a sample review
      </h2>
      <p className="mb-3 text-text-2">
        150 real records from a published review on Wilson disease therapies, with the review
        authors&apos; decisions. The records and criteria are already filled in, so you can try
        screening and see how the AI compares with the authors. Nothing to download or upload.
      </p>
      <div className="flex flex-wrap items-center gap-3">
        <Button
          className="min-h-11"
          disabled={create.isPending}
          onClick={() => open(false)}
        >
          {create.isPending
            ? 'Opening…'
            : existing
              ? 'Continue the sample review'
              : 'Open the sample review'}
        </Button>
        {existing && (
          <Button
            variant="ghost"
            className="min-h-11"
            disabled={create.isPending}
            onClick={() => open(true)}
          >
            Start over
          </Button>
        )}
      </div>
    </section>
  )
}
