/**
 * Kapı Okuyucu — /kapilar/okuyucu/:facilityId/:direction (P3-K4). A laptop or USB camera at one
 * gate, full screen: reads the member's QR, shows green "Kapı açıldı" or red "Reddedildi" and
 * goes on by itself. It stands in for the turnstile.
 */
import { useMutation, useQuery } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import { useParams } from 'react-router'
import { ApiError } from '../../shared/api/client'
import { Button } from '../../shared/ui/Button'
import { Card } from '../../shared/ui/Card'
import { Page } from '../../shared/ui/Page'
import { EmptyState, ErrorState, Skeleton } from '../../shared/ui/States'
import { accessApi, accessKeys, directionLabel, type AccessDirection, type ScanResult } from './api'
import styles from './Access.module.css'
import { QrCamera } from './QrCamera'
import { ScanResultPanel } from './ScanResultPanel'

const RESULT_MS = 4000

/** High and short = open, low and long = refused. */
function beep(audio: AudioContext | null, accepted: boolean) {
  if (!audio) return
  const tone = audio.createOscillator()
  const volume = audio.createGain()
  volume.gain.value = 0.2
  tone.frequency.value = accepted ? 880 : 220
  tone.connect(volume).connect(audio.destination)
  tone.start()
  tone.stop(audio.currentTime + (accepted ? 0.15 : 0.5))
}

export function GateReaderPage() {
  const params = useParams()
  const direction = params.direction as AccessDirection
  const areas = useQuery({
    queryKey: accessKeys.areas,
    queryFn: ({ signal }) => accessApi.areas(signal),
  })
  const area = areas.data?.find((item) => String(item.facility_id) === params.facilityId)

  let body
  if (areas.isPending) {
    body = <Skeleton lines={3} label="Kapı yükleniyor" />
  } else if (areas.isError) {
    body = (
      <ErrorState onRetry={() => void areas.refetch()}>
        {areas.error instanceof ApiError ? areas.error.message : undefined}
      </ErrorState>
    )
  } else if (!area || !(direction in directionLabel)) {
    body = (
      <EmptyState title="Kapı bulunamadı">
        Bu alan yok veya QR ile giriş kapalı. QR Kapıları sayfasından bir kapı seçin.
      </EmptyState>
    )
  } else {
    body = <Reader facilityId={area.facility_id} name={area.name} direction={direction} />
  }
  return (
    <Page
      title="Kapı Okuyucu"
      breadcrumb={[{ label: 'QR Kapıları', to: '/kapilar' }, { label: 'Kapı Okuyucu' }]}
    >
      <Card>{body}</Card>
    </Page>
  )
}

function Reader({
  facilityId,
  name,
  direction,
}: {
  facilityId: number
  name: string
  direction: AccessDirection
}) {
  const screen = useRef<HTMLDivElement>(null)
  const audio = useRef<AudioContext | null>(null)
  const [running, setRunning] = useState(false)
  const [result, setResult] = useState<ScanResult | null>(null)
  const gate = `${name} · ${directionLabel[direction]}`

  const show = (next: ScanResult) => {
    setResult(next)
    beep(audio.current, next.accepted)
  }
  const scan = useMutation({
    mutationFn: (code: string) => accessApi.scanAtReader(facilityId, direction, code),
    onSuccess: show,
    onError: (error) =>
      show({
        accepted: false,
        reason: error instanceof ApiError ? error.message : 'Sunucuya ulaşılamadı.',
        direction,
        facility_name: name,
        member_name: null,
      }),
  })

  useEffect(() => {
    if (!result) return
    const timer = window.setTimeout(() => setResult(null), RESULT_MS)
    return () => window.clearTimeout(timer)
  }, [result])
  useEffect(() => () => void audio.current?.close(), [])

  // Sound and full screen are only allowed from a click.
  const start = () => {
    audio.current ??= 'AudioContext' in window ? new AudioContext() : null
    // Not available on iPhone; the page then only fills the browser window.
    screen.current?.requestFullscreen?.().catch(() => undefined)
    setRunning(true)
  }
  const stop = () => {
    if (document.fullscreenElement) void document.exitFullscreen()
    setRunning(false)
    setResult(null)
  }

  return (
    <div ref={screen} className={running ? styles.reader : undefined}>
      {running ? (
        <>
          <header className={styles.readerHead}>
            <h2>{gate}</h2>
            <Button variant="secondary" onClick={stop}>
              Okuyucudan Çık
            </Button>
          </header>
          <div className={styles.readerBody}>
            <QrCamera
              facing="user"
              paused={result !== null || scan.isPending}
              onCode={(code) => scan.mutate(code)}
            />
            {result ? (
              <ScanResultPanel result={result} acceptedTitle="Kapı açıldı" />
            ) : (
              <p className={styles.hint}>QR kodunuzu kameraya gösterin</p>
            )}
          </div>
        </>
      ) : (
        <div className={styles.center}>
          <h2>{gate}</h2>
          <p>
            Bu cihazın kamerası kapı okuyucusu olur. Üye “QR Oluştur” kodunu veya personelin verdiği
            erişim QR'ını kameraya gösterir.
          </p>
          <Button onClick={start}>Okuyucuyu Başlat</Button>
        </div>
      )}
    </div>
  )
}
