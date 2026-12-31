/** /kayit — a visitor opens their own member account (P3-K1). The role is always Üye. */
import { zodResolver } from '@hookform/resolvers/zod'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { Link, Navigate } from 'react-router'
import { ApiError } from '../../shared/api/client'
import { useAuth } from '../../shared/hooks/useAuth'
import { Button } from '../../shared/ui/Button'
import { Field, Input } from '../../shared/ui/Field'
import { InlineAlert } from '../../shared/ui/InlineAlert'
import { AuthLayout } from '../auth/AuthLayout'
import styles from '../auth/LoginPage.module.css'
import { membersApi } from './api'
import { registerSchema, type RegisterInput, type RegisterValues } from './member-schema'

const SERVER_FIELDS = ['full_name', 'email', 'phone', 'password'] as const

export function RegisterPage() {
  const { status, login } = useAuth()
  const [problem, setProblem] = useState<string | null>(null)
  /** The account exists but the automatic login failed: do not register a second time. */
  const [registered, setRegistered] = useState(false)
  const {
    register,
    handleSubmit,
    setError,
    setFocus,
    formState: { errors, isSubmitting },
  } = useForm<RegisterInput, unknown, RegisterValues>({
    resolver: zodResolver(registerSchema),
    defaultValues: { full_name: '', email: '', phone: '', password: '', repeat: '' },
  })

  // Also the way out after a successful registration: login() sets the session.
  if (status === 'authenticated') return <Navigate to="/" replace />

  const onSubmit = async ({ full_name, email, phone, password }: RegisterValues) => {
    setProblem(null)
    try {
      await membersApi.register({ full_name, email, phone, password })
    } catch (error) {
      const fields = error instanceof ApiError ? error.fieldErrors : {}
      const invalid = SERVER_FIELDS.filter((name) => fields[name])
      for (const name of invalid) setError(name, { message: fields[name] })
      if (invalid.length > 0) setFocus(invalid[0])
      else
        setProblem(
          error instanceof ApiError ? error.message : 'Hesap oluşturulamadı. Tekrar deneyin.',
        )
      return
    }
    try {
      await login(email, password)
    } catch {
      setRegistered(true)
    }
  }

  return (
    <AuthLayout>
      <title>Hesap oluştur — STETS</title>
      {registered ? (
        <div className={styles.form}>
          <h2>Hesabınız oluşturuldu</h2>
          <p className={styles.lead}>
            E-posta adresiniz ve parolanızla <Link to="/giris">giriş yapabilirsiniz</Link>.
          </p>
        </div>
      ) : (
        <form className={styles.form} onSubmit={handleSubmit(onSubmit)} noValidate>
          <h2>Üye hesabı oluşturun</h2>
          <p className={styles.lead}>
            Randevu almak ve aboneliğinizi görmek için bilgilerinizi girin.
          </p>

          <Field label="Ad Soyad" error={errors.full_name?.message}>
            <Input className={styles.control} autoComplete="name" {...register('full_name')} />
          </Field>
          <Field label="E-posta adresi" error={errors.email?.message}>
            <Input
              className={styles.control}
              type="email"
              autoComplete="username"
              {...register('email')}
            />
          </Field>
          <Field label="Telefon" error={errors.phone?.message}>
            <Input
              className={styles.control}
              type="tel"
              autoComplete="tel"
              placeholder="0532 000 00 00"
              {...register('phone')}
            />
          </Field>
          <Field
            label="Parola"
            error={errors.password?.message}
            hint="En az 8 karakter; bir harf ve bir rakam içermelidir."
          >
            <Input
              className={styles.control}
              type="password"
              autoComplete="new-password"
              {...register('password')}
            />
          </Field>
          <Field label="Parola (tekrar)" error={errors.repeat?.message}>
            <Input
              className={styles.control}
              type="password"
              autoComplete="new-password"
              {...register('repeat')}
            />
          </Field>

          <Button type="submit" size="lg" block busy={isSubmitting} busyText="Hesap oluşturuluyor…">
            Hesap Oluştur
          </Button>
          {problem ? (
            <InlineAlert tone="danger" title="Hesap oluşturulamadı">
              {problem}
            </InlineAlert>
          ) : null}
          <p>
            Zaten hesabınız var mı?{' '}
            <Link className={styles.link} to="/giris">
              Giriş yap
            </Link>
          </p>
        </form>
      )}
    </AuthLayout>
  )
}
