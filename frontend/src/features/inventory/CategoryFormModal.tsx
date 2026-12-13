/**
 * "Yeni Kategori" and "Kategoriyi Düzenle" form in a modal (FR-07). Depo Sorumlusu only.
 * Owner: Lina (Linassar) - [L2] #10.
 *
 * Render it only while open, with a `key` per category, so every opening starts from fresh values.
 * A name that is already used (409 CONFLICT, Turkish case rules) is shown under the name field.
 */
import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useId, useState } from 'react'
import { useForm } from 'react-hook-form'
import { ApiError } from '../../shared/api/client'
import { Button } from '../../shared/ui/Button'
import { Field, Input, Textarea } from '../../shared/ui/Field'
import { InlineAlert } from '../../shared/ui/InlineAlert'
import { Modal } from '../../shared/ui/Modal'
import { useToast } from '../../shared/ui/toast-context'
import { categoriesApi, inventoryKeys, type Category } from './api'
import {
  categoryFormSchema,
  type CategoryFormInput,
  type CategoryFormValues,
} from './category-schema'
import styles from './Inventory.module.css'

const FORM_FIELDS = ['category_name', 'description'] as const

export interface CategoryFormModalProps {
  /** The category being edited; omitted for a new one. */
  category?: Category
  onClose: () => void
}

export function CategoryFormModal({ category, onClose }: CategoryFormModalProps) {
  const formId = useId()
  const toast = useToast()
  const queryClient = useQueryClient()
  const [failure, setFailure] = useState<ApiError | null>(null)
  const editing = category !== undefined

  const {
    register,
    handleSubmit,
    setError,
    setFocus,
    formState: { errors },
  } = useForm<CategoryFormInput, unknown, CategoryFormValues>({
    resolver: zodResolver(categoryFormSchema),
    defaultValues: {
      category_name: category?.category_name ?? '',
      description: category?.description ?? '',
    },
  })

  const save = useMutation({
    mutationFn: (values: CategoryFormValues) =>
      category ? categoriesApi.update(category.category_id, values) : categoriesApi.create(values),
    onSuccess: (saved) => {
      void queryClient.invalidateQueries({ queryKey: inventoryKeys.categories })
      toast.show(
        editing
          ? `Değişiklikler kaydedildi: ${saved.category_name}.`
          : `Kategori eklendi: ${saved.category_name}.`,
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
      title={editing ? 'Kategoriyi Düzenle' : 'Yeni Kategori'}
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={save.isPending}>
            Vazgeç
          </Button>
          <Button type="submit" form={formId} busy={save.isPending} busyText="Kaydediliyor…">
            {editing ? 'Değişiklikleri Kaydet' : 'Kategoriyi Ekle'}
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
            title={editing ? 'Değişiklik kaydedilemedi. ' : 'Kategori eklenemedi. '}
            rule={failure.rule}
          >
            {failure.message}
          </InlineAlert>
        ) : null}

        <Field label="Kategori adı" error={errors.category_name?.message}>
          <Input autoComplete="off" {...register('category_name')} />
        </Field>

        <Field label="Açıklama" error={errors.description?.message} hint="İsteğe bağlı.">
          <Textarea rows={3} {...register('description')} />
        </Field>
      </form>
    </Modal>
  )
}
