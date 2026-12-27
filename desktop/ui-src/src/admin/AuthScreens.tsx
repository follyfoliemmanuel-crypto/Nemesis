import { useState } from 'react'
import {
  AlertTriangle,
  ArrowLeft,
  Check,
  CheckCircle2,
  Copy,
  KeyRound,
  Loader2,
  Lock,
  ShieldCheck,
  Smartphone,
  UserRound,
} from 'lucide-react'
import logo from '../assets/logo.png'
import { call } from '../lib/bridge'
import type { EnrollmentBundle } from './types'
import { Alert, Button, Card, CodeBlock, Field, Modal } from '../components/ui'
import { errMessage } from './context'

function AuthLayout({ title, subtitle, children }: { title: string; subtitle: string; children: React.ReactNode }) {
  return (
    <div
      className="h-full overflow-y-auto"
      style={{
        background:
          'radial-gradient(900px 500px at 15% -10%, color-mix(in srgb, var(--accent) 22%, transparent), transparent 60%), radial-gradient(700px 420px at 100% 0%, color-mix(in srgb, var(--accent-blue) 16%, transparent), transparent 55%), var(--bg-app)',
      }}
    >
      <div className="mx-auto max-w-xl px-4 py-8 md:py-12">
        <div className="flex items-center gap-3 mb-6">
          <div
            className="flex h-12 w-12 items-center justify-center rounded-2xl overflow-hidden shrink-0"
            style={{ background: 'var(--gradient-brand)', boxShadow: 'var(--shadow-glow)' }}
          >
            <img src={logo} alt="" className="h-10 w-10 object-contain" />
          </div>
          <div className="min-w-0">
            <div className="text-[17px] font-bold leading-tight" style={{ color: 'var(--text-primary)' }}>
              {title}
            </div>
            <div className="text-[12px]" style={{ color: 'var(--text-muted)' }}>
              {subtitle}
            </div>
          </div>
        </div>
        {children}
        <div className="mt-5 text-center text-[11px]" style={{ color: 'var(--text-muted)' }}>
          Portail privé du propriétaire de l'installation · accès local uniquement
        </div>
      </div>
    </div>
  )
}

function copyText(text: string) {
  try {
    void navigator.clipboard?.writeText(text)
  } catch {
    // presse-papiers indisponible : l'utilisateur peut sélectionner manuellement
  }
}

export function EnrollmentBundleView({
  bundle,
  title,
  intro,
  confirmLabel,
  onConfirmed,
}: {
  bundle: EnrollmentBundle
  title: string
  intro: string
  confirmLabel: string
  onConfirmed: () => void
}) {
  const [saved, setSaved] = useState(false)
  const [code, setCode] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [copied, setCopied] = useState(false)

  const confirm = async () => {
    const clean = code.replace(/\s+/g, '')
    if (!/^\d{6}$/.test(clean)) {
      setError("Saisissez le code TOTP à 6 chiffres généré par votre application d'authentification.")
      return
    }
    setBusy(true)
    setError(null)
    try {
      await call('confirm_enrollment', clean)
      onConfirmed()
    } catch (e) {
      setError(errMessage(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card className="p-5 md:p-6">
      <div className="flex items-start gap-3 mb-4">
        <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl" style={{ background: 'var(--accent-soft)', color: 'var(--accent)' }}>
          <Smartphone size={19} />
        </span>
        <div>
          <h2 className="text-[16px] font-bold" style={{ color: 'var(--text-primary)' }}>{title}</h2>
          <p className="text-[12.5px] mt-1 leading-relaxed" style={{ color: 'var(--text-secondary)' }}>{intro}</p>
        </div>
      </div>

      <Alert tone="warning" title="Affiché une seule fois">
        Le secret TOTP et les codes de récupération ne seront plus jamais affichés. Conservez-les maintenant dans un endroit sûr
        (gestionnaire de mots de passe ou papier gardé hors ligne). NEMESIS n'en garde aucune copie lisible.
      </Alert>

      <div className="mt-4 space-y-4">
        <div>
          <div className="label flex items-center justify-between gap-2">
            <span>Secret TOTP (saisie manuelle)</span>
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              onClick={() => { copyText(bundle.totp_secret); setCopied(true); window.setTimeout(() => setCopied(false), 1500) }}
            >
              {copied ? <Check size={14} /> : <Copy size={14} />} {copied ? 'Copié' : 'Copier'}
            </button>
          </div>
          <CodeBlock className="select-all break-all whitespace-pre-wrap">{bundle.totp_secret}</CodeBlock>
        </div>

        <div>
          <div className="label">URI otpauth (pour un QR code ou un import)</div>
          <CodeBlock className="select-all break-all whitespace-pre-wrap">{bundle.totp_uri}</CodeBlock>
          <div className="hint mt-1.5">
            Algorithme : {bundle.totp_algorithm || 'SHA1'} · {bundle.totp_digits || 6} chiffres · {bundle.totp_period || 30} secondes.
            Ajoutez ce compte dans une application TOTP compatible (Google Authenticator, Aegis, Bitwarden, etc.).
          </div>
        </div>

        <div>
          <div className="label">Codes de récupération à usage unique</div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
            {bundle.recovery_codes.map((item, index) => (
              <div
                key={`${item}-${index}`}
                className="font-mono-code text-[12px] rounded-lg px-3 py-2 select-all"
                style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)', color: 'var(--text-primary)' }}
              >
                {item}
              </div>
            ))}
          </div>
          <div className="hint mt-1.5">
            Chaque code permet une seule récupération d'urgence (réinitialisation du mot de passe et du TOTP). Utiliser un code révoque tous les autres.
          </div>
        </div>

        <label className="flex items-start gap-2.5 rounded-xl px-3.5 py-3 cursor-pointer text-[12px]" style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)', color: 'var(--text-secondary)' }}>
          <input type="checkbox" className="mt-0.5" checked={saved} onChange={(event) => setSaved(event.target.checked)} />
          <span>
            J'ai enregistré le secret TOTP dans mon application d'authentification et conservé mes codes de récupération. Je comprends
            que sans eux, l'accès ADMIN ne pourra pas être récupéré.
          </span>
        </label>

        {saved && (
          <div className="space-y-3">
            <Field label="Code TOTP actuel (6 chiffres)" hint="Saisissez le code affiché par votre application pour confirmer l'enrôlement.">
              <input
                className="input font-mono-code text-[16px] tracking-[0.35em]"
                value={code}
                onChange={(event) => setCode(event.target.value.replace(/[^\d\s]/g, '').slice(0, 7))}
                placeholder="000000"
                inputMode="numeric"
                autoComplete="one-time-code"
                autoFocus
              />
            </Field>
            {error && <Alert tone="danger" title="Confirmation impossible">{error}</Alert>}
            <Button variant="primary" icon={CheckCircle2} loading={busy} onClick={() => void confirm()}>
              {confirmLabel}
            </Button>
          </div>
        )}
      </div>
    </Card>
  )
}

export function EnrollmentScreen({ onEnrolled }: { onEnrolled: () => void }) {
  const [username, setUsername] = useState('')
  const [displayName, setDisplayName] = useState('')
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [bundle, setBundle] = useState<EnrollmentBundle | null>(null)

  const submit = async () => {
    setError(null)
    if (!username.trim()) {
      setError("Indiquez un nom d'utilisateur pour le propriétaire.")
      return
    }
    if (password.length < 12) {
      setError('Le mot de passe doit contenir au moins 12 caractères.')
      return
    }
    if (password !== confirm) {
      setError('Les deux mots de passe ne correspondent pas.')
      return
    }
    setBusy(true)
    try {
      const result = await call<EnrollmentBundle>('begin_enrollment', username.trim(), password, displayName.trim())
      setBundle(result)
      setPassword('')
      setConfirm('')
    } catch (e) {
      setError(errMessage(e))
    } finally {
      setBusy(false)
    }
  }

  if (bundle) {
    return (
      <AuthLayout title="Espace admin" subtitle="Enrôlement du propriétaire — double authentification">
        <EnrollmentBundleView
          bundle={bundle}
          title="Configurer votre application d'authentification"
          intro="Scannez ou saisissez le secret ci-dessous, puis confirmez avec le premier code TOTP pour finaliser la création du propriétaire unique."
          confirmLabel="Confirmer l'enrôlement"
          onConfirmed={onEnrolled}
        />
      </AuthLayout>
    )
  }

  return (
    <AuthLayout title="Espace admin" subtitle="Premier démarrage — création du propriétaire unique">
      <Card className="p-5 md:p-6">
        <div className="flex items-start gap-3 mb-4">
          <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl" style={{ background: 'var(--accent-soft)', color: 'var(--accent)' }}>
            <ShieldCheck size={19} />
          </span>
          <div>
            <h2 className="text-[16px] font-bold" style={{ color: 'var(--text-primary)' }}>Créer le propriétaire de l'installation</h2>
            <p className="text-[12.5px] mt-1 leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
              L’espace admin est réservé à une seule personne : vous. L’application NEMESIS reste sans compte ni mot de passe. Un nouveau couple
              mot de passe + TOTP sera exigé après 120 secondes pour les opérations sensibles.
            </p>
          </div>
        </div>

        <Alert tone="info" title="Mot de passe administrateur">
          12 caractères minimum. Évitez les mots de passe courants, votre nom d'utilisateur ou des suites simples. Le mot de passe
          n'est jamais stocké en clair (dérivation scrypt + sel).
        </Alert>

        <div className="space-y-3 mt-4">
          <Field label="Nom d'utilisateur">
            <input
              className="input"
              value={username}
              onChange={(event) => setUsername(event.target.value)}
              placeholder="proprietaire"
              autoComplete="username"
              maxLength={64}
            />
          </Field>
          <Field label="Nom affiché (facultatif)">
            <input
              className="input"
              value={displayName}
              onChange={(event) => setDisplayName(event.target.value)}
              placeholder="Propriétaire de cet ordinateur"
              maxLength={80}
            />
          </Field>
          <Field label="Mot de passe administrateur">
            <input
              className="input"
              type="password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              autoComplete="new-password"
              placeholder="12 caractères minimum"
            />
          </Field>
          <Field label="Confirmer le mot de passe">
            <input
              className="input"
              type="password"
              value={confirm}
              onChange={(event) => setConfirm(event.target.value)}
              autoComplete="new-password"
              onKeyDown={(event) => { if (event.key === 'Enter') void submit() }}
            />
          </Field>
          {error && <Alert tone="danger" title="Enrôlement impossible">{error}</Alert>}
          <Button variant="primary" icon={KeyRound} loading={busy} onClick={() => void submit()}>
            Générer le secret TOTP et les codes de récupération
          </Button>
        </div>
      </Card>
    </AuthLayout>
  )
}

export function LoginScreen({
  initialUsername = '',
  onAuthenticated,
  onRecover,
}: {
  initialUsername?: string
  onAuthenticated: () => void
  onRecover: () => void
}) {
  const [username, setUsername] = useState(initialUsername)
  const [password, setPassword] = useState('')
  const [totpCode, setTotpCode] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const submit = async () => {
    setError(null)
    if (!username.trim() || !password) {
      setError("Saisissez votre nom d'utilisateur et votre mot de passe.")
      return
    }
    const cleanTotp = totpCode.replace(/\s+/g, '')
    if (!cleanTotp) {
      setError("Saisissez le code TOTP à 6 chiffres de votre application d'authentification.")
      return
    }
    setBusy(true)
    try {
      await call('login', username.trim(), password, cleanTotp)
      setPassword('')
      setTotpCode('')
      onAuthenticated()
    } catch (e) {
      setError(errMessage(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <AuthLayout title="Espace admin" subtitle="Connexion du propriétaire — mot de passe + TOTP obligatoires">
      <Card className="p-5 md:p-6">
        <div className="flex items-start gap-3 mb-4">
          <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl" style={{ background: 'var(--accent-soft)', color: 'var(--accent)' }}>
            <Lock size={19} />
          </span>
          <div>
            <h2 className="text-[16px] font-bold" style={{ color: 'var(--text-primary)' }}>Authentification renforcée</h2>
            <p className="text-[12.5px] mt-1 leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
              Cet espace est privé et protégé côté CORE Python. Les tentatives répétées sont verrouillées temporairement.
            </p>
          </div>
        </div>

        <div className="space-y-3">
          <Field label="Nom d'utilisateur">
            <input
              className="input"
              value={username}
              onChange={(event) => setUsername(event.target.value)}
              autoComplete="username"
              maxLength={64}
            />
          </Field>
          <Field label="Mot de passe">
            <input
              className="input"
              type="password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              autoComplete="current-password"
            />
          </Field>
          <Field label="Code TOTP (6 chiffres)" hint="Obligatoire à chaque connexion. Utilisez un code de récupération si vous avez perdu votre application.">
            <input
              className="input font-mono-code text-[16px] tracking-[0.35em]"
              value={totpCode}
              onChange={(event) => setTotpCode(event.target.value.replace(/[^\d\s]/g, '').slice(0, 7))}
              placeholder="000000"
              inputMode="numeric"
              autoComplete="one-time-code"
              onKeyDown={(event) => { if (event.key === 'Enter') void submit() }}
            />
          </Field>
          {error && <Alert tone="danger" title="Connexion refusée">{error}</Alert>}
          <div className="flex flex-wrap items-center gap-2 pt-1">
            <Button variant="primary" icon={ShieldCheck} loading={busy} onClick={() => void submit()}>
              Se connecter
            </Button>
            <Button variant="ghost" icon={KeyRound} onClick={onRecover} disabled={busy}>
              Code de récupération
            </Button>
          </div>
        </div>
      </Card>
    </AuthLayout>
  )
}

export function RecoverScreen({ onDone, onBack }: { onDone: (username: string) => void; onBack: () => void }) {
  const [recoveryCode, setRecoveryCode] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [bundle, setBundle] = useState<EnrollmentBundle | null>(null)
  const [username, setUsername] = useState('')

  const submit = async () => {
    setError(null)
    if (!recoveryCode.trim()) {
      setError('Saisissez un code de récupération.')
      return
    }
    if (newPassword.length < 12) {
      setError('Le nouveau mot de passe doit contenir au moins 12 caractères.')
      return
    }
    if (newPassword !== confirm) {
      setError('Les deux mots de passe ne correspondent pas.')
      return
    }
    setBusy(true)
    try {
      const result = await call<EnrollmentBundle>('recover', recoveryCode.trim(), newPassword)
      setBundle(result)
      setUsername(result.user?.username || '')
      setNewPassword('')
      setConfirm('')
      setRecoveryCode('')
    } catch (e) {
      setError(errMessage(e))
    } finally {
      setBusy(false)
    }
  }

  if (bundle) {
    return (
      <AuthLayout title="Espace admin" subtitle="Récupération — nouvel enrôlement TOTP">
        <EnrollmentBundleView
          bundle={bundle}
          title="Nouveau secret TOTP après récupération"
          intro="Le code de récupération a été consommé, tous les autres codes et toutes les sessions ont été révoqués. Enregistrez le nouveau secret TOTP et les nouveaux codes, puis confirmez avec un code TOTP."
          confirmLabel="Confirmer le nouvel enrôlement"
          onConfirmed={() => onDone(username)}
        />
      </AuthLayout>
    )
  }

  return (
    <AuthLayout title="Espace admin" subtitle="Récupération d'urgence par code à usage unique">
      <Card className="p-5 md:p-6">
        <div className="flex items-start gap-3 mb-4">
          <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl" style={{ background: 'var(--warning-soft)', color: 'var(--warning)' }}>
            <KeyRound size={19} />
          </span>
          <div>
            <h2 className="text-[16px] font-bold" style={{ color: 'var(--text-primary)' }}>Utiliser un code de récupération</h2>
            <p className="text-[12.5px] mt-1 leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
              Le code est à usage unique. En cas de succès, le mot de passe est remplacé, un nouveau secret TOTP est généré et toutes les
              sessions ADMIN sont révoquées. Les autres codes de récupération deviennent inutilisables.
            </p>
          </div>
        </div>

        <div className="space-y-3">
          <Field label="Code de récupération">
            <input
              className="input font-mono-code"
              value={recoveryCode}
              onChange={(event) => setRecoveryCode(event.target.value)}
              placeholder="XXXX-XXXX-XXXX"
              autoComplete="off"
            />
          </Field>
          <Field label="Nouveau mot de passe (12 caractères minimum)">
            <input
              className="input"
              type="password"
              value={newPassword}
              onChange={(event) => setNewPassword(event.target.value)}
              autoComplete="new-password"
            />
          </Field>
          <Field label="Confirmer le nouveau mot de passe">
            <input
              className="input"
              type="password"
              value={confirm}
              onChange={(event) => setConfirm(event.target.value)}
              autoComplete="new-password"
              onKeyDown={(event) => { if (event.key === 'Enter') void submit() }}
            />
          </Field>
          {error && <Alert tone="danger" title="Récupération impossible">{error}</Alert>}
          <div className="flex flex-wrap gap-2">
            <Button variant="primary" icon={KeyRound} loading={busy} onClick={() => void submit()}>
              Réinitialiser et générer un nouveau TOTP
            </Button>
            <Button variant="ghost" icon={ArrowLeft} onClick={onBack} disabled={busy}>
              Retour à la connexion
            </Button>
          </div>
        </div>
      </Card>
    </AuthLayout>
  )
}

export function ReauthModal({
  windowSeconds,
  onClose,
  onSuccess,
}: {
  windowSeconds: number
  onClose: () => void
  onSuccess: () => void
}) {
  const [password, setPassword] = useState('')
  const [totpCode, setTotpCode] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const submit = async () => {
    setError(null)
    if (!password) {
      setError('Saisissez votre mot de passe administrateur.')
      return
    }
    const clean = totpCode.replace(/\s+/g, '')
    if (!clean) {
      setError("Saisissez le code TOTP à 6 chiffres de votre application d'authentification.")
      return
    }
    setBusy(true)
    try {
      await call('reauthenticate', password, clean)
      setPassword('')
      setTotpCode('')
      onSuccess()
    } catch (e) {
      setError(errMessage(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal
      title="Réauthentification requise"
      subtitle={`Opération sensible : confirmez à nouveau votre mot de passe et votre code TOTP. La confirmation reste valable ${windowSeconds} secondes.`}
      onClose={busy ? () => undefined : onClose}
      size="sm"
      footer={
        <>
          <Button variant="ghost" onClick={onClose} disabled={busy}>Annuler</Button>
          <Button variant="primary" icon={ShieldCheck} loading={busy} onClick={() => void submit()}>
            Confirmer mon identité
          </Button>
        </>
      }
    >
      <div className="space-y-3">
        <Alert tone="info" title="Sécurité renforcée">
          Les capacités sensibles (profils, permissions/plafonds, IA, services, secrets, base de données, paramètres globaux, mises à
          jour) exigent une authentification récente (mot de passe + TOTP), vérifiée côté Python.
        </Alert>
        <Field label="Mot de passe administrateur">
          <input
            className="input"
            type="password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            autoComplete="current-password"
            autoFocus
          />
        </Field>
        <Field label="Code TOTP (6 chiffres)">
          <input
            className="input font-mono-code text-[16px] tracking-[0.35em]"
            value={totpCode}
            onChange={(event) => setTotpCode(event.target.value.replace(/[^\d\s]/g, '').slice(0, 7))}
            placeholder="000000"
            inputMode="numeric"
            autoComplete="one-time-code"
            onKeyDown={(event) => { if (event.key === 'Enter') void submit() }}
          />
        </Field>
        {error && <Alert tone="danger" title="Réauthentification refusée">{error}</Alert>}
      </div>
    </Modal>
  )
}

export function ChangePasswordModal({
  onClose,
  onChanged,
}: {
  onClose: () => void
  onChanged: () => void
}) {
  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const [confirm, setConfirm] = useState('')
  const [totpCode, setTotpCode] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const submit = async () => {
    setError(null)
    if (!current) {
      setError('Saisissez votre mot de passe actuel.')
      return
    }
    if (next.length < 12) {
      setError('Le nouveau mot de passe doit contenir au moins 12 caractères.')
      return
    }
    if (next !== confirm) {
      setError('Les deux nouveaux mots de passe ne correspondent pas.')
      return
    }
    const cleanTotp = totpCode.replace(/\s+/g, '')
    if (!cleanTotp) {
      setError("Saisissez le code TOTP à 6 chiffres.")
      return
    }
    setBusy(true)
    try {
      await call('change_password', current, next, cleanTotp)
      onChanged()
    } catch (e) {
      setError(errMessage(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal
      title="Changer le mot de passe administrateur"
      subtitle="Après le changement, toutes les sessions ADMIN sont révoquées : vous devrez vous reconnecter avec le nouveau mot de passe."
      onClose={busy ? () => undefined : onClose}
      size="sm"
      footer={
        <>
          <Button variant="ghost" onClick={onClose} disabled={busy}>Annuler</Button>
          <Button variant="primary" icon={KeyRound} loading={busy} onClick={() => void submit()}>
            Changer le mot de passe
          </Button>
        </>
      }
    >
      <div className="space-y-3">
        <Field label="Mot de passe actuel">
          <input className="input" type="password" value={current} onChange={(event) => setCurrent(event.target.value)} autoComplete="current-password" autoFocus />
        </Field>
        <Field label="Nouveau mot de passe (12 caractères minimum)">
          <input className="input" type="password" value={next} onChange={(event) => setNext(event.target.value)} autoComplete="new-password" />
        </Field>
        <Field label="Confirmer le nouveau mot de passe">
          <input className="input" type="password" value={confirm} onChange={(event) => setConfirm(event.target.value)} autoComplete="new-password" />
        </Field>
        <Field label="Code TOTP (6 chiffres)">
          <input
            className="input font-mono-code text-[16px] tracking-[0.35em]"
            value={totpCode}
            onChange={(event) => setTotpCode(event.target.value.replace(/[^\d\s]/g, '').slice(0, 7))}
            placeholder="000000"
            inputMode="numeric"
            autoComplete="one-time-code"
          />
        </Field>
        {error && <Alert tone="danger" title="Changement impossible">{error}</Alert>}
      </div>
    </Modal>
  )
}

export function AdminLoadingScreen({ label }: { label: string }) {
  return (
    <div className="h-full flex flex-col items-center justify-center gap-4 px-6" style={{ background: 'var(--bg-app)' }}>
      <div
        className="flex h-20 w-20 items-center justify-center rounded-[26px] overflow-hidden"
        style={{ background: 'var(--gradient-brand)', boxShadow: 'var(--shadow-glow)' }}
      >
        <img src={logo} alt="NEMESIS" className="h-[72px] w-[72px] object-contain" />
      </div>
      <div className="text-lg font-bold tracking-tight" style={{ color: 'var(--text-primary)' }}>
        Espace admin
      </div>
      <div className="flex items-center gap-2 text-xs" style={{ color: 'var(--text-secondary)' }}>
        <Loader2 size={16} className="animate-spin" /> {label}
      </div>
    </div>
  )
}

export function AdminBridgeProblem({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <div className="h-full overflow-y-auto flex items-center justify-center p-5" style={{ background: 'var(--bg-app)' }}>
      <div className="card p-6 md:p-8 max-w-xl w-full">
        <div className="flex items-center gap-3 mb-4">
          <span className="flex h-11 w-11 items-center justify-center rounded-2xl shrink-0" style={{ background: 'var(--danger-soft)', color: 'var(--danger)' }}>
            <AlertTriangle size={22} />
          </span>
          <div>
            <h1 className="text-[17px] font-bold" style={{ color: 'var(--text-primary)' }}>Interface ADMIN non connectée</h1>
            <p className="text-[12px]" style={{ color: 'var(--text-secondary)' }}>
              Cette page doit être ouverte par NEMESIS en mode ADMIN (pont pywebview ADMIN uniquement).
            </p>
          </div>
        </div>
        <CodeBlock className="mb-4 max-h-40 overflow-y-auto whitespace-pre-wrap">{message}</CodeBlock>
        <Button variant="primary" icon={UserRound} onClick={onRetry}>Réessayer</Button>
      </div>
    </div>
  )
}
