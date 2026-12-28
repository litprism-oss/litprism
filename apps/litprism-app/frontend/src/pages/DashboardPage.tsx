import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, FilePlus2, Plus, SearchX } from 'lucide-react'
import { useProjects } from '@/hooks/useProjects'
import { ProjectGrid } from '@/components/projects/ProjectGrid'
import { PageHeader } from '@/components/common/PageHeader'
import { EmptyState } from '@/components/common/EmptyState'
import { Banner } from '@/components/common/Banner'
import { SampleReviewCard } from '@/components/projects/SampleReviewCard'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'

type Sort = 'newest' | 'oldest' | 'name'

const SORTS: { value: Sort; label: string }[] = [
  { value: 'newest', label: 'Newest first' },
  { value: 'oldest', label: 'Oldest first' },
  { value: 'name', label: 'Name A–Z' },
]

export function DashboardPage() {
  const { data: projects, isLoading, isError, refetch } = useProjects()
  const [query, setQuery] = useState('')
  const [sort, setSort] = useState<Sort>('newest')

  const shown = useMemo(() => {
    const q = query.trim().toLowerCase()
    const list = (projects ?? []).filter((p) => p.name.toLowerCase().includes(q))
    return list.sort((a, b) => {
      if (sort === 'name') return a.name.localeCompare(b.name)
      const diff = new Date(a.created_at).getTime() - new Date(b.created_at).getTime()
      return sort === 'newest' ? -diff : diff
    })
  }, [projects, query, sort])

  const newReview = (
    <Button asChild size="lg">
      <Link to="/projects/new">
        <Plus aria-hidden="true" />
        New review
      </Link>
    </Button>
  )

  return (
    <div>
      <PageHeader title="Your reviews" actions={newReview} />

      {isError ? (
        <Banner
          tone="error"
          title="We couldn't load your reviews"
          action={
            <Button variant="outline" onClick={() => void refetch()}>
              Try again
            </Button>
          }
        >
          Nothing was lost. Check your connection and try again.
        </Banner>
      ) : !isLoading && (projects?.length ?? 0) === 0 ? (
        <div className="space-y-4">
          <EmptyState
            icon={FilePlus2}
            title="Start your first review"
            description="Tell LitPrism your question and it drafts the eligibility criteria for you. Then you find articles, screen them and report."
            actions={newReview}
          />
          <SampleReviewCard />
        </div>
      ) : (
        <>
          <div className="mb-5 flex flex-col gap-3 sm:flex-row">
            <div className="flex-1">
              <label htmlFor="review-search" className="sr-only">
                Search your reviews by name
              </label>
              <Input
                id="review-search"
                type="search"
                placeholder="Search your reviews"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                className="h-11"
              />
            </div>
            <div>
              <label htmlFor="review-sort" className="sr-only">
                Sort reviews
              </label>
              <select
                id="review-sort"
                value={sort}
                onChange={(e) => setSort(e.target.value as Sort)}
                className="h-11 w-full rounded-md border border-input bg-surface px-3 text-sm focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none sm:w-44"
              >
                {SORTS.map((s) => (
                  <option key={s.value} value={s.value}>
                    {s.label}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {!isLoading && shown.length === 0 ? (
            <EmptyState
              icon={SearchX}
              title="No review matches that name"
              description={`Nothing is called “${query.trim()}”. Check the spelling or clear the search.`}
              actions={
                <Button variant="outline" onClick={() => setQuery('')}>
                  Clear search
                </Button>
              }
            />
          ) : (
            <ProjectGrid projects={shown} isLoading={isLoading} />
          )}

          {!isLoading && (
            <div className="mt-8 space-y-4">
              <SampleReviewCard />
              <Link
                to="/benchmarks"
                className="flex min-h-11 items-center justify-between rounded-xl border border-line bg-surface px-4 text-ink hover:border-line-strong focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
              >
                <span>Try a benchmark: how well does the AI screen?</span>
                <ArrowRight className="size-4" aria-hidden="true" />
              </Link>
            </div>
          )}
        </>
      )}
    </div>
  )
}
