/** "Yeni Üye": Yönetici / Teknik Personel opens an account, with a new or an existing person. */
import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useId, useState } from 'react'
import { useForm, useWatch } from 'react-hook-form'
import { ApiError } from '../../shared/api/client'
import { personTypeLabel } from '../../shared/labels/tr'
import { Button } from '../../shared/ui/Button'
import { Field, Input, Select } from '../../shared/ui/Field'
import { InlineAlert } from '../../shared/ui/InlineAlert'
import { Modal } from '../../shared/ui/Modal'
import { useToast } from '../../shared/ui/toast-context'
import { SearchInput } from '../../shared/ui/Toolbar'
import styles from '../users/UsersPage.module.css'
import { memberKeys, membersApi, type LinkablePerson, type Member } from './api'
import { memberFormSchema, type MemberFormInput, type MemberFormValues } from './member-schema'

const SERVER_FIELDS = ['full_name', 'email', 'phone', 'password', 'person_id'] as const
const MIN_SEARCH = 2

function personText(person: LinkablePerson): string {
  return [
    person.full_name,
    personTypeLabel[person.person_type],
    person.team_unit,
    person.phone ?? 'telefon eksik',
  ]
    .filter(Boolean)
    .join(' · ')
}

export function MemberFormModal({
  onClose,
  onCreated,
}: {
  onClose: () => void
  onCreated: (member: Member) => void
}) {
  const formId = useId()
  const toast = useToast()
  const queryClient = useQueryClient()
  const [failure, setFailure] = useState<string | null>(null)
  const [search, setSearch] = useState('')
  const {
    register,
    control,
    handleSubmit,
    setError,
    setFocus,
    setValue,
    formState: { errors },
  } = useForm<MemberFormInput, unknown, MemberFormValues>({
    resolver: zodResolver(memberFormSchema),
    defaultValues: {
      full_name: '',
      email: '',
      phone: '',
      password: '',
      link: 'new',
      person_id: '',
    },
  })
  const linkExisting = useWatch({ control, name: 'link' }) === 'existing'

  const persons = useQuery({
    queryKey: memberKeys.linkable(search),
    queryFn: ({ signal }) => membersApi.linkablePersons(search, signal),
    enabled: linkExisting && search.length >= MIN_SEARCH,
  })

  const save = useMutation({
    mutationFn: ({ link, person_id, ...body }: MemberFormValues) =>
      membersApi.create(link === 'existing' ? { ...body, person_id: Number(person_id) } : body),
    onSuccess: (saved) => {
      void queryClient.invalidateQueries({ queryKey: memberKeys.all })
      toast.show(`Üye hesabı oluşturuldu: ${saved.full_name}.`)
      onClose()
      onCreated(saved)
    },
    onError: (error) => {
      const fields = error instanceof ApiError ? error.fieldErrors : {}
      const invalid = SERVER_FIELDS.filter((name) => fields[name])
      for (const name of invalid) setError(name, { message: fields[name] })
      if (invalid.length > 0) setFocus(invalid[0])
      else setFailure(error instanceof ApiError ? error.message : 'Beklenmeyen bir hata oluştu.')
    },
  })

  const personHint = (() => {
    if (search.length < MIN_SEARCH) return 'Aramak için en az 2 harf yazın.'
    if (persons.isPending) return 'Kişiler aranıyor…'
    if (persons.isError) return 'Kişiler yüklenemedi. Aramayı tekrar deneyin.'
    if (persons.data.length === 0) return 'Hesabı olmayan aktif bir kişi bulunamadı.'
    return 'Yalnızca hesabı olmayan aktif kişiler listelenir (en fazla 20).'
  })()

  return (
    <Modal
      open
      onClose={save.isPending ? () => undefined : onClose}
      title="Yeni Üye"
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={save.isPending}>
            Vazgeç
          </Button>
          <Button type="submit" form={formId} busy={save.isPending} busyText="Kaydediliyor…">
            Üyeyi Oluştur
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
          <InlineAlert tone="danger" title="Üye oluşturulamadı. ">
            {failure}
          </InlineAlert>
        ) : null}
        <Field label="Ad Soyad" error={errors.full_name?.message}>
          <Input autoComplete="off" {...register('full_name')} />
        </Field>
        <Field label="E-posta adresi" error={errors.email?.message}>
          <Input type="email" autoComplete="off" spellCheck={false} {...register('email')} />
        </Field>
        <Field label="Telefon" error={errors.phone?.message}>
          <Input
            type="tel"
            autoComplete="off"
            placeholder="0532 000 00 00"
            {...register('phone')}
          />
        </Field>
        <Field label="Kişi kaydı">
          <Select {...register('link')}>
            <option value="new">Yeni kişi kaydı oluştur</option>
            <option value="existing">Mevcut kişiye bağla</option>
          </Select>
        </Field>
        {linkExisting ? (
          <>
            <SearchInput
              label="Kişi ara"
              placeholder="Ad soyad ile ara"
              onSearch={(text) => {
                setSearch(text)
                setValue('person_id', '') // the old choice is not in the new results
              }}
            />
            <Field label="Bağlanacak kişi" error={errors.person_id?.message} hint={personHint}>
              <Select {...register('person_id')}>
                <option value="">Kişi seçin</option>
                {(persons.data ?? []).map((person) => (
                  <option key={person.person_id} value={person.person_id}>
                    {personText(person)}
                  </option>
                ))}
              </Select>
            </Field>
          </>
        ) : null}
        <Field
          label="İlk parola"
          error={errors.password?.message}
          hint="En az 8 karakter; bir harf ve bir rakam. Parolayı üyeye güvenli bir yoldan iletin."
        >
          <Input type="password" autoComplete="new-password" {...register('password')} />
        </Field>
      </form>
    </Modal>
  )
}
