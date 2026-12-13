/**
 * Form rules for Yeni Kategori / Kategoriyi Düzenle - the backend checks the same (FR-07).
 * Whether a name is already used (Turkish case rules) is decided only by the backend (409).
 * Owner: Lina (Linassar) - [L2] #10.
 */
import { z } from 'zod'

const tidy = (value: string) => value.trim().replace(/\s+/g, ' ')

export const categoryFormSchema = z.object({
  category_name: z
    .string()
    .transform(tidy)
    .pipe(
      z
        .string()
        .min(1, 'Kategori adı zorunludur.')
        .max(80, 'Kategori adı en fazla 80 karakter olabilir.'),
    ),
  // Empty text becomes null, so the description can also be cleared when editing.
  description: z
    .string()
    .transform(tidy)
    .pipe(z.string().max(255, 'Açıklama en fazla 255 karakter olabilir.'))
    .transform((value) => value || null),
})

export type CategoryFormInput = z.input<typeof categoryFormSchema>
export type CategoryFormValues = z.output<typeof categoryFormSchema>
