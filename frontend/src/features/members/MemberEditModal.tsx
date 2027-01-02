/** "Üyeyi Düzenle": name and phone; the server changes the linked person record with them. */
import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useId, useState } from 'react'
import { useForm } from 'react-hook-form'
import { ApiError } from '../../shared/api/client'
import { Button } from '../../shared/ui/Button'
import { Field, Input } from '../../shared/ui/Field'
import { InlineAlert } from '../../shared/ui/InlineAlert'
import { Modal } from '../../shared/ui/Modal'
import { useToast } from '../../shared/ui/toast-context'
import styles from '../users/UsersPage.module.css'
import { memberKeys, membersApi, photoPath, type Member } from './api'
import { PhotoEditor } from './MemberPhoto'
import { memberEditSchema, type MemberEditInput, type MemberEditValues } from './member-schema'

const FIELDS = ['full_name', 'phone'] as const

export interface MemberEditModalProps {
  member: Pick<Member, 'user_id' | 'full_name' | 'phone'>
  onClose: () => void
}

export function MemberEditModal({ member, onClose }: MemberEditModalProps) {
  const formId = useId()
  const toast = useToast()
  const queryClient = useQueryClient()
  const [failure, setFailure] = useState<string | null>(null)
  const {
    register,
    handleSubmit,
    setError,
    setFocus,
    formState: { errors },
  } = useForm<MemberEditInput, unknown, MemberEditValues>({
    resolver: zodResolver(memberEditSchema),
    defaultValues: { full_name: member.full_name, phone: member.phone ?? '' },
  })

  const save = useMutation({
    mutationFn: (values: MemberEditValues) => membersApi.update(member.user_id, values),
    onSuccess: (saved) => {
      void queryClient.invalidateQueries({ queryKey: memberKeys.all })
      toast.show(`Değişiklikler kaydedildi: ${saved.full_name}.`)
      onClose()
    },
    onError: (error) => {
      const fields = error instanceof ApiError ? error.fieldErrors : {}
      const invalid = FIELDS.filter((name) => fields[name])
      for (const name of invalid) setError(name, { message: fields[name] })
      if (invalid.length > 0) setFocus(invalid[0])
      else setFailure(error instanceof ApiError ? error.message : 'Beklenmeyen bir hata oluştu.')
    },
  })

  return (
    <Modal
      open
      onClose={save.isPending ? () => undefined : onClose}
      title="Üyeyi Düzenle"
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={save.isPending}>
            Vazgeç
          </Button>
          <Button type="submit" form={formId} busy={save.isPending} busyText="Kaydediliyor…">
            Değişiklikleri Kaydet
          </Button>
        </>
      }
    >
      <form
        id={formId}
        className={styles.form}
        noValidate
        onSubmit={handleSubmit((values) => {
          setFailure(null)
          save.mutate(values)
        })}
      >
        <PhotoEditor
          path={photoPath(member.user_id)}
          name={member.full_name}
          consent="Üyenin onayı alındı"
        />
        {failure ? (
          <InlineAlert tone="danger" title="Değişiklik kaydedilemedi. ">
            {failure}
          </InlineAlert>
        ) : null}
        <Field label="Ad Soyad" error={errors.full_name?.message}>
          <Input autoComplete="off" {...register('full_name')} />
        </Field>
        <Field label="Telefon" error={errors.phone?.message}>
          <Input
            type="tel"
            autoComplete="off"
            placeholder="0532 000 00 00"
            {...register('phone')}
          />
        </Field>
      </form>
    </Modal>
  )
}
