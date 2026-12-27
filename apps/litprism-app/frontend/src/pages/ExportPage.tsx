import { useParams } from 'react-router-dom'
import { useProjects } from '@/hooks/useProjects'
import { PageHeader } from '@/components/common/PageHeader'
import { ExportPanel } from '@/components/export/ExportPanel'

export function ExportPage() {
  const { projectId = '' } = useParams()
  const { data: projects } = useProjects()
  const project = projects?.find((p) => p.id === projectId)

  return (
    <div className="max-w-2xl">
      <PageHeader
        title="Export"
        description="Download your references and the reports that go with your review."
      />
      <ExportPanel projectId={projectId} projectName={project?.name} />
    </div>
  )
}
