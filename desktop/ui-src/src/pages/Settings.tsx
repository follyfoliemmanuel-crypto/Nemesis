import { useEffect, useState } from 'react'
import {
  BellRing,
  Download,
  FolderCog,
  FolderOpen,
  FolderPlus,
  HardDrive,
  Info,
  Moon,
  RotateCcw,
  Save,
  Settings as SettingsIcon,
  ShieldAlert,
  Sun,
  UserRound,
  X,
} from 'lucide-react'
import { call } from '../lib/bridge'
import { errMessage, useApp } from '../lib/app-context'
import { usePickFolder } from '../lib/actions'
import { formatDateTime } from '../lib/format'
import type { ThemeMode } from '../types'
import { Alert, Badge, Button, Card, CardTitle, Field, IconButton, SwitchRow } from '../components/ui'

export function SettingsPage() {
  const { boot, refresh, notify, setTheme, navigate } = useApp()
  const pickFolder = usePickFolder()
  const cfg = boot.config
  const [name, setName] = useState(cfg.assistant_name)
  const [busy, setBusy] = useState<string | null>(null)
  const [autoOrganize, setAutoOrganize] = useState(cfg.auto_organize)
  const [cleanNames, setCleanNames] = useState(cfg.clean_names)
  const [detectDuplicates, setDetectDuplicates] = useState(cfg.detect_duplicates)
  const [dryRunDefault, setDryRunDefault] = useState(cfg.dry_run_default)
  const [events, setEvents] = useState<string[]>(
    cfg.watcher_events && cfg.watcher_events.length ? cfg.watcher_events : ['created', 'moved']
  )

  useEffect(() => {
    setName(cfg.assistant_name)
    setAutoOrganize(cfg.auto_organize)
    setCleanNames(cfg.clean_names)
    setDetectDuplicates(cfg.detect_duplicates)
    setDryRunDefault(cfg.dry_run_default)
    if (cfg.watcher_events && cfg.watcher_events.length) setEvents(cfg.watcher_events)
  }, [
    cfg.assistant_name,
    cfg.auto_organize,
    cfg.clean_names,
    cfg.detect_duplicates,
    cfg.dry_run_default,
    cfg.watcher_events,
  ])

  const updatePermission = boot.permissions.find((item) => item.capability === 'updates.check')

  const toggleNotifications = async (value: boolean) => {
    setBusy('notifications')
    try {
      await call('set_notifications', value)
      await refresh()
    } catch (e) {
      notify('error', errMessage(e))
    } finally {
      setBusy(null)
    }
  }

  const testNotification = async () => {
    try {
      const result = await call<{ ok: boolean }>('test_notification')
      if (result.ok) notify('success', 'Notification envoyée. Regarde en bas à droite de l’écran.')
      else notify('error', 'La notification n’a pas pu être envoyée.')
    } catch (e) {
      notify('error', errMessage(e))
    }
  }

  const openAdmin = async () => {
    setBusy('admin')
    try {
      await call('open_admin')
      notify('success', 'L’espace admin s’ouvre dans une autre fenêtre.')
    } catch (e) {
      notify('error', errMessage(e))
    } finally {
      setBusy(null)
    }
  }

  const checkUpdate = async () => {
    setBusy('update')
    try {
      const result = await call<{ update_available: boolean; latest_version: string | null }>('check_app_update')
      notify('success', result.update_available ? `NEMESIS ${result.latest_version} est disponible.` : 'Tu as la dernière version.')
      await refresh()
    } catch (e) {
      notify('error', errMessage(e))
    } finally {
      setBusy(null)
    }
  }

  const toggleUpdates = async (value: boolean) => {
    setBusy('update-toggle')
    try {
      await call('set_permission', 'updates.check', value ? 'allowed' : 'denied')
      await refresh()
    } catch (e) {
      notify('error', errMessage(e))
    } finally {
      setBusy(null)
    }
  }

  const saveName = async () => {
    setBusy('name')
    try {
      await call('update_settings', { assistant_name: name.trim() })
      notify('success', "Nom de l'assistant enregistré.")
      await refresh()
    } catch (e) {
      notify('error', errMessage(e))
    } finally {
      setBusy(null)
    }
  }

  const changeTheme = async (theme: ThemeMode) => {
    if (theme === cfg.theme) return
    await setTheme(theme)
  }

  const addFolder = async () => {
    const folder = await pickFolder()
    if (!folder) return
    if (cfg.watched_folders.includes(folder)) {
      notify('info', 'Ce dossier est déjà surveillé.')
      return
    }
    setBusy('folders')
    try {
      await call('update_settings', { watched_folders: [...cfg.watched_folders, folder] })
      notify('success', 'Dossier ajouté à la surveillance.')
      await refresh()
    } catch (e) {
      notify('error', errMessage(e))
    } finally {
      setBusy(null)
    }
  }

  const removeFolder = async (folder: string) => {
    if (cfg.watched_folders.length <= 1) {
      notify('warning', 'Conservez au moins un dossier surveillé.')
      return
    }
    setBusy('folders')
    try {
      await call('update_settings', { watched_folders: cfg.watched_folders.filter((f) => f !== folder) })
      notify('success', 'Dossier retiré de la surveillance.')
      await refresh()
    } catch (e) {
      notify('error', errMessage(e))
    } finally {
      setBusy(null)
    }
  }

  const savePreferences = async () => {
    setBusy('prefs')
    try {
      await call('update_settings', {
        auto_organize: autoOrganize,
        clean_names: cleanNames,
        detect_duplicates: detectDuplicates,
        dry_run_default: dryRunDefault,
        watched_events: events,
      })
      notify('success', 'Préférences de surveillance et de tri enregistrées.')
      await refresh()
    } catch (e) {
      notify('error', errMessage(e))
    } finally {
      setBusy(null)
    }
  }

  const toggleAutostart = async (value: boolean) => {
    setBusy('autostart')
    try {
      await call('update_settings', { autostart: value })
      notify('success', value ? 'Démarrage automatique avec Windows activé.' : 'Démarrage automatique désactivé.')
      await refresh()
    } catch (e) {
      notify('error', errMessage(e))
    } finally {
      setBusy(null)
    }
  }

  const restartOnboarding = async () => {
    setBusy('onboarding')
    try {
      await call('reset_onboarding')
      notify('info', "Assistant de configuration réinitialisé.")
      await refresh()
    } catch (e) {
      notify('error', errMessage(e))
    } finally {
      setBusy(null)
    }
  }

  const eventOptions = [
    { id: 'created', label: 'Fichier créé' },
    { id: 'moved', label: 'Fichier déplacé' },
    { id: 'modified', label: 'Fichier modifié' },
  ]

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
        <div className="xl:col-span-7 space-y-4">
          <Card>
            <CardTitle title="Identité & apparence" subtitle="Personnalisez le nom de l'assistant et le thème de l'interface." icon={UserRound} />
            <div className="space-y-4">
              <Field label="Nom de l'assistant" hint="1 à 40 caractères. Affiché dans l'interface et les notifications.">
                <div className="flex gap-2">
                  <input className="input" value={name} maxLength={40} onChange={(event) => setName(event.target.value)} />
                  <Button variant="primary" icon={Save} loading={busy === 'name'} disabled={!name.trim() || name.trim() === cfg.assistant_name} onClick={() => void saveName()}>
                    Enregistrer
                  </Button>
                </div>
              </Field>
              <div>
                <label className="label">Thème</label>
                <div className="grid grid-cols-2 gap-3">
                  {(
                    [
                      ['dark', 'Sombre', Moon, 'Anthracite & bleu nuit, accents violet/bleu'],
                      ['light', 'Clair', Sun, 'Fond lumineux et contrastes doux'],
                    ] as Array<[ThemeMode, string, typeof Moon, string]>
                  ).map(([mode, label, Icon, desc]) => (
                    <button
                      key={mode}
                      type="button"
                      onClick={() => void changeTheme(mode)}
                      className="text-left rounded-2xl p-4"
                      style={{
                        background: cfg.theme === mode ? 'var(--accent-soft)' : 'var(--bg-elevated)',
                        border: `1px solid ${cfg.theme === mode ? 'color-mix(in srgb, var(--accent) 44%, transparent)' : 'var(--border-subtle)'}`,
                        cursor: 'pointer',
                      }}
                    >
                      <div className="flex items-center gap-2">
                        <Icon size={17} style={{ color: cfg.theme === mode ? 'var(--accent)' : 'var(--text-secondary)' }} />
                        <span className="text-[13.5px] font-semibold" style={{ color: 'var(--text-primary)' }}>{label}</span>
                        {cfg.theme === mode && <Badge tone="violet">Actif</Badge>}
                      </div>
                      <div className="text-[11.5px] mt-1" style={{ color: 'var(--text-secondary)' }}>{desc}</div>
                    </button>
                  ))}
                </div>
              </div>
            </div>
          </Card>

          <Card>
            <CardTitle
              title="Dossiers surveillés"
              subtitle="NEMESIS ne lit et ne déplace des fichiers que dans ces dossiers (et les périmètres que vous ajoutez aux permissions)."
              icon={FolderCog}
              action={<Button size="sm" variant="primary" icon={FolderPlus} loading={busy === 'folders'} onClick={() => void addFolder()}>Ajouter un dossier</Button>}
            />
            <div className="space-y-2">
              {cfg.watched_folders.map((folder) => (
                <div key={folder} className="flex items-center gap-3 rounded-xl px-3.5 py-2.5" style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)' }}>
                  <FolderOpen size={16} className="shrink-0" style={{ color: 'var(--accent)' }} />
                  <span className="font-mono-code text-[11.5px] flex-1 min-w-0 break-all" style={{ color: 'var(--text-primary)' }}>{folder}</span>
                  <IconButton
                    title={cfg.watched_folders.length <= 1 ? 'Au moins un dossier est requis' : 'Retirer ce dossier'}
                    icon={X}
                    disabled={busy === 'folders'}
                    onClick={() => void removeFolder(folder)}
                  />
                </div>
              ))}
            </div>
            <div className="hint mt-3">
              Un dossier retiré n'est pas supprimé de votre disque. Les règles et lots existants restent dans l'historique.
            </div>
          </Card>

          <Card>
            <CardTitle title="Surveillance & tri" subtitle="Réglages appliqués par défaut aux analyses et classements." icon={FolderCog} />
            <div className="divide-y" style={{ borderColor: 'var(--border-subtle)' }}>
              <SwitchRow
                title="Organiser automatiquement les nouveaux fichiers"
                description="Chaque nouveau fichier déclenche un classement du dossier concerné. Désactivé par défaut ; les déplacements restent soumis à vos permissions."
                checked={autoOrganize}
                onChange={setAutoOrganize}
              />
              <SwitchRow
                title="Nettoyer les noms de fichiers"
                description="Retire les suffixes « (1) », « - Copie », remplace les tirets bas par des espaces, etc."
                checked={cleanNames}
                onChange={setCleanNames}
              />
              <SwitchRow
                title="Détecter les doublons par SHA-256"
                description="Compare les empreintes des fichiers pour isoler les doublons dans le sous-dossier « Doublons »."
                checked={detectDuplicates}
                onChange={setDetectDuplicates}
              />
              <SwitchRow
                title="Simulation par défaut (aucun fichier déplacé)"
                description="L'aperçu du tri reste toujours une simulation ; ce réglage s'applique aux appels sans mode explicite."
                checked={dryRunDefault}
                onChange={setDryRunDefault}
              />
            </div>
            <div className="mt-3">
              <label className="label">Événements surveillés</label>
              <div className="flex flex-wrap gap-2">
                {eventOptions.map((event) => {
                  const active = events.includes(event.id)
                  return (
                    <button
                      key={event.id}
                      type="button"
                      onClick={() => setEvents((prev) => (prev.includes(event.id) ? prev.filter((e) => e !== event.id) : [...prev, event.id]))}
                      className="rounded-xl px-3 py-2 text-[12px] font-medium"
                      style={{
                        background: active ? 'var(--accent-soft)' : 'var(--bg-elevated)',
                        border: `1px solid ${active ? 'color-mix(in srgb, var(--accent) 40%, transparent)' : 'var(--border-subtle)'}`,
                        color: active ? 'var(--accent)' : 'var(--text-secondary)',
                        cursor: 'pointer',
                      }}
                    >
                      {event.label}
                    </button>
                  )
                })}
              </div>
            </div>
            <div className="flex justify-end mt-4">
              <Button variant="primary" icon={Save} loading={busy === 'prefs'} onClick={() => void savePreferences()}>
                Enregistrer les préférences
              </Button>
            </div>
          </Card>

          <Card>
            <CardTitle title="Démarrage automatique" subtitle="Lancer NEMESIS à l'ouverture de votre session Windows (facultatif)." icon={RotateCcw} />
            <SwitchRow
              title="Démarrer NEMESIS automatiquement avec Windows"
              description="Ajoute un raccourci dans le dossier Démarrage de l'utilisateur courant. Désactivable à tout moment ; la surveillance ne démarre que lorsque l'application est lancée."
              checked={boot.autostart_enabled}
              onChange={(value) => void toggleAutostart(value)}
              disabled={busy === 'autostart'}
            />
          </Card>
        </div>

        <div className="xl:col-span-5 space-y-4">
          <Card>
            <CardTitle
              title="Mises à jour"
              subtitle={
                boot.services.update.update_available
                  ? `La version ${boot.services.update.latest_version} est disponible.`
                  : `Version installée : ${boot.app.version}`
              }
              icon={Download}
              action={
                boot.services.update.update_available && boot.services.update.installable ? (
                  <Button size="sm" variant="primary" onClick={() => window.dispatchEvent(new Event('nemesis:update'))}>
                    Mettre à jour
                  </Button>
                ) : (
                  <Button size="sm" loading={busy === 'update'} disabled={!boot.services.update.enabled} onClick={() => void checkUpdate()}>
                    Vérifier
                  </Button>
                )
              }
            />
            <SwitchRow
              title="Me prévenir des nouvelles versions"
              description="NEMESIS demande à GitHub s'il existe une nouvelle version, puis affiche une notification Windows. Rien ne s'installe sans ton clic."
              checked={updatePermission?.effective_mode === 'allowed'}
              disabled={busy === 'update-toggle' || (updatePermission?.ceiling != null && updatePermission.ceiling !== 'allowed')}
              onChange={(value) => void toggleUpdates(value)}
            />
          </Card>

          <Card>
            <CardTitle
              title="Notifications"
              subtitle="Nouvelles versions, automatisations à valider et messages de tes règles."
              icon={BellRing}
              action={
                boot.notifications.state === 'on' ? (
                  <Button size="sm" onClick={() => void testNotification()}>Tester</Button>
                ) : undefined
              }
            />
            <SwitchRow
              title="Autoriser les notifications Windows"
              checked={boot.notifications.state === 'on'}
              disabled={busy === 'notifications'}
              onChange={(value) => void toggleNotifications(value)}
            />
            {boot.notifications.state === 'on' && boot.notifications.blocked_by_windows && (
              <Alert tone="warning" title="Windows bloque les notifications">
                Elles sont coupées pour tout le PC.{' '}
                <button type="button" className="link" onClick={() => void call('open_windows_notifications')}>
                  Ouvrir les paramètres Windows
                </button>
              </Alert>
            )}
          </Card>

          <Card>
            <CardTitle
              title="Espace admin"
              subtitle="IA, services, sécurité et limites. Réservé au propriétaire de ce PC, avec mot de passe et code."
              icon={ShieldAlert}
              action={
                <Button size="sm" loading={busy === 'admin'} onClick={() => void openAdmin()}>
                  Ouvrir
                </Button>
              }
            />
          </Card>

          <Card>
            <CardTitle title="À propos de NEMESIS" subtitle="Logiciel open source local-first." icon={Info} />
            <div className="space-y-2.5 text-[12.5px]">
              {[
                ['Version', `v${boot.app.version}`],
                ['Licence', 'AGPL-3.0-or-later'],
                ['Plateforme', boot.app.platform],
                ['Mode réseau', boot.network.online ? 'Connecté (services distants optionnels inactifs par défaut)' : 'Local (hors ligne)'],
                ['Surveillance', boot.watcher.mode === 'stopped' ? 'Arrêtée' : `${boot.watcher.mode} · ${boot.dashboard.watcher.watched_folders.length} dossier(s)`],
              ].map(([label, value]) => (
                <div key={label} className="flex items-start justify-between gap-3">
                  <span style={{ color: 'var(--text-secondary)' }}>{label}</span>
                  <span className="font-medium text-right" style={{ color: 'var(--text-primary)' }}>{value}</span>
                </div>
              ))}
            </div>
            <div className="mt-4 rounded-xl p-3" style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)' }}>
              <div className="text-[11px] font-semibold uppercase tracking-wide mb-1.5" style={{ color: 'var(--text-muted)' }}>Dossier local du profil</div>
              <div className="text-[11px] font-mono-code break-all" style={{ color: 'var(--text-secondary)' }}>
                {boot.app.data_dir}
              </div>
              <div className="hint mt-1.5">
                Les exports, sauvegardes, vérifications d'intégrité et l'effacement des données locales sont des opérations
                d'administration réalisées depuis l’espace admin par le propriétaire de l'installation.
              </div>
            </div>
            <div className="mt-4 flex flex-wrap gap-2">
              <Button size="sm" icon={SettingsIcon} loading={busy === 'onboarding'} onClick={() => void restartOnboarding()}>
                Relancer l'assistant de configuration
              </Button>
            </div>
          </Card>

          <Card>
            <CardTitle title="Mode local & services facultatifs" subtitle="Rappel de l'architecture." icon={HardDrive} />
            <div className="space-y-3">
              <Alert tone="success" title="Mode local (toujours actif)">
                Aucun compte, aucun mot de passe, aucun serveur central. Fichiers, règles, historique, rapports et base SQLite restent sur ce PC.
              </Alert>
              <Alert tone="info" title="Services facultatifs">
                IA, Hub Cloud et mises à jour sont configurés globalement par le propriétaire dans l’espace admin. Vous gardez le contrôle
                de vos permissions personnelles et de vos préférences IA.
              </Alert>
              <div className="flex flex-wrap gap-2">
                <Button size="sm" icon={ShieldAlert} onClick={() => navigate('permissions')}>Permissions</Button>
                <Button size="sm" onClick={() => navigate('services')}>Services et extensions</Button>
              </div>
            </div>
          </Card>
        </div>
      </div>
    </div>
  )
}
