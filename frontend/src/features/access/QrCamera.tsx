/** Live camera picture that reports each QR code once. Used by "QR Okut" and "Kapı Okuyucu". */
import { useEffect, useEffectEvent, useRef, useState, type ReactNode } from 'react'
import { Field, Select } from '../../shared/ui/Field'
import { InlineAlert } from '../../shared/ui/InlineAlert'
import { cameraErrorText, openCamera, readFrame } from './camera'
import styles from './Access.module.css'

const SCAN_MS = 150
/** The same code counts again only after it has been out of the picture this long. */
const FORGET_MS = 3000

export interface QrCameraProps {
  facing: 'user' | 'environment'
  /** The picture stays on, but nothing is reported (e.g. while a result is shown). */
  paused?: boolean
  onCode: (code: string) => void
  /** Shown under the message when the camera cannot be used. */
  fallback?: ReactNode
}

export function QrCamera({ facing, paused = false, onCode, fallback }: QrCameraProps) {
  const video = useRef<HTMLVideoElement>(null)
  const [error, setError] = useState<string | null>(null)
  const [devices, setDevices] = useState<MediaDeviceInfo[]>([])
  const [deviceId, setDeviceId] = useState('')
  const last = useRef({ code: '', seenAt: 0 })

  const onFrame = useEffectEvent((code: string) => {
    const now = Date.now()
    const isNew = code !== last.current.code || now - last.current.seenAt > FORGET_MS
    if (paused && isNew) return
    last.current = { code, seenAt: now }
    if (isNew) onCode(code)
  })

  useEffect(() => {
    const element = video.current
    if (!element) return
    let stopped = false
    let stream: MediaStream | undefined
    let timer: number | undefined
    const canvas = document.createElement('canvas')

    const start = async () => {
      const opened = await openCamera(facing, deviceId)
      if (stopped) {
        opened.getTracks().forEach((track) => track.stop())
        return
      }
      stream = opened
      element.srcObject = opened
      await element.play()
      // The names are only available after the permission was given.
      const all = await navigator.mediaDevices.enumerateDevices()
      if (stopped) return
      setDevices(all.filter((device) => device.kind === 'videoinput'))
      timer = window.setInterval(() => {
        const code = readFrame(element, canvas)
        if (code) onFrame(code)
      }, SCAN_MS)
    }
    start().catch((reason: unknown) => {
      if (!stopped) setError(cameraErrorText(reason))
    })
    return () => {
      stopped = true
      window.clearInterval(timer)
      stream?.getTracks().forEach((track) => track.stop())
    }
  }, [facing, deviceId])

  if (error) {
    return (
      <div className={styles.cameraError}>
        <InlineAlert tone="danger" title="Kamera kullanılamıyor">
          <p>{error}</p>
        </InlineAlert>
        {fallback}
      </div>
    )
  }
  return (
    <div className={styles.camera}>
      <video
        ref={video}
        className={facing === 'user' ? `${styles.video} ${styles.mirrored}` : styles.video}
        muted
        playsInline
        aria-label="Kamera görüntüsü"
      />
      {devices.length > 1 ? (
        <Field label="Kamera">
          <Select value={deviceId} onChange={(event) => setDeviceId(event.target.value)}>
            <option value="">Otomatik</option>
            {devices.map((device, index) => (
              <option key={device.deviceId} value={device.deviceId}>
                {device.label || `Kamera ${index + 1}`}
              </option>
            ))}
          </Select>
        </Field>
      ) : null}
    </div>
  )
}
