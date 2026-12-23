import { useEffect, useState } from 'react'
import {
  AlertTriangle,
  Archive,
  Database,
  Download,
  FileJson,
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
  Trash2,
  Upload,
  UserRound,
  X,
} from 'lucide-react'
import { call } from '../lib/bridge'
import { errMessage, useApp } from '../lib/app-context'
import { usePickFile, usePickFolder } from '../lib/actions'
import { formatDateTime } from '../lib/format'
import type { AboutInfo, ThemeMode } from '../types'
import { Alert, Badge, Button, Card, CardTitle, Field, IconButton, Modal, SwitchRow, Toggle } from '../components/ui'

export function SettingsPage() {
  const { boot, refresh, notify, setTheme, navigate } = useApp()
  const pickFolder = usePickFolder()
  const pickFile = usePickFile()
  const cfg = boot.config
  const [name, setName] = useState(cfg.assistant_name)
  const [busy, setBusy] = useState<string | null>(null)
  const [autoOrganize, setAutoOrganize] = useState(cfg.auto_organize)
  const [cleanNames, setCleanNames] = useState(cfg.clean_names)
  const [detectDuplicates, setDetectDuplicates] = useState(cfg.detect_duplicates)
  const [dryRunDefault, setDryRunDefault] = useState(cfg.dry_run_default)
  const [events, setEvents] = useState<string[]>(['created', 'moved'])
  const [about, setAbout] = useState<AboutInfo | null>(null)
  const [lastExport, setLastExport] = useState<{ label: string; path: string } | null>(null)
  const [restorePath, setRestorePath] = useState<string | null>(null)
  const [wipeOpen, setWipeOpen] = useState(false)
  const [wipeText, setWipeText] = useState('')
  const [keepConfig, setKeepConfig] = useState(true)
  const [keepReports, setKeepReports] = useState(false)

  useEffect(() => {
    setName(cfg.assistant_name)
    setAutoOrganize(cfg.auto_organize)
    setCleanNames(cfg.clean_names)
    setDetectDuplicates(cfg.detect_duplicates)
    setDryRunDefault(cfg.dry_run_default)
  }, [cfg.assistant_name, cfg.auto_organize, cfg.clean_names, cfg.detect_duplicates, cfg.dry_run_default])

  useEffect(() => {
    void call<AboutInfo>('get_about')
      .then((info) => setAbout(info))
      .catch(() => undefined)
  }, [boot.app.version])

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

  const runDataAction = async (key: string, label: string, method: string) => {
    setBusy(key)
    try {
      const res = await call<{ ok: boolean; path: string; name: string }>(method)
      setLastExport({ label, path: res.path })
      notify('success', `${label} : ${res.name}`)
      await refresh()
    } catch (e) {
      notify('error', errMessage(e))
    } finally {
      setBusy(null)
    }
  }

  const chooseRestore = async () => {
    const path = await pickFile()
    if (path) setRestorePath(path)
  }

  const doRestore = async () => {
    if (!restorePath) return
    setBusy('restore')
    try {
      await call('restore_config', restorePath)
      notify('success', 'Configuration restaurée. Une sauvegarde de l’ancienne configuration a été créée.')
      setRestorePath(null)
      await refresh()
    } catch (e) {
      notify('error', errMessage(e))
    } finally {
      setBusy(null)
    }
  }

  const doWipe = async () => {
    if (wipeText.trim().toUpperCase() !== 'EFFACER') {
      notify('warning', 'Saisissez EFFACER pour confirmer.')
      return
    }
    setBusy('wipe')
    try {
      await call('wipe_local_data', 'EFFACER', keepConfig, keepReports)
      notify('success', 'Données locales effacées. Une sauvegarde de sécurité a été conservée.')
      setWipeOpen(false)
      setWipeText('')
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

  const openFolder = async (kind: string) => {
    try {
      await call('open_data_folder', kind)
    } catch (e) {
      notify('error', errMessage(e))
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

          <Card>
            <CardTitle title="Données, sauvegardes & restauration" subtitle="Tout est stocké localement dans votre dossier de données NEMESIS." icon={Database} />
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              <Button icon={Download} loading={busy === 'export'} onClick={() => void runDataAction('export', 'Export des données', 'export_data')}>
                Exporter les données (JSON)
              </Button>
              <Button icon={FileJson} loading={busy === 'exportConfig'} onClick={() => void runDataAction('exportConfig', 'Export de la configuration', 'export_config')}>
                Exporter la configuration
              </Button>
              <Button icon={Archive} loading={busy === 'backup'} onClick={() => void runDataAction('backup', 'Sauvegarde de la base', 'backup_database')}>
                Sauvegarder la base locale
              </Button>
              <Button icon={Upload} loading={busy === 'restore'} onClick={() => void chooseRestore()}>
                Restaurer une configuration…
              </Button>
            </div>
            {lastExport && (
              <div className="mt-3">
                <Alert tone="success" title={`${lastExport.label} créé localement`}>
                  <div className="font-mono-code text-[11px] break-all mt-1" style={{ color: 'var(--text-secondary)' }}>{lastExport.path}</div>
                  <div className="mt-2">
                    <Button size="sm" variant="ghost" icon={FolderOpen} onClick={() => void openFolder('exports')}>Ouvrir le dossier des exports</Button>
                  </div>
                </Alert>
              </div>
            )}
            <div className="hint mt-3">
              Les exports ne contiennent aucun secret (clés API et jetons restent dans le coffre chiffré DPAPI et ne sont jamais exportés).
            </div>
            <div className="flex flex-wrap gap-2 mt-3">
              <Button size="sm" variant="ghost" icon={FolderOpen} onClick={() => void openFolder('root')}>Dossier de données</Button>
              <Button size="sm" variant="ghost" icon={FolderOpen} onClick={() => void openFolder('backups')}>Sauvegardes</Button>
              <Button size="sm" variant="ghost" icon={FolderOpen} onClick={() => void openFolder('logs')}>Journaux</Button>
              <Button size="sm" variant="ghost" icon={FolderOpen} onClick={() => void openFolder('reports')}>Rapports</Button>
            </div>
          </Card>
        </div>

        <div className="xl:col-span-5 space-y-4">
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
              <div className="text-[11px] font-semibold uppercase tracking-wide mb-1.5" style={{ color: 'var(--text-muted)' }}>Emplacements locaux</div>
              <div className="space-y-1.5 text-[11px] font-mono-code break-all" style={{ color: 'var(--text-secondary)' }}>
                <div>Données : {boot.app.data_dir}</div>
                <div>Base : {boot.app.db_path}</div>
                <div>Config : {boot.app.config_path}</div>
              </div>
            </div>
            {about && (
              <div className="hint mt-3">
                Dossier de données vérifié · {Object.keys(about.paths).length} emplacement(s) local(aux).
              </div>
            )}
            <div className="mt-4 flex flex-wrap gap-2">
              <Button size="sm" icon={SettingsIcon} loading={busy === 'onboarding'} onClick={() => void restartOnboarding()}>
                Relancer l'assistant de configuration
              </Button>
            </div>
          </Card>

          <Card>
            <CardTitle title="Mode local & mode connecté" subtitle="Rappel de l'architecture." icon={HardDrive} />
            <div className="space-y-3">
              <Alert tone="success" title="Mode local (toujours actif)">
                Aucun compte, aucun serveur central, aucune connexion obligatoire. Fichiers, règles, historique, rapports et base SQLite restent sur ce PC.
              </Alert>
              <Alert tone="info" title="Mode connecté (facultatif)">
                IA distante, Hub Cloud, sauvegarde distante, tâches distantes et mises à jour ne s'activent que si vous les autorisez explicitement dans IA, Services et Permissions.
              </Alert>
              <div className="flex flex-wrap gap-2">
                <Button size="sm" icon={ShieldAlert} onClick={() => navigate('permissions')}>Permissions</Button>
                <Button size="sm" icon={Upload} onClick={() => navigate('services')}>Services et extensions</Button>
              </div>
            </div>
          </Card>

          <Card style={{ borderColor: 'color-mix(in srgb, var(--danger) 32%, transparent)' }}>
            <CardTitle
              title="Zone sensible"
              subtitle="Efface uniquement les données locales NEMESIS. Vos fichiers personnels ne sont jamais supprimés par cette action."
              icon={AlertTriangle}
            />
            <div className="rounded-xl p-3.5" style={{ background: 'var(--danger-soft)', border: '1px solid color-mix(in srgb, var(--danger) 26%, transparent)' }}>
              <div className="text-[12.5px] leading-relaxed" style={{ color: 'var(--text-primary)' }}>
                L'effacement supprime le journal, les règles, les lots, les confirmations et les rapports locaux. Une sauvegarde de la base est
                créée automatiquement avant l'effacement. Les clés API sont supprimées si vous réinitialisez la configuration.
              </div>
              <Button variant="danger" icon={Trash2} className="mt-3" onClick={() => { setWipeText(''); setWipeOpen(true) }}>
                Effacer les données locales…
              </Button>
            </div>
          </Card>
        </div>
      </div>

      {restorePath && (
        <Modal
          title="Restaurer cette configuration ?"
          subtitle="La configuration actuelle sera sauvegardée automatiquement avant remplacement."
          onClose={() => setRestorePath(null)}
          size="sm"
          footer={
            <>
              <Button variant="ghost" onClick={() => setRestorePath(null)} disabled={busy === 'restore'}>Annuler</Button>
              <Button variant="primary" icon={Upload} loading={busy === 'restore'} onClick={() => void doRestore()}>Restaurer la configuration</Button>
            </>
          }
        >
          <div className="rounded-xl px-3.5 py-3 font-mono-code text-[11.5px] break-all" style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)', color: 'var(--text-primary)' }}>
            {restorePath}
          </div>
          <div className="hint mt-3">
            Seules les clés de configuration connues sont reprises. Les clés API et secrets ne sont jamais lus depuis un fichier importé.
          </div>
        </Modal>
      )}

      {wipeOpen && (
        <Modal
          title="Effacer les données locales NEMESIS"
          subtitle="Action irréversible pour le journal, les règles et les rapports (hors sauvegarde de sécurité créée avant)."
          onClose={() => setWipeOpen(false)}
          size="md"
          footer={
            <>
              <Button variant="ghost" onClick={() => setWipeOpen(false)} disabled={busy === 'wipe'}>Annuler</Button>
              <Button variant="danger" icon={Trash2} loading={busy === 'wipe'} disabled={wipeText.trim().toUpperCase() !== 'EFFACER'} onClick={() => void doWipe()}>
                Effacer définitivement
              </Button>
            </>
          }
        >
          <div className="space-y-4">
            <Alert tone="danger" title="Vos fichiers personnels ne sont pas concernés">
              Cette action n'efface que la base locale NEMESIS, les journaux, les rapports et les exports. Aucun fichier de vos dossiers surveillés n'est supprimé.
            </Alert>
            <div className="space-y-2">
              <div className="flex items-center justify-between gap-3 rounded-xl px-3.5 py-3" style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)' }}>
                <div>
                  <div className="text-[12.5px] font-medium" style={{ color: 'var(--text-primary)' }}>Conserver la configuration</div>
                  <div className="text-[11px]" style={{ color: 'var(--text-secondary)' }}>Dossiers surveillés, nom, thème et préférences sont conservés.</div>
                </div>
                <Toggle checked={keepConfig} onChange={setKeepConfig} label="Conserver la configuration" />
              </div>
              <div className="flex items-center justify-between gap-3 rounded-xl px-3.5 py-3" style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)' }}>
                <div>
                  <div className="text-[12.5px] font-medium" style={{ color: 'var(--text-primary)' }}>Conserver les rapports générés</div>
                  <div className="text-[11px]" style={{ color: 'var(--text-secondary)' }}>Les rapports Markdown/TXT du dossier reports restent sur le disque.</div>
                </div>
                <Toggle checked={keepReports} onChange={setKeepReports} label="Conserver les rapports" />
              </div>
            </div>
            <Field label="Saisissez EFFACER pour confirmer" hint="Cette seconde confirmation empêche tout effacement accidentel.">
              <input
                className="input font-mono-code uppercase"
                value={wipeText}
                onChange={(event) => setWipeText(event.target.value)}
                placeholder="EFFACER"
                autoFocus
              />
            </Field>
            <div className="hint">Dernière activité connue : {boot.dashboard.total_events} événement(s) · {boot.rules.length} règle(s).</div>
          </div>
        </Modal>
      )}
    </div>
  )
}
