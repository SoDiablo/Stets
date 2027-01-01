/**
 * "Yeni Kullanıcı" and "Kullanıcıyı Düzenle" form in a modal (screen 9.8, FR-04).
 * Owner: Kusai — M2-KUS-01.
 *
 * Render it only while open, with a `key` per user: every opening starts from fresh values, and
 * unmounting returns focus to the button that opened it (Modal).
 */
import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useId, useState } from 'react'
import { useForm } from 'react-hook-form'
import { ApiError } from '../../shared/api/client'
import { roleLabel } from '../../shared/labels/tr'
import { Button } from '../../shared/ui/Button'
import { Field, Input, Select } from '../../shared/ui/Field'
import { InlineAlert } from '../../shared/ui/InlineAlert'
import { Modal } from '../../shared/ui/Modal'
import { useToast } from '../../shared/ui/toast-context'
import { userKeys, usersApi, type RoleOption, type User } from './api'
import {
  PASSWORD_MIN_LENGTH,
  userFormSchema,
  type UserFormInput,
  type UserFormMode,
  type UserFormValues,
} from './user-schema'
import styles from './UsersPage.module.css'

const FORM_FIELDS = ['full_name', 'email', 'phone', 'role_id', 'password'] as const

export interface UserFormModalProps {
  mode: UserFormMode
  /** The user being edited (edit mode). */
  user?: User
  roles: readonly RoleOption[]
  /** Editing one's own account: the role cannot change (team policy D-29). */
  isSelf: boolean
  onClose: () => void
}

export function UserFormModal({ mode, user, roles, isSelf, onClose }: UserFormModalProps) {
  const formId = useId()
  const toast = useToast()
  const queryClient = useQueryClient()
  const [failure, setFailure] = useState<ApiError | null>(null)
  const isMember = user?.role.role_name === 'UYE'
  const roleFixed = isSelf || isMember

  const {
    register,
    handleSubmit,
    setError,
    setFocus,
    formState: { errors },
  } = useForm<UserFormInput, unknown, UserFormValues>({
    resolver: zodResolver(userFormSchema(mode, isMember)),
    defaultValues: {
      full_name: user?.full_name ?? '',
      email: user?.email ?? '',
      phone: user?.phone ?? '',
      role_id: user ? String(user.role.role_id) : '',
      password: '',
    },
  })

  const save = useMutation({
    mutationFn: ({ full_name, email, phone, role_id, password }: UserFormValues) => {
      if (mode === 'create') {
        return usersApi.create({ full_name, email, phone, role_id: Number(role_id), password })
      }
      // Own account (D-29) and member accounts (P3-K1): the role is shown but never sent.
      return usersApi.update(user!.user_id, {
        full_name,
        email,
        ...(isMember ? {} : { phone }),
        ...(roleFixed ? {} : { role_id: Number(role_id) }),
      })
    },
    onSuccess: (saved) => {
      void queryClient.invalidateQueries({ queryKey: userKeys.all })
      toast.show(
        mode === 'create'
          ? `Kullanıcı oluşturuldu: ${saved.full_name}.`
          : `Değişiklikler kaydedildi: ${saved.full_name}.`,
      )
      onClose()
    },
    onError: (error) => {
      const apiError =
        error instanceof ApiError
          ? error
          : new ApiError(0, { code: 'UNKNOWN', message: 'Beklenmeyen bir hata oluştu.' })
      const fieldErrors = apiError.fieldErrors
      const invalid = FORM_FIELDS.filter((name) => fieldErrors[name])
      if (invalid.length > 0) {
        for (const name of invalid) setError(name, { message: fieldErrors[name] })
        setFocus(invalid[0])
        return
      }
      setFailure(apiError)
    },
  })

  return (
    <Modal
      open
      onClose={save.isPending ? () => undefined : onClose}
      title={mode === 'create' ? 'Yeni Kullanıcı' : 'Kullanıcıyı Düzenle'}
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={save.isPending}>
            Vazgeç
          </Button>
          <Button type="submit" form={formId} busy={save.isPending} busyText="Kaydediliyor…">
            {mode === 'create' ? 'Kullanıcıyı Oluştur' : 'Değişiklikleri Kaydet'}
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
        {failure ? (
          <InlineAlert
            tone="danger"
            title={mode === 'create' ? 'Kullanıcı oluşturulamadı. ' : 'Değişiklik kaydedilemedi. '}
            rule={failure.rule}
          >
            {failure.message}
          </InlineAlert>
        ) : null}

        <Field label="Ad Soyad" error={errors.full_name?.message}>
          <Input autoComplete="off" {...register('full_name')} />
        </Field>

        <Field label="E-posta adresi" error={errors.email?.message}>
          <Input type="email" autoComplete="off" spellCheck={false} {...register('email')} />
        </Field>

        {isMember ? null : (
          <Field label="Telefon" error={errors.phone?.message}>
            <Input type="tel" autoComplete="off" {...register('phone')} />
          </Field>
        )}

        <Field
          label="Rol"
          error={errors.role_id?.message}
          hint={
            isSelf
              ? 'Kendi rolünüzü değiştiremezsiniz.'
              : isMember
                ? 'Üye hesabının rolü değiştirilemez.'
                : undefined
          }
        >
          <Select disabled={roleFixed} {...register('role_id')}>
            <option value="">Rol seçin</option>
            {isMember ? <option value={user.role.role_id}>{roleLabel.UYE}</option> : null}
            {roles.map((role) => (
              <option key={role.role_id} value={role.role_id}>
                {roleLabel[role.role_name] ?? role.role_name}
              </option>
            ))}
          </Select>
        </Field>

        {mode === 'create' ? (
          <Field
            label="İlk parola"
            error={errors.password?.message}
            hint={`En az ${PASSWORD_MIN_LENGTH} karakter. Parolayı kullanıcıya güvenli bir yoldan iletin.`}
          >
            <Input type="password" autoComplete="new-password" {...register('password')} />
          </Field>
        ) : null}
      </form>
    </Modal>
  )
}
