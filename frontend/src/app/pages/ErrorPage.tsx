import { useRouteError } from 'react-router'
import { ApiError } from '../../shared/api/client'
import { Button } from '../../shared/ui/Button'
import { Card } from '../../shared/ui/Card'
import { EmptyState } from '../../shared/ui/States'
import { ErrorIcon } from '../../shared/ui/icons'

/** A page that failed to load or to draw (#178). A server error brings its error number. */
export function ErrorPage() {
  const error = useRouteError()
  return (
    <Card>
      <EmptyState
        role="alert"
        icon={<ErrorIcon />}
        title="Sayfa açılamadı"
        action={<Button onClick={() => window.location.reload()}>Sayfayı Yenile</Button>}
      >
        {error instanceof ApiError
          ? error.message
          : 'Beklenmeyen bir hata oluştu. Sayfayı yenileyin; sorun sürerse yöneticinize bildirin.'}
      </EmptyState>
    </Card>
  )
}
