/**
 * "Sil" for a record that was never used (#178). Yönetici only. The server decides: the button is
 * shown only for ids from `useDeletable`, and a record used in the meantime answers 409.
 */
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { api, ApiError } from '../../shared/api/client'
import { Button } from '../../shared/ui/Button'
import { Field, Input } from '../../shared/ui/Field'
import { InlineAlert } from '../../shared/ui/InlineAlert'
import { Modal } from '../../shared/ui/Modal'
import { useToast } from '../../shared/ui/toast-context'
import styles from '../users/UsersPage.module.css'
import { deletableKey, type RecordKind } from './deletable'

export interface DeleteRecordProps {
  kind: RecordKind
  id: number
  /** What the Yönetici types to confirm; also in the button's accessible name. */
  name: string
  /** The list this record came from; read again after the delete. */
  listKey: readonly unknown[]
  deletable: ReadonlySet<number>
  /** Offered when the record turns out to be used. */
  onPassive?: () => void
}

export function DeleteRecord({ deletable, ...props }: DeleteRecordProps) {
  const [open, setOpen] = useState(false)
  if (!deletable.has(props.id)) return null
  return (
    <>
      <Button variant="ghost" aria-label={`${props.name}: sil`} onClick={() => setOpen(true)}>
        Sil
      </Button>
      {open ? <DeleteDialog {...props} onClose={() => setOpen(false)} /> : null}
    </>
  )
}

function DeleteDialog({
  kind,
  id,
  name,
  listKey,
  onPassive,
  onClose,
}: Omit<DeleteRecordProps, 'deletable'> & { onClose: () => void }) {
  const toast = useToast()
  const queryClient = useQueryClient()
  const [typed, setTyped] = useState('')
  const remove = useMutation({
    mutationFn: () => api.delete(`/records/${kind}/${id}`),
    onSuccess: () => {
      toast.show(`${name} silindi.`)
      onClose()
      void queryClient.invalidateQueries({ queryKey: listKey })
    },
  })
  const error = remove.error
  const used = error instanceof ApiError && error.status === 409
  // The button may go only when the dialog closes: it holds the dialog.
  const close = () => {
    onClose()
    if (used) void queryClient.invalidateQueries({ queryKey: deletableKey })
  }
  return (
    <Modal
      open
      onClose={remove.isPending ? () => undefined : close}
      title="Kayıt kalıcı olarak silinsin mi?"
      footer={
        <>
          <Button variant="secondary" onClick={close} disabled={remove.isPending}>
            Vazgeç
          </Button>
          {used && onPassive ? (
            <Button
              onClick={() => {
                close()
                onPassive()
              }}
            >
              Pasife Al
            </Button>
          ) : (
            <Button
              variant="danger"
              disabled={typed.trim() !== name.trim() || used}
              onClick={() => remove.mutate()}
              busy={remove.isPending}
              busyText="Siliniyor…"
            >
              Sil
            </Button>
          )}
        </>
      }
    >
      <div className={styles.form}>
        {error ? (
          <InlineAlert tone="danger" title="Kayıt silinemedi. ">
            {error instanceof ApiError ? error.message : 'Tekrar deneyin.'}
          </InlineAlert>
        ) : null}
        <p>
          <b>{name}</b> hiç kullanılmadığı için silinebilir. Bu işlem geri alınamaz; silinen kaydın
          bilgileri denetim kayıtlarında kalır.
        </p>
        <Field label="Onaylamak için kaydın adını yazın" hint={name}>
          <Input
            autoComplete="off"
            value={typed}
            onChange={(event) => setTyped(event.target.value)}
          />
        </Field>
      </div>
    </Modal>
  )
}
