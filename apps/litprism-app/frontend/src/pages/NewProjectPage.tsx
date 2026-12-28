import { PageHeader } from '@/components/common/PageHeader'
import { NewProjectForm } from '@/components/projects/NewProjectForm'

export function NewProjectPage() {
  return (
    <div>
      <PageHeader
        title="New review"
        back={{ label: 'Your reviews', to: '/' }}
        description="Three short steps. You can change everything later."
      />
      <NewProjectForm />
    </div>
  )
}
