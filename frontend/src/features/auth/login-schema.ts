import { z } from 'zod'

export const loginSchema = z.object({
  email: z
    .string()
    .trim()
    .min(1, 'E-posta adresi zorunludur.')
    .pipe(z.email('Geçerli bir e-posta adresi girin.')),
  password: z.string().min(1, 'Parola zorunludur.'),
  remember: z.boolean(),
})

export type LoginValues = z.infer<typeof loginSchema>

/** "Beni Hatırla" stores only the e-mail address — never a password or token (D-11). */
export const REMEMBERED_EMAIL_KEY = 'stets.v1.rememberedEmail'

export function readRememberedEmail(): string {
  try {
    return window.localStorage.getItem(REMEMBERED_EMAIL_KEY) ?? ''
  } catch {
    return '' // storage disabled (private mode)
  }
}

export function storeRememberedEmail(email: string | null): void {
  try {
    if (email) window.localStorage.setItem(REMEMBERED_EMAIL_KEY, email)
    else window.localStorage.removeItem(REMEMBERED_EMAIL_KEY)
  } catch {
    // Storage disabled: remembering is a convenience only.
  }
}
