import { useState } from 'react'
import { CheckCircle2 } from 'lucide-react'
import type { Provider } from '@supabase/supabase-js'
import { supabase } from '@/lib/supabase'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'

type Mode = 'signin' | 'signup'

const PROMISES = [
  'Every call comes with a quote from the abstract, so you can see why.',
  'Anything the model is unsure about is kept, never silently dropped.',
  'Your question, criteria and decisions are recorded for your methods section.',
]

export function LoginPage() {
  const [mode, setMode] = useState<Mode>('signin')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  if (!supabase) return null
  const client = supabase

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError(null)
    setNotice(null)
    const result =
      mode === 'signin'
        ? await client.auth.signInWithPassword({ email, password })
        : await client.auth.signUp({
            email,
            password,
            options: { emailRedirectTo: window.location.origin },
          })
    setBusy(false)
    if (result.error) {
      setError(result.error.message)
    } else if (mode === 'signup' && !result.data.session) {
      setNotice('Check your email to confirm your account, then sign in.')
    }
    // On success the AuthGate sees the new session and shows the app.
  }

  async function magicLink() {
    if (!email) {
      setError('Enter your email first.')
      return
    }
    setBusy(true)
    setError(null)
    const { error: err } = await client.auth.signInWithOtp({
      email,
      options: { emailRedirectTo: window.location.origin },
    })
    setBusy(false)
    if (err) setError(err.message)
    else setNotice('We emailed you a sign-in link.')
  }

  async function oauth(provider: Provider) {
    setBusy(true)
    setError(null)
    const { error: err } = await client.auth.signInWithOAuth({
      provider,
      options: { redirectTo: window.location.origin },
    })
    // On success the browser leaves for the provider; only an error comes back here.
    if (err) {
      setBusy(false)
      setError(err.message)
    }
  }

  async function guest() {
    setBusy(true)
    setError(null)
    const { error: err } = await client.auth.signInAnonymously()
    setBusy(false)
    if (err) setError(`We couldn't start a guest session: ${err.message}`)
  }

  return (
    <main className="flex min-h-dvh items-center justify-center bg-page p-4 sm:p-8">
      <div className="grid w-full max-w-5xl items-center gap-10 md:grid-cols-2">
        <div>
          <p className="mb-3 text-lg font-bold text-primary">LitPrism</p>
          <h1 className="text-[28px] leading-tight font-bold text-ink md:text-4xl">
            Screen articles faster, and show your work.
          </h1>
          <ul className="mt-6 space-y-3">
            {PROMISES.map((p) => (
              <li key={p} className="flex gap-3 text-text-2">
                <CheckCircle2 className="mt-0.5 size-5 shrink-0 text-primary" aria-hidden="true" />
                <span>{p}</span>
              </li>
            ))}
          </ul>
        </div>

        <div className="rounded-xl border border-line bg-surface p-6 shadow-sm">
          <h2 className="mb-4 text-xl font-semibold text-ink">
            {mode === 'signin' ? 'Sign in to your reviews' : 'Create an account'}
          </h2>

          <div className="grid gap-2">
            <Button
              type="button"
              variant="outline"
              className="h-11"
              disabled={busy}
              onClick={() => void oauth('google')}
            >
              Continue with Google
            </Button>
            <Button
              type="button"
              variant="outline"
              className="h-11"
              disabled={busy}
              onClick={() => void oauth('github')}
            >
              Continue with GitHub
            </Button>
          </div>

          <div className="my-5 flex items-center gap-3 text-xs text-text-3" aria-hidden="true">
            <span className="h-px flex-1 bg-line" />
            or use your email
            <span className="h-px flex-1 bg-line" />
          </div>

          <form onSubmit={submit} className="flex flex-col gap-3.5">
            <div className="flex flex-col gap-1.5">
              <label htmlFor="login-email" className="text-[13px] font-medium text-ink">
                Email
              </label>
              <Input
                id="login-email"
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="h-11"
              />
            </div>
            <div className="flex flex-col gap-1.5">
              <label htmlFor="login-password" className="text-[13px] font-medium text-ink">
                Password
              </label>
              <Input
                id="login-password"
                type="password"
                autoComplete={mode === 'signin' ? 'current-password' : 'new-password'}
                required
                minLength={8}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                aria-describedby={mode === 'signup' ? 'login-password-hint' : undefined}
                className="h-11"
              />
              {mode === 'signup' && (
                <p id="login-password-hint" className="text-xs text-text-2">
                  At least 8 characters.
                </p>
              )}
            </div>

            {error && (
              <p role="alert" className="text-[13px] text-error-fg">
                {error}
              </p>
            )}
            {notice && (
              <p role="status" className="text-[13px] text-include-fg">
                {notice}
              </p>
            )}

            <Button type="submit" size="lg" disabled={busy}>
              {mode === 'signin' ? 'Sign in' : 'Create account'}
            </Button>
            <Button type="button" variant="outline" className="h-11" disabled={busy} onClick={magicLink}>
              Email me a sign-in link
            </Button>
          </form>

          <button
            type="button"
            onClick={() => {
              setMode(mode === 'signin' ? 'signup' : 'signin')
              setError(null)
              setNotice(null)
            }}
            className="mt-3 min-h-11 w-full text-[13px] text-text-2 hover:text-ink focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
          >
            {mode === 'signin' ? 'New here? Create an account' : 'Have an account? Sign in'}
          </button>

          <div className="mt-2 border-t border-line pt-4">
            <Button type="button" variant="ghost" className="h-11 w-full" disabled={busy} onClick={guest}>
              Try it as a guest
            </Button>
            <p className="mt-2 text-center text-xs text-text-2">
              Guests get 5 MB uploads and 5 preview articles a day. Your work is kept 30 days and
              moves to your account when you sign in.
            </p>
          </div>
        </div>
      </div>
    </main>
  )
}
