/** QR Okut — /qr-okut (P3-K4). The member scans the printed gate code with the phone camera. */
import { useMutation } from '@tanstack/react-query'
import { ApiError } from '../../shared/api/client'
import { Button, LinkButton } from '../../shared/ui/Button'
import { Card } from '../../shared/ui/Card'
import { Page } from '../../shared/ui/Page'
import { ErrorState, Skeleton } from '../../shared/ui/States'
import { accessApi, directionLabel } from './api'
import styles from './Access.module.css'
import { QrCamera } from './QrCamera'
import { ScanResultPanel } from './ScanResultPanel'

export function QrScanPage() {
  const scan = useMutation({ mutationFn: accessApi.scanGate })

  let body
  if (scan.isPending) {
    body = <Skeleton lines={3} label="Kod doğrulanıyor" />
  } else if (scan.isError) {
    body = (
      <ErrorState title="Kod doğrulanamadı" onRetry={() => scan.reset()}>
        {scan.error instanceof ApiError ? scan.error.message : undefined}
      </ErrorState>
    )
  } else if (scan.data) {
    const direction = scan.data.direction
    body = (
      <>
        <ScanResultPanel
          result={scan.data}
          acceptedTitle={`${direction ? directionLabel[direction] : 'Geçiş'} onaylandı`}
        />
        <Button onClick={() => scan.reset()}>Yeni kod okut</Button>
      </>
    )
  } else {
    body = (
      <>
        <p>Kapıda asılı QR kodunu kameraya gösterin.</p>
        <QrCamera
          facing="environment"
          onCode={(code) => scan.mutate(code)}
          fallback={
            <>
              <p>Kamerasız da geçebilirsiniz: QR oluşturup kapıdaki kameraya gösterin.</p>
              <LinkButton to="/qr-olustur">QR Oluştur</LinkButton>
            </>
          }
        />
      </>
    )
  }

  return (
    <Page title="QR Okut" breadcrumb={[{ label: 'QR Okut' }]}>
      <Card>
        <div className={styles.center}>{body}</div>
      </Card>
    </Page>
  )
}
