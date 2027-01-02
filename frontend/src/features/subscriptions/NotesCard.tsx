/** "Notlar" of a subscription (#175): staff only, newest first, never changed or deleted. */
import { useState, type FormEvent } from 'react'
import { formatDateTime } from '../../shared/format'
import { Button } from '../../shared/ui/Button'
import { Card } from '../../shared/ui/Card'
import { Field, Textarea } from '../../shared/ui/Field'
import { manageApi } from './manage-api'
import styles from './Subscriptions.module.css'
import type { NoteRow } from './types'
import { errorText, useSubscriptionAction } from './use-subscription-action'

export function NotesCard({ subscriptionId, notes }: { subscriptionId: number; notes: NoteRow[] }) {
  const [text, setText] = useState('')
  const [checked, setChecked] = useState(false)
  const add = useSubscriptionAction(
    (note: string) => manageApi.addNote(subscriptionId, note),
    'Not eklendi.',
    () => {
      setText('')
      setChecked(false)
    },
  )
  const submit = (event: FormEvent) => {
    event.preventDefault()
    setChecked(true)
    if (text.trim()) add.mutate(text.trim())
  }
  return (
    <Card title="Notlar">
      <form className={`${styles.form} ${styles.noteForm}`} noValidate onSubmit={submit}>
        <Field
          label="Yeni not"
          hint="Yalnızca personel görür. Notlar değiştirilmez ve silinmez."
          error={
            add.isError
              ? errorText(add.error)
              : checked && !text.trim()
                ? 'Not boş olamaz.'
                : undefined
          }
        >
          <Textarea
            rows={2}
            maxLength={500}
            value={text}
            onChange={(event) => setText(event.target.value)}
          />
        </Field>
        <div className={styles.actionRow}>
          <Button type="submit" variant="secondary" busy={add.isPending} busyText="Kaydediliyor…">
            Not Ekle
          </Button>
        </div>
      </form>
      {notes.length > 0 ? (
        <ul className={styles.rows} aria-label="Notlar">
          {notes.map((note) => (
            <li key={note.note_id}>
              <span>
                <span>{note.note}</span>
                <span className={styles.muted}>
                  {note.created_by_name} · {formatDateTime(note.created_at)}
                </span>
              </span>
            </li>
          ))}
        </ul>
      ) : null}
    </Card>
  )
}
