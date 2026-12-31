/** Camera access and QR decoding for "QR Okut" and "Kapı Okuyucu". */
import jsQR from 'jsqr'

/** Enough detail for a QR across the picture, small enough to decode several times a second. */
const MAX_WIDTH = 640

export function cameraErrorText(error: unknown): string {
  const name = (error as { name?: string } | null)?.name
  switch (name) {
    case 'NotAllowedError':
      return 'Kamera izni verilmedi. Tarayıcı ayarlarından bu site için kamera iznini açıp sayfayı yenileyin.'
    case 'NotFoundError':
    case 'OverconstrainedError':
      return 'Bu cihazda kamera bulunamadı.'
    case 'NotReadableError':
      return 'Kamera başka bir uygulama tarafından kullanılıyor. O uygulamayı kapatıp tekrar deneyin.'
    default:
      return 'Kamera açılamadı. Sayfayı HTTPS adresinden ve güncel bir tarayıcıyla açın.'
  }
}

export function openCamera(facing: 'user' | 'environment', deviceId: string): Promise<MediaStream> {
  // Undefined on a page without HTTPS.
  if (!navigator.mediaDevices?.getUserMedia) return Promise.reject(new Error('no camera API'))
  return navigator.mediaDevices.getUserMedia({
    audio: false,
    video: deviceId ? { deviceId: { exact: deviceId } } : { facingMode: { ideal: facing } },
  })
}

/** The QR text in the current video picture, or null. */
export function readFrame(video: HTMLVideoElement, canvas: HTMLCanvasElement): string | null {
  if (video.readyState < HTMLMediaElement.HAVE_CURRENT_DATA || !video.videoWidth) return null
  const scale = Math.min(1, MAX_WIDTH / video.videoWidth)
  canvas.width = Math.round(video.videoWidth * scale)
  canvas.height = Math.round(video.videoHeight * scale)
  const context = canvas.getContext('2d', { willReadFrequently: true })
  if (!context) return null
  context.drawImage(video, 0, 0, canvas.width, canvas.height)
  const { data } = context.getImageData(0, 0, canvas.width, canvas.height)
  return jsQR(data, canvas.width, canvas.height, { inversionAttempts: 'dontInvert' })?.data || null
}
