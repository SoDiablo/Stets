/**
 * Shown instead of the app until a member has confirmed the current Aydınlatma Metni (#178):
 * the first login of an account opened by the staff, and again when the text version changes.
 * It is a confirmation of reading, not a consent.
 */
import { useMutation, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { ApiError } from '../../shared/api/client'
import { useAuth } from '../../shared/hooks/useAuth'
import { Button } from '../../shared/ui/Button'
import { Checkbox } from '../../shared/ui/Field'
import { InlineAlert } from '../../shared/ui/InlineAlert'
import { noticeQuery, privacyApi } from './api'
import styles from './Privacy.module.css'
import { NoticeText } from './PrivacyPages'

export function PrivacyGate() {
  const { logout, noticeConfirmed } = useAuth()
  const [read, setRead] = useState(false)
  const notice = useQuery(noticeQuery)
  const confirm = useMutation({
    mutationFn: privacyApi.confirmNotice,
    onSuccess: noticeConfirmed,
  })
  return (
    <div className={styles.public}>
      <title>Aydınlatma Metni — STETS</title>
      <main className={styles.publicMain}>
        <h1>Aydınlatma Metni</h1>
        <p>Devam etmek için kişisel verilerinizle ilgili metni okuyup onaylayın.</p>
        <NoticeText />
        <div className={styles.confirm}>
          <Checkbox
            label="Aydınlatma Metni’ni okudum"
            checked={read}
            onChange={(event) => setRead(event.target.checked)}
          />
          {confirm.isError ? (
            <InlineAlert tone="danger" title="Onay kaydedilemedi. ">
              {confirm.error instanceof ApiError ? confirm.error.message : 'Tekrar deneyin.'}
            </InlineAlert>
          ) : null}
          <div className={styles.actions}>
            <Button
              disabled={!read || !notice.data}
              busy={confirm.isPending}
              busyText="Kaydediliyor…"
              onClick={() => notice.data && confirm.mutate(notice.data.version)}
            >
              Devam Et
            </Button>
            <Button variant="ghost" onClick={() => void logout()}>
              Çıkış yap
            </Button>
          </div>
        </div>
      </main>
    </div>
  )
}
