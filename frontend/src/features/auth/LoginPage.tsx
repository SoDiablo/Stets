import { zodResolver } from '@hookform/resolvers/zod'
import { EyeOff } from 'lucide-react'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { Link, Navigate, useLocation, useNavigate, type Location } from 'react-router'
import { ApiError } from '../../shared/api/client'
import { useAuth } from '../../shared/hooks/useAuth'
import { Button, IconButton } from '../../shared/ui/Button'
import { Checkbox, Field, Input } from '../../shared/ui/Field'
import { InlineAlert } from '../../shared/ui/InlineAlert'
import { EyeIcon } from '../../shared/ui/icons'
import { InstallApp } from '../../shared/pwa/InstallApp'
import { AuthLayout } from './AuthLayout'
import {
  loginSchema,
  readRememberedEmail,
  storeRememberedEmail,
  type LoginValues,
} from './login-schema'
import styles from './LoginPage.module.css'

const LOCKED_TITLE = 'Hesabınız geçici olarak kilitlendi'

interface Problem {
  title: string
  text?: string
  rule?: string
}

/** Turns a failed login into the message shown above the button (FR-01, FR-02, BR-16). */
function describeFailure(error: unknown): Problem {
  if (!(error instanceof ApiError)) {
    return {
      title: 'Giriş yapılamadı',
      text: 'Beklenmeyen bir hata oluştu. Lütfen tekrar deneyin.',
    }
  }
  if (error.code === 'ACCOUNT_LOCKED') {
    // "Hesabınız geçici olarak kilitlendi. 3 hatalı deneme yapıldı. 15 dakika sonra …"
    const text = error.message.startsWith(LOCKED_TITLE)
      ? error.message.slice(LOCKED_TITLE.length).replace(/^\.\s*/, '')
      : error.message
    return { title: LOCKED_TITLE, text, rule: 'FR-02' }
  }
  return { title: 'Giriş yapılamadı', text: error.message }
}

export function LoginPage() {
  const { status, login, sessionExpired } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [showPassword, setShowPassword] = useState(false)
  const [problem, setProblem] = useState<Problem | null>(null)
  // Read storage once, on mount.
  const [defaultValues] = useState<LoginValues>(() => {
    const email = readRememberedEmail()
    return { email, password: '', remember: email !== '' }
  })

  const {
    register,
    handleSubmit,
    setError,
    setFocus,
    formState: { errors, isSubmitting },
  } = useForm<LoginValues>({ resolver: zodResolver(loginSchema), defaultValues })

  if (status === 'authenticated') {
    const from = (location.state as { from?: Location } | null)?.from
    return <Navigate to={from?.pathname ?? '/'} replace />
  }

  const onSubmit = async (values: LoginValues) => {
    setProblem(null)
    try {
      await login(values.email, values.password)
      storeRememberedEmail(values.remember ? values.email : null)
      const from = (location.state as { from?: Location } | null)?.from
      navigate(from ? `${from.pathname}${from.search}` : '/', { replace: true })
    } catch (error) {
      if (error instanceof ApiError && error.code === 'VALIDATION_ERROR') {
        const fields = error.fieldErrors
        for (const name of ['email', 'password'] as const) {
          if (fields[name]) setError(name, { message: fields[name] })
        }
        const first = (['email', 'password'] as const).find((name) => fields[name])
        if (first) {
          setFocus(first)
          return
        }
      }
      setProblem(describeFailure(error))
    }
  }

  return (
    <AuthLayout>
      <title>Giriş — STETS</title>
      <form className={styles.form} onSubmit={handleSubmit(onSubmit)} noValidate>
        <h2>Hesabınıza giriş yapın</h2>
        <p className={styles.lead}>
          Devam etmek için e-posta adresiniz ve parolanızla giriş yapın.
        </p>

        {sessionExpired && !problem ? (
          <InlineAlert tone="info" title="Oturumunuz sona erdi">
            30 dakika işlem yapılmadı veya hesabınıza başka bir yerden giriş yapıldı. Devam etmek
            için tekrar giriş yapın.
          </InlineAlert>
        ) : null}

        <Field label="E-posta adresi" error={errors.email?.message}>
          <Input
            className={styles.control}
            type="email"
            autoComplete="username"
            placeholder="ornek@stets.local"
            {...register('email')}
          />
        </Field>

        <Field label="Parola" error={errors.password?.message}>
          <div className={styles.pw}>
            <Input
              className={styles.control}
              type={showPassword ? 'text' : 'password'}
              autoComplete="current-password"
              {...register('password')}
            />
            <IconButton
              className={styles.toggle}
              label={showPassword ? 'Parolayı gizle' : 'Parolayı göster'}
              aria-pressed={showPassword}
              onClick={() => setShowPassword((shown) => !shown)}
            >
              {showPassword ? <EyeOff /> : <EyeIcon />}
            </IconButton>
          </div>
        </Field>

        <div className={styles.between}>
          <Checkbox label="Beni Hatırla" {...register('remember')} />
          <Link className={styles.link} to="/parola-sifirla">
            Parolamı Unuttum
          </Link>
        </div>

        <Button type="submit" size="lg" block busy={isSubmitting} busyText="Giriş yapılıyor…">
          Giriş Yap
        </Button>

        <p>
          Üye hesabınız yok mu?{' '}
          <Link className={styles.link} to="/kayit">
            Hesap oluştur
          </Link>
        </p>

        <InstallApp dismissible />

        {problem ? (
          <InlineAlert tone="danger" title={problem.title} rule={problem.rule}>
            {problem.text}
          </InlineAlert>
        ) : null}
      </form>
    </AuthLayout>
  )
}
