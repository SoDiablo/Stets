/**
 * Member photo (#189): shown to Yönetici and Teknik Personel (gate, İçeridekiler, Üyeyi Düzenle)
 * and to the member (Verilerim). Without a photo the initials stay visible.
 */
import { useMutation } from '@tanstack/react-query'
import { useRef, useState, type ChangeEvent } from 'react'
import { API_BASE, api, ApiError } from '../../shared/api/client'
import { initials } from '../../shared/format'
import { Button } from '../../shared/ui/Button'
import { Checkbox } from '../../shared/ui/Field'
import { useToast } from '../../shared/ui/toast-context'
import styles from './MemberPhoto.module.css'

const MAX_BYTES = 2 * 1024 * 1024
const MAX_SIDE = 1024

interface MemberPhotoProps {
  path: string
  name: string
  size?: 'small' | 'medium' | 'large'
  /** Changes after an upload, so the browser asks again. */
  version?: number
  onFound?: (found: boolean) => void
}

export function MemberPhoto({
  path,
  name,
  size = 'small',
  version = 0,
  onFound,
}: MemberPhotoProps) {
  const src = `${API_BASE}${path}?v=${version}`
  const [missing, setMissing] = useState<string | null>(null) // the address without a photo
  return (
    <span className={`${styles.photo} ${styles[size]}`}>
      <span aria-hidden="true">{initials(name)}</span>
      {missing === src ? null : (
        <img
          key={src}
          src={src}
          alt={`${name}, fotoğraf`}
          onLoad={() => onFound?.(true)}
          onError={() => {
            setMissing(src)
            onFound?.(false)
          }}
        />
      )}
    </span>
  )
}

/** Phone cameras make larger pictures than the server takes: those are made smaller here. */
async function fitting(file: File): Promise<Blob> {
  if (file.size <= MAX_BYTES) return file
  try {
    const image = await createImageBitmap(file)
    const scale = Math.min(1, MAX_SIDE / Math.max(image.width, image.height))
    const canvas = document.createElement('canvas')
    canvas.width = Math.round(image.width * scale)
    canvas.height = Math.round(image.height * scale)
    canvas.getContext('2d')?.drawImage(image, 0, 0, canvas.width, canvas.height)
    const small = await new Promise<Blob | null>((done) => canvas.toBlob(done, 'image/jpeg', 0.9))
    return small ?? file
  } catch {
    return file // not a picture: the server explains why it is refused
  }
}

/** `consent`: the text of the required checkbox; each new picture needs it again (KVKK m. 5/1). */
export function PhotoEditor({
  path,
  name,
  consent,
}: {
  path: string
  name: string
  consent: string
}) {
  const toast = useToast()
  const [version, setVersion] = useState(() => Date.now())
  const [found, setFound] = useState(false)
  const [agreed, setAgreed] = useState(false)
  const gallery = useRef<HTMLInputElement>(null)
  const camera = useRef<HTMLInputElement>(null)
  const save = useMutation({
    mutationFn: async (file: File | null) =>
      file
        ? api.post<void>(`${path}?consent=${agreed}`, await fitting(file))
        : api.post<void>(`${path}/remove`),
    onSuccess: (_saved, file) => {
      toast.show(file ? 'Fotoğraf kaydedildi.' : 'Fotoğraf kaldırıldı.')
      setVersion(Date.now())
      setAgreed(false)
    },
    onError: (error) =>
      toast.show(error instanceof ApiError ? error.message : 'Fotoğraf kaydedilemedi.', 'error'),
  })
  const picked = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    event.target.value = '' // the same file can be picked again
    if (file) save.mutate(file)
  }
  return (
    <div className={styles.editor}>
      <MemberPhoto path={path} name={name} size="medium" version={version} onFound={setFound} />
      <div className={styles.actions}>
        <Checkbox
          className={styles.consent}
          label={consent}
          checked={agreed}
          disabled={save.isPending}
          onChange={(event) => setAgreed(event.target.checked)}
        />
        <input
          ref={gallery}
          type="file"
          accept="image/*"
          hidden
          aria-label="Fotoğraf dosyası"
          onChange={picked}
        />
        <input
          ref={camera}
          type="file"
          accept="image/*"
          capture="user"
          hidden
          aria-label="Kamera fotoğrafı"
          onChange={picked}
        />
        <Button
          variant="secondary"
          busy={save.isPending}
          busyText="Kaydediliyor…"
          disabled={!agreed}
          onClick={() => gallery.current?.click()}
        >
          {found ? 'Fotoğrafı değiştir' : 'Fotoğraf yükle'}
        </Button>
        <Button
          variant="secondary"
          className={styles.touchOnly}
          disabled={save.isPending || !agreed}
          onClick={() => camera.current?.click()}
        >
          Kamerayla çek
        </Button>
        {found ? (
          <Button variant="ghost" disabled={save.isPending} onClick={() => save.mutate(null)}>
            Fotoğrafı kaldır
          </Button>
        ) : null}
      </div>
    </div>
  )
}
