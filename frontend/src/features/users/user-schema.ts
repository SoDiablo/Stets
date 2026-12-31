/** Form rules for Yeni Kullanıcı / Kullanıcıyı Düzenle — the backend checks the same (M2-KUS-01). */
import { z } from 'zod'

/** Team policy P-01: at least 8 characters. bcrypt reads at most 72 bytes. */
export const PASSWORD_MIN_LENGTH = 8
const PASSWORD_MAX_BYTES = 72

export const fullName = z
  .string()
  .transform((value) => value.trim().replace(/\s+/g, ' '))
  .pipe(
    z.string().min(1, 'Ad soyad zorunludur.').max(120, 'Ad soyad en fazla 120 karakter olabilir.'),
  )

export const email = z
  .string()
  .trim()
  .min(1, 'E-posta adresi zorunludur.')
  .max(190, 'E-posta adresi en fazla 190 karakter olabilir.')
  .pipe(z.email('Geçerli bir e-posta adresi girin.'))
  .transform((value) => value.toLowerCase())

export const password = z
  .string()
  .min(PASSWORD_MIN_LENGTH, `Parola en az ${PASSWORD_MIN_LENGTH} karakter olmalıdır.`)
  .refine(
    (value) => new TextEncoder().encode(value).length <= PASSWORD_MAX_BYTES,
    'Parola çok uzun (en fazla 72 bayt).',
  )

export type UserFormMode = 'create' | 'edit'

/** The initial password is set only when creating; editing never changes it (FR-05 is separate). */
export function userFormSchema(mode: UserFormMode) {
  return z.object({
    full_name: fullName,
    email,
    role_id: z.string().min(1, 'Rol seçin.'),
    password: mode === 'create' ? password : z.string(),
  })
}

export type UserFormInput = z.input<ReturnType<typeof userFormSchema>>
export type UserFormValues = z.output<ReturnType<typeof userFormSchema>>
