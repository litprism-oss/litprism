import { ProjectCard, ProjectCardSkeleton } from '@/components/projects/ProjectCard'
import type { ProjectOut } from '@/lib/types'

const GRID = 'grid gap-4 sm:grid-cols-2 xl:grid-cols-3'

export function ProjectGrid({
  projects,
  isLoading,
}: {
  projects: ProjectOut[]
  isLoading: boolean
}) {
  if (isLoading) {
    return (
      <div className={GRID} role="status" aria-label="Loading your reviews">
        {[0, 1, 2].map((i) => (
          <ProjectCardSkeleton key={i} />
        ))}
      </div>
    )
  }

  return (
    <ul className={GRID}>
      {projects.map((project) => (
        <li key={project.id}>
          <ProjectCard project={project} />
        </li>
      ))}
    </ul>
  )
}
