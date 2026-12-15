import { useMutation } from '@tanstack/react-query'
import { Check, Circle, EyeOff } from 'lucide-react'
import { useState, type FormEvent, type ReactNode } from 'react'
import { authApi } from '../../shared/api/auth'
import { ApiError } from '../../shared/api/client'
import { Button } from '../../shared/ui/Button'
import { Card } from '../../shared/ui/Card'
import { Field, Input } from '../../shared/ui/Field'
import { InlineAlert } from '../../shared/ui/InlineAlert'
import { EyeIcon } from '../../shared/ui/icons'
import { useToast } from '../../shared/ui/toast-context'
import {
  checkPasswordRules,
  validatePasswordForm,
  type PasswordErrors,
  type PasswordValues,
} from './password-rules'
import { PASSWORD_MIN_LENGTH } from './system-info'
import styles from './SettingsPage.module.css'

const EMPTY: PasswordValues = { current: '', next: '', repeat: '' }

/** The backend's answer as one sentence for the alert above the button. */
function describeError(error: unknown): string {
  if (!(error instanceof ApiError)) return 'Beklenmeyen bir hata oluştu. Lütfen tekrar deneyin.'
  const fields = error.fieldErrors
  const fieldMessage = fields.current_password ?? fields.new_password
  return fieldMessage && fieldMessage !== error.message ? fieldMessage : error.message
}

export function PasswordChangeCard() {
  const toast = useToast()
  const [values, setValues] = useState<PasswordValues>(EMPTY)
  const [errors, setErrors] = useState<PasswordErrors>({})
  const [shown, setShown] = useState(false)
  const rules = checkPasswordRules(values.next)

  const mutation = useMutation({
    mutationFn: (form: PasswordValues) => authApi.changePassword(form.current, form.next),
    onSuccess: () => {
      setValues(EMPTY)
      setErrors({})
      setShown(false)
      toast.show('Parolanız değiştirildi.')
    },
  })

  const update = (name: keyof PasswordValues) => (value: string) => {
    setValues((previous) => ({ ...previous, [name]: value }))
    // Clear the field's error while the user fixes it; the mismatch is checked live below.
    setErrors((previous) => ({ ...previous, [name]: undefined }))
    if (mutation.isError) mutation.reset()
  }

  const onSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const found = validatePasswordForm(values)
    setErrors(found)
    if (Object.values(found).some(Boolean)) return
    mutation.mutate(values)
  }

  const mismatch =
    values.repeat !== '' && values.next !== '' && values.repeat !== values.next
      ? 'Parolalar eşleşmiyor.'
      : undefined
  const type = shown ? 'text' : 'password'

  return (
    <Card title="Parola Değiştir" padded>
      <form className={styles.form} onSubmit={onSubmit} noValidate>
        <Field label="Mevcut parola" error={errors.current}>
          <Input
            type={type}
            autoComplete="current-password"
            value={values.current}
            onChange={(event) => update('current')(event.target.value)}
          />
        </Field>

        <Field label="Yeni parola" error={errors.next}>
          <Input
            type={type}
            autoComplete="new-password"
            value={values.next}
            onChange={(event) => update('next')(event.target.value)}
          />
        </Field>

        <ul className={styles.rules} aria-label="Parola kuralları">
          <RuleHint ok={rules.minLength}>En az {PASSWORD_MIN_LENGTH} karakter</RuleHint>
          <RuleHint ok={rules.letterAndDigit}>Harf ve rakam</RuleHint>
        </ul>

        <Field label="Yeni parola (tekrar)" error={errors.repeat ?? mismatch}>
          <Input
            type={type}
            autoComplete="new-password"
            value={values.repeat}
            onChange={(event) => update('repeat')(event.target.value)}
          />
        </Field>

        <div className={styles.formActions}>
          <Button
            variant="ghost"
            icon={shown ? <EyeOff aria-hidden="true" /> : <EyeIcon />}
            aria-pressed={shown}
            onClick={() => setShown((value) => !value)}
          >
            {shown ? 'Parolaları gizle' : 'Parolaları göster'}
          </Button>
          <Button type="submit" busy={mutation.isPending} busyText="Değiştiriliyor…">
            Parolayı Değiştir
          </Button>
        </div>

        {mutation.isError ? (
          <InlineAlert tone="danger" title="Parola değiştirilemedi">
            {` ${describeError(mutation.error)}`}
          </InlineAlert>
        ) : null}
      </form>
    </Card>
  )
}

function RuleHint({ ok, children }: { ok: boolean; children: ReactNode }) {
  return (
    <li className={ok ? styles.ruleOk : styles.rule} data-ok={ok}>
      {ok ? <Check aria-hidden="true" size={14} /> : <Circle aria-hidden="true" size={14} />}
      <span>{children}</span>
      <span className="visually-hidden">{ok ? ' (karşılandı)' : ' (karşılanmadı)'}</span>
    </li>
  )
}
