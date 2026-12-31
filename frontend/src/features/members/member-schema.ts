/** Member form rules; the backend checks the same (core/phone.py, users/schemas.py). */
import { z } from 'zod'
import { email, fullName, password } from '../users/user-schema'

/** Turkish numbers, or `+` and a country code for other countries (at most 15 digits). */
const PHONE = /^(?:(?:\+90|0090|90|0)?[2-5][0-9]{9}|\+(?!90)[1-9][0-9]{6,14})$/

const phone = z
  .string()
  .trim()
  .min(1, 'Telefon numarası zorunludur.')
  .refine(
    (value) => value === '' || PHONE.test(value.replace(/[\s().-]/g, '')),
    'Geçerli bir telefon numarası girin (ör. 0532 000 00 00 veya +49 151 23456789).',
  )

const memberPassword = password.refine(
  (value) => /\p{L}/u.test(value) && /\p{Nd}/u.test(value),
  'Parola en az bir harf ve bir rakam içermelidir.',
)

const memberFields = z.object({
  full_name: fullName,
  email,
  phone,
  password: memberPassword,
})

export const registerSchema = memberFields
  .extend({ repeat: z.string().min(1, 'Parolayı tekrar girin.') })
  .refine((values) => values.repeat === values.password, {
    path: ['repeat'],
    message: 'Parolalar eşleşmiyor.',
  })

export const memberFormSchema = memberFields
  .extend({ link: z.enum(['new', 'existing']), person_id: z.string() })
  .refine((values) => values.link === 'new' || values.person_id !== '', {
    path: ['person_id'],
    message: 'Bağlanacak kişiyi seçin.',
  })

export type RegisterInput = z.input<typeof registerSchema>
export type RegisterValues = z.output<typeof registerSchema>
export type MemberFormInput = z.input<typeof memberFormSchema>
export type MemberFormValues = z.output<typeof memberFormSchema>
