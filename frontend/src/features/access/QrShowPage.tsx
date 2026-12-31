/** QR Oluştur — /qr-olustur (P3-K4). A signed QR for the gate camera, renewed every 30 seconds. */
import { useQuery } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { ApiError } from '../../shared/api/client'
import { Card } from '../../shared/ui/Card'
import { Page } from '../../shared/ui/Page'
import { ErrorState, Skeleton } from '../../shared/ui/States'
import { accessApi, accessKeys } from './api'
import styles from './Access.module.css'
import { QrImage } from './QrImage'

/** Renewed a little early, so the code on the screen is always valid. */
const EARLY_SECONDS = 2

export function QrShowPage() {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 500)
    return () => window.clearInterval(timer)
  }, [])

  const qr = useQuery({
    queryKey: accessKeys.myQr,
    queryFn: ({ signal }) => accessApi.myQr(signal),
    staleTime: 0,
    gcTime: 0,
    refetchInterval: ({ state }) => ((state.data?.expires_in ?? 30) - EARLY_SECONDS) * 1000,
    // Phones stop the page while it is in the background: renew when it comes back.
    refetchOnWindowFocus: 'always',
  })
  const secondsLeft = qr.data
    ? Math.min(qr.data.expires_in, Math.ceil(qr.data.expires_in - (now - qr.dataUpdatedAt) / 1000))
    : 0

  let body
  if (qr.data && secondsLeft > 0) {
    body = (
      <>
        <p>
          Bu kodu kapıdaki kameraya gösterin. Ekran parlaklığını artırmak okumayı kolaylaştırır.
        </p>
        <QrImage svg={qr.data.svg} alt="Kapıdaki kameraya gösterilecek QR kodunuz" />
        <p className={styles.countdown}>
          Kod {secondsLeft} saniye geçerli, kendiliğinden yenilenir.
        </p>
      </>
    )
  } else if (qr.isError) {
    body = (
      <ErrorState title="QR oluşturulamadı" onRetry={() => void qr.refetch()}>
        {qr.error instanceof ApiError ? qr.error.message : undefined}
      </ErrorState>
    )
  } else {
    body = <Skeleton lines={5} label="QR hazırlanıyor" />
  }

  return (
    <Page title="QR Oluştur" breadcrumb={[{ label: 'QR Oluştur' }]}>
      <Card>
        <div className={styles.center}>{body}</div>
      </Card>
    </Page>
  )
}
