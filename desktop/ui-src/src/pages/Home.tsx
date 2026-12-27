import { useRef, useState } from 'react'
import { ArrowRight, CalendarClock, Check, FileText, FolderInput, FolderOpen, FolderPlus, Loader2, Repeat, ScanSearch, ShieldCheck, Undo2 } from 'lucide-react'
import logo from '../assets/logo.png'
import { call } from '../lib/bridge'
import { errMessage, useApp } from '../lib/app-context'
import { usePickFolder } from '../lib/actions'
import { relativeTime } from '../lib/format'
import type { AssistantPlan, AssistantRun } from '../types'
import { Badge, Button } from '../components/ui'

const SUGGESTIONS = [
  { icon: FolderInput, text: 'Range mes téléchargements' },
  { icon: FileText, text: 'Range les PDF de mes téléchargements' },
  { icon: ScanSearch, text: 'Analyse mes téléchargements' },
  { icon: CalendarClock, text: 'Chaque vendredi à 18 h, range mes téléchargements' },
]
const FILES_PREVIEW = 6

const folderName = (path: string) => path.split(/[\\/]/).filter(Boolean).pop() || path

export function HomePage() {
  const { boot, refresh, notify, navigate, openConfirmations } = useApp()
  const pickFolder = usePickFolder()
  const [text, setText] = useState('')
  const [request, setRequest] = useState('')
  const [plan, setPlan] = useState<AssistantPlan | null>(null)
  const [done, setDone] = useState<AssistantRun | null>(null)
  const [busy, setBusy] = useState<'prepare' | 'run' | null>(null)
  const [showAll, setShowAll] = useState(false)
  const inputRef = useRef<HTMLInputElement | null>(null)

  const prepare = async (value: string, folder?: string) => {
    const wanted = value.trim()
    if (!wanted || busy) return
    setBusy('prepare')
    setDone(null)
    setShowAll(false)
    setRequest(wanted)
    try {
      setPlan(
        await call<AssistantPlan>(
          'assistant_prepare',
          wanted,
          folder ?? null,
          Intl.DateTimeFormat().resolvedOptions().timeZone || null
        )
      )
    } catch (e) {
      setPlan(null)
      notify('error', errMessage(e))
    } finally {
      setBusy(null)
    }
  }

  const run = async () => {
    if (!plan?.plan_id || busy) return
    setBusy('run')
    try {
      const result = await call<AssistantRun>('assistant_run', plan.plan_id)
      setDone(result)
      setPlan(null)
      if (result.ok) setText('')
      await refresh()
    } catch (e) {
      setPlan(null)
      notify('error', errMessage(e))
    } finally {
      setBusy(null)
    }
  }

  const authorise = async (path: string | null) => {
    const folder = path || (await pickFolder())
    if (!folder) return
    try {
      if (!boot.config.watched_folders.includes(folder)) {
        await call('update_settings', { watched_folders: [...boot.config.watched_folders, folder] })
        await refresh()
      }
      await prepare(request, folder)
    } catch (e) {
      notify('error', errMessage(e))
    }
  }

  const use = (value: string) => {
    setText(value)
    void prepare(value)
  }

  const askAI = () => {
    try {
      window.sessionStorage.setItem('nemesis:draft', request)
    } catch {
      // stockage indisponible : la question sera à retaper
    }
    navigate('assistant')
  }

  const lastBatch = boot.activity.batches.find((batch) => batch.active > 0)
  const folders = boot.config.watched_folders.length
  const active = boot.dashboard.rules.active
  const moved = boot.dashboard.files.active_moves
  const files = plan ? (showAll ? plan.files : plan.files.slice(0, FILES_PREVIEW)) : []
  const categories = Object.entries(plan?.details.categories || {})

  return (
    <div className="home">
      <div className="home-hero">
        <img src={logo} alt="" />
        <h1 className="home-title">Que veux-tu que je fasse ?</h1>
      </div>

      <form
        className="ask"
        onSubmit={(event) => {
          event.preventDefault()
          void prepare(text)
        }}
      >
        <input
          ref={inputRef}
          value={text}
          maxLength={500}
          onChange={(event) => setText(event.target.value)}
          placeholder="Range mes téléchargements"
          aria-label="Ta demande"
          autoFocus
        />
        <button type="submit" className="btn btn-primary" disabled={!text.trim() || busy !== null}>
          {busy === 'prepare' ? <Loader2 size={16} className="animate-spin" /> : <ArrowRight size={16} />}
          Préparer
        </button>
      </form>
      <p className="home-hint">Rien ne bouge avant ton accord. Fonctionne sans Internet.</p>

      {!plan && !done && (
        <div className="home-chips">
          {SUGGESTIONS.map((item) => (
            <button key={item.text} type="button" className="suggestion" onClick={() => use(item.text)} disabled={busy !== null}>
              <item.icon size={18} aria-hidden />
              {item.text}
            </button>
          ))}
        </div>
      )}

      {plan && (
        <section className="card plan" aria-live="polite">
          <div className="plan-head">
            <div className="min-w-0">
              {plan.status === 'ready' && <p className="plan-kicker">Voici ce que je vais faire</p>}
              <h2>{plan.title}</h2>
            </div>
            {plan.status === 'ready' && <Badge tone="warning">Attend ton accord</Badge>}
          </div>

          {plan.steps.length > 0 && (
            <ol className="plan-steps">
              {plan.steps.map((step) => (
                <li key={step}>{step}</li>
              ))}
            </ol>
          )}

          {categories.length > 0 && plan.kind === 'scan' && (
            <ul className="plan-categories">
              {categories.map(([name, count]) => (
                <li key={name}>
                  <span>{name}</span>
                  <strong>{count}</strong>
                </li>
              ))}
            </ul>
          )}

          {files.length > 0 && (
            <div className="plan-files">
              {files.map((file) => (
                <div key={`${file.name}-${file.destination}`} className="plan-file">
                  <span title={file.name}>{file.name}</span>
                  <ArrowRight size={13} aria-hidden />
                  <span title={file.destination}>{file.destination}</span>
                </div>
              ))}
              {plan.total > files.length && (
                showAll ? (
                  <p className="home-hint">Et {plan.total - files.length} autres fichiers, traités de la même façon.</p>
                ) : (
                  <button type="button" className="link" onClick={() => setShowAll(true)}>
                    Voir les {plan.total} fichiers
                  </button>
                )
              )}
            </div>
          )}

          <p className="plan-message">{plan.message}</p>

          <div className="plan-actions">
            {plan.status === 'ready' && (
              <>
                <Button variant="primary" icon={Check} loading={busy === 'run'} onClick={() => void run()}>
                  {plan.kind === 'rule' ? 'Créer' : 'Lancer'}
                </Button>
                <Button variant="ghost" disabled={busy !== null} onClick={() => setPlan(null)}>
                  Ne rien faire
                </Button>
                {plan.kind === 'sort' && (
                  <Button variant="ghost" icon={Repeat} disabled={busy !== null} onClick={() => use(`Chaque vendredi à 18 h, ${request.charAt(0).toLowerCase()}${request.slice(1)}`)}>
                    Le faire chaque vendredi
                  </Button>
                )}
              </>
            )}
            {plan.status === 'needs_folder' && (
              <Button variant="primary" icon={FolderPlus} onClick={() => void authorise(plan.folder)}>
                {plan.folder ? 'Autoriser ce dossier' : 'Choisir un dossier'}
              </Button>
            )}
            {plan.status === 'needs_choice' &&
              plan.folders.map((folder) => (
                <Button key={folder} icon={FolderOpen} title={folder} onClick={() => void prepare(request, folder)}>
                  {folderName(folder)}
                </Button>
              ))}
            {plan.status === 'blocked' && (
              <Button icon={ShieldCheck} onClick={() => navigate('permissions')}>Voir les autorisations</Button>
            )}
            {plan.status === 'unknown' && boot.ai.available && (
              <Button onClick={askAI}>Poser la question à l’IA</Button>
            )}
            {plan.status !== 'ready' && (
              <Button variant="ghost" onClick={() => { setPlan(null); inputRef.current?.focus() }}>
                {plan.status === 'info' ? 'Fermer' : 'Reformuler'}
              </Button>
            )}
          </div>
        </section>
      )}

      {done && (
        <section className="card plan" aria-live="polite">
          <div className="plan-head">
            <h2>{done.message}</h2>
            <Badge tone={done.ok ? 'success' : 'danger'}>{done.ok ? 'Terminé' : 'Non abouti'}</Badge>
          </div>
          <div className="plan-actions">
            {done.undoable && (
              <Button icon={Undo2} onClick={() => void prepare('Annule')}>Annuler ce rangement</Button>
            )}
            {done.kind === 'rule' && done.ok && <Button onClick={() => navigate('rules')}>Voir mes règles</Button>}
            <Button variant="ghost" onClick={() => setDone(null)}>Fermer</Button>
          </div>
        </section>
      )}

      {boot.confirmations.length > 0 && (
        <div className="home-row">
          <span>
            {boot.confirmations.length === 1 ? 'Une automatisation attend ton accord.' : `${boot.confirmations.length} automatisations attendent ton accord.`}
          </span>
          <Button size="sm" onClick={openConfirmations}>Examiner</Button>
        </div>
      )}

      {!plan && !done && (
        <div className="home-stats">
          <button type="button" onClick={() => navigate('settings')}>
            <strong>{folders}</strong>
            {folders > 1 ? 'dossiers surveillés' : 'dossier surveillé'}
          </button>
          <button type="button" onClick={() => navigate('automations')}>
            <strong>{active}</strong>
            {active > 1 ? 'automatisations actives' : 'automatisation active'}
          </button>
          <button type="button" onClick={() => navigate('activity')}>
            <strong>{moved}</strong>
            {moved > 1 ? 'fichiers rangés' : 'fichier rangé'}
          </button>
        </div>
      )}

      {lastBatch && !plan && !done && (
        <div className="home-row">
          <span>
            Dernier rangement : {lastBatch.active} fichier{lastBatch.active > 1 ? 's' : ''}, {relativeTime(lastBatch.created_at)}
          </span>
          <Button size="sm" icon={Undo2} onClick={() => void prepare('Annule')}>Annuler</Button>
        </div>
      )}
    </div>
  )
}
