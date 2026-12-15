/**
 * Password form rules (FR-05). The backend checks the same rules (auth/schemas.py); these only
 * give the user live hints and stop obviously wrong input before the request.
 */
import { PASSWORD_MIN_LENGTH } from './system-info'

export interface PasswordValues {
  current: string
  next: string
  repeat: string
}

export interface PasswordRuleState {
  minLength: boolean
  letterAndDigit: boolean
}

export function checkPasswordRules(password: string): PasswordRuleState {
  return {
    minLength: password.length >= PASSWORD_MIN_LENGTH,
    letterAndDigit: /\p{L}/u.test(password) && /\p{Nd}/u.test(password),
  }
}

export type PasswordErrors = Partial<Record<keyof PasswordValues, string>>

export function validatePasswordForm(values: PasswordValues): PasswordErrors {
  const errors: PasswordErrors = {}
  const rules = checkPasswordRules(values.next)
  if (!values.current) errors.current = 'Mevcut parolanızı girin.'
  if (!values.next) errors.next = 'Yeni parolayı girin.'
  else if (!rules.minLength) errors.next = `En az ${PASSWORD_MIN_LENGTH} karakter olmalıdır.`
  else if (!rules.letterAndDigit) errors.next = 'En az bir harf ve bir rakam içermelidir.'
  else if (values.current && values.next === values.current)
    errors.next = 'Yeni parola eskisiyle aynı olamaz.'
  if (!values.repeat) errors.repeat = 'Yeni parolayı tekrar girin.'
  else if (values.repeat !== values.next) errors.repeat = 'Parolalar eşleşmiyor.'
  return errors
}
