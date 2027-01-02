/** Member form rules; the backend checks the same (core/phone.py, users/schemas.py). */
import { z } from 'zod'
import { email, fullName, password, phone } from '../users/user-schema'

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

export const memberEditSchema = memberFields.pick({ full_name: true, phone: true })

export const registerSchema = memberFields
  .extend({
    repeat: z.string().min(1, 'Parolayı tekrar girin.'),
    notice: z.boolean().refine((read) => read, 'Devam etmek için metni okuyup işaretleyin.'),
  })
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

export type MemberEditInput = z.input<typeof memberEditSchema>
export type MemberEditValues = z.output<typeof memberEditSchema>
export type RegisterInput = z.input<typeof registerSchema>
export type RegisterValues = z.output<typeof registerSchema>
export type MemberFormInput = z.input<typeof memberFormSchema>
export type MemberFormValues = z.output<typeof memberFormSchema>
