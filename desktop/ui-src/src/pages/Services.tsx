import { useEffect, useState } from 'react'
import {
  Archive,
  Bot,
  BrainCircuit,
  CheckCircle2,
  Cloud,
  CloudOff,
  Download,
  ExternalLink,
  FileSpreadsheet,
  FolderOpen,
  Globe,
  History,
  Info,
  ListChecks,
  Lock,
  RefreshCw,
  Save,
  Server,
  ShieldCheck,
  Sparkles,
  Upload,
  Wifi,
  WifiOff,
} from 'lucide-react'
import { call } from '../lib/bridge'
import { errMessage, useApp } from '../lib/app-context'
import { formatBytes, formatDateTime, relativeTime } from '../lib/format'
import type { ServicesStatus, UpdateInfo } from '../types'
import { Alert, Badge, Button, Card, CardTitle, Field, SwitchRow, Toggle } from '../components/ui'

export function ServicesPage() {
  const { boot, refresh, notify, navigate, openConfirmations } = useApp()
  const [status, setStatus] = useState<ServicesStatus | null>(null)
  const [busy, setBusy] = useState<string | null>(null)

  // Cloud form
  const cloud = boot.services
  const [cloudEnabled, setCloudEnabled] = useState(cloud.cloud_enabled)
  const [hubUrl, setHubUrl] = useState(cloud.hub_url || '')
  const [agentId, setAgentId] = useState(cloud.agent_id || 'nemesis-desktop')
  const [token, setToken] = useState('')
  const [hmacSecret, setHmacSecret] = useState('')
  const [cloudConsent, setCloudConsent] = useState(false)
  const [cloudTest, setCloudTest] = useState<{ ok: boolean; message: string; latency_ms?: number } | null>(null)
  const [cloudSync, setCloudSync] = useState<{ ok?: boolean; error?: string; tasks?: number; logs_pushed?: number; skipped?: boolean; reason?: string } | null>(null)

  // Updates form
  const [checkUpdates, setCheckUpdates] = useState(cloud.check_updates)
  const [repo, setRepo] = useState(cloud.update_repo || '')
  const [updateInfo, setUpdateInfo] = useState<UpdateInfo['latest'] | null>(null)
  const [downloadResult, setDownloadResult] = useState<{ path: string; sha256: string; version?: string } | null>(null)

  const loadStatus = async () => {
    try {
      const result = await call<ServicesStatus>('services_status')
      setStatus(result)
    } catch {
      // silencieux : le bootstrap fournit déjà l'essentiel
    }
  }

  useEffect(() => {
    void loadStatus()
  }, [boot.dashboard.total_events, boot.services.cloud_enabled, boot.network.online])

  useEffect(() => {
    setCloudEnabled(cloud.cloud_enabled)
    setHubUrl(cloud.hub_url || '')
    setAgentId(cloud.agent_id || 'nemesis-desktop')
    setCheckUpdates(cloud.check_updates)
    setRepo(cloud.update_repo || '')
  }, [cloud.cloud_enabled, cloud.hub_url, cloud.agent_id, cloud.check_updates, cloud.update_repo])

  const networkAllowed = boot.permissions.find((p) => p.capability === 'network.access')?.mode === 'allowed'
  const services = status
  const cloudStatus = services?.cloud || cloud
  const updateStatus = services?.update

  const saveCloud = async () => {
    if (cloudEnabled && !cloud.cloud_enabled) {
      if (!networkAllowed) {
        notify('warning', "Autorisez d'abord « Accès réseau » dans la page Permissions.")
        return
      }
      if (!cloudConsent) {
        notify('warning', "Cochez le consentement explicite pour activer le mode connecté.")
        return
      }
      if (!hubUrl.trim()) {
        notify('warning', "Renseignez l'URL du Hub.")
        return
      }
      if ((!cloud.has_token && !token.trim()) || (!cloud.has_hmac && !hmacSecret.trim())) {
        notify('warning', 'Renseignez le jeton d’agent et le secret HMAC (ou conservez ceux déjà enregistrés).')
        return
      }
    }
    setBusy('cloud')
    setCloudTest(null)
    setCloudSync(null)
    try {
      const payload: Record<string, unknown> = {
        enabled: cloudEnabled,
        hub_url: hubUrl.trim(),
        agent_id: agentId.trim(),
        consent: cloudConsent,
      }
      if (token.trim()) payload.token = token.trim()
      if (hmacSecret.trim()) payload.hmac_secret = hmacSecret.trim()
      await call('configure_services', payload)
      setToken('')
      setHmacSecret('')
      setCloudConsent(false)
      notify(
        'success',
        cloudEnabled ? 'Mode connecté activé. La synchronisation se fera toutes les 15 secondes.' : 'Mode connecté désactivé. Aucune requête ne sera envoyée.'
      )
      await refresh()
      await loadStatus()
    } catch (e) {
      notify('error', errMessage(e))
    } finally {
      setBusy(null)
    }
  }

  const testCloud = async () => {
    setBusy('test')
    setCloudTest(null)
    try {
      const result = await call<{ ok: boolean; message: string; latency_ms?: number }>('test_cloud')
      setCloudTest(result)
      notify(result.ok ? 'success' : 'warning', result.message)
    } catch (e) {
      const message = errMessage(e)
      setCloudTest({ ok: false, message })
      notify('error', message)
    } finally {
      setBusy(null)
    }
  }

  const syncCloud = async () => {
    setBusy('sync')
    setCloudSync(null)
    try {
      const result = await call<{ ok?: boolean; error?: string; tasks?: number; logs_pushed?: number; auth_error?: boolean }>('sync_cloud_now')
      setCloudSync(result)
      if (result.ok) {
        notify('success', `Synchronisation réussie : ${result.logs_pushed ?? 0} journal(aux), ${result.tasks ?? 0} tâche(s).`)
      } else {
        notify('warning', result.error || 'Synchronisation impossible pour le moment.')
      }
      await refresh()
      await loadStatus()
    } catch (e) {
      notify('error', errMessage(e))
    } finally {
      setBusy(null)
    }
  }

  const saveUpdates = async () => {
    setBusy('updates-save')
    try {
      await call('configure_services', { check_updates: checkUpdates, update_repo: repo.trim() })
      notify('success', 'Paramètres de mise à jour enregistrés.')
      await refresh()
      await loadStatus()
    } catch (e) {
      notify('error', errMessage(e))
    } finally {
      setBusy(null)
    }
  }

  const checkNow = async () => {
    setBusy('updates-check')
    setUpdateInfo(null)
    setDownloadResult(null)
    try {
      const result = await call<UpdateInfo['latest'] & { enabled?: boolean; message?: string }>('check_updates')
      if (result.enabled === false) {
        notify('info', result.message || 'La vérification des mises à jour est désactivée.')
        return
      }
      setUpdateInfo(result)
      notify(
        result.update_available ? 'success' : 'info',
        result.update_available
          ? `Mise à jour disponible : ${result.latest_version} (actuel : ${result.current_version}).`
          : `NEMESIS est à jour (${result.current_version}).`
      )
      await refresh()
    } catch (e) {
      notify('error', errMessage(e))
    } finally {
      setBusy(null)
    }
  }

  const downloadUpdate = async () => {
    if (!updateInfo?.installer) return
    const expected = updateInfo.checksums?.[updateInfo.installer.name]
    if (!expected) {
      notify('warning', "Aucune empreinte SHA-256 publiée pour cet installateur : téléchargement refusé par sécurité.")
      return
    }
    setBusy('download')
    setDownloadResult(null)
    try {
      const result = await call<{ ok: boolean; path: string; sha256: string; version?: string }>('download_update', expected)
      setDownloadResult(result)
      notify('success', 'Mise à jour téléchargée et vérifiée par SHA-256. Lancez l’installateur manuellement quand vous le souhaitez.')
    } catch (e) {
      notify('error', errMessage(e))
    } finally {
      setBusy(null)
    }
  }

  const openUrl = async (url: string) => {
    try {
      await call('open_url', url)
    } catch (e) {
      notify('error', errMessage(e))
    }
  }

  const openFolder = async (kind: string) => {
    try {
      await call('open_data_folder', kind)
    } catch (e) {
      notify('error', errMessage(e))
    }
  }

  const modules = [
    {
      name: 'Surveillance des dossiers',
      description: 'Détection locale des nouveaux fichiers (watchdog, repli scrutation).',
      icon: FolderOpen,
      active: boot.watcher.mode !== 'stopped',
      status: boot.watcher.mode === 'stopped' ? 'Arrêtée' : `${boot.dashboard.watcher.watched_folders.length} dossier(s)`,
      local: true,
    },
    {
      name: 'Tri, renommage & doublons SHA-256',
      description: 'Classement par catégorie, nettoyage des noms, annulation par lot.',
      icon: Archive,
      active: true,
      status: `${boot.dashboard.files.batches} lot(s)`,
      local: true,
    },
    {
      name: 'Analyse PDF & Excel',
      description: 'Extraction de texte PDF (pypdf) et rapports de feuilles Excel (openpyxl).',
      icon: FileSpreadsheet,
      active: true,
      status: 'Disponible hors ligne',
      local: true,
    },
    {
      name: 'Moteur de règles & planificateur cron',
      description: 'Déclencheurs fichier, horaires (fuseau local) et manuels, exécutés sur ce PC.',
      icon: ListChecks,
      active: true,
      status: `${boot.rules.filter((r) => r.enabled).length} active(s) / ${boot.rules.length}`,
      local: true,
    },
    {
      name: 'IA locale — Ollama',
      description: 'Modèle exécuté sur 127.0.0.1, sans compte ni Internet.',
      icon: Bot,
      active: boot.ai.provider === 'ollama',
      status: boot.ai.provider === 'ollama' ? (boot.ai.available ? 'Configurée' : 'À compléter') : 'Inactive',
      local: true,
    },
    {
      name: 'Fournisseurs IA distants',
      description: 'Gemini, Groq, compatible OpenAI — désactivés par défaut, accès après consentement.',
      icon: Sparkles,
      active: boot.ai.provider !== 'none' && boot.ai.provider !== 'ollama',
      status: boot.ai.provider === 'none' || boot.ai.provider === 'ollama' ? 'Inactifs' : boot.ai.provider_label,
      local: false,
    },
    {
      name: 'Hub Cloud NEMESIS',
      description: 'Synchronisation facultative (heartbeat, journaux, tâches distantes contrôlées localement).',
      icon: cloudEnabled || cloud.cloud_enabled ? Cloud : CloudOff,
      active: cloud.cloud_enabled,
      status: cloud.cloud_enabled ? (boot.network.online ? 'Actif en ligne' : 'Actif hors ligne') : 'Désactivé',
      local: false,
    },
    {
      name: 'Mises à jour GitHub',
      description: 'Vérification manuelle des releases et téléchargement vérifié par SHA-256. Jamais d’installation silencieuse.',
      icon: Download,
      active: checkUpdates,
      status: checkUpdates ? (repo ? 'Configuré' : 'Dépôt manquant') : 'Désactivé',
      local: false,
    },
  ]

  const permissionTone = cloudStatus.network_permission === 'allowed' ? 'success' : cloudStatus.network_permission === 'confirm' ? 'warning' : 'danger'

  return (
    <div className="space-y-4">
      <div className="hero-card p-6">
        <div className="orb" style={{ width: 220, height: 220, right: -40, top: -110, background: 'rgba(47,125,246,0.4)' }} />
        <div className="relative flex flex-col lg:flex-row lg:items-center gap-5">
          <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl" style={{ background: 'var(--gradient-brand)', color: '#fff', boxShadow: 'var(--shadow-glow)' }}>
            <Server size={22} />
          </span>
          <div className="flex-1 min-w-0">
            <h1 className="text-xl font-bold" style={{ color: 'var(--text-primary)' }}>Services et extensions</h1>
            <p className="text-[13px] mt-1 max-w-3xl leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
              NEMESIS fonctionne à 100 % en local. Les services ci-dessous sont des <strong style={{ color: 'var(--text-primary)' }}>extensions facultatives</strong> :
              aucun n'est activé sans votre autorisation explicite, et leur indisponibilité ne bloque jamais le mode local.
            </p>
            <div className="flex flex-wrap gap-2 mt-3">
              <Badge tone="success" icon={ShieldCheck}>Mode local toujours actif</Badge>
              <Badge tone={boot.network.online ? 'info' : 'neutral'} icon={boot.network.online ? Wifi : WifiOff}>
                {boot.network.online ? 'Connexion détectée' : 'Hors ligne'}
              </Badge>
              <Badge tone={cloud.cloud_enabled ? 'violet' : 'neutral'} icon={cloud.cloud_enabled ? Cloud : CloudOff}>
                Mode connecté {cloud.cloud_enabled ? 'activé' : 'désactivé'}
              </Badge>
            </div>
          </div>
          <div className="flex flex-col gap-2 shrink-0">
            <Button icon={ShieldCheck} onClick={() => navigate('permissions')}>Permissions réseau & IA</Button>
            <Button variant="ghost" icon={RefreshCw} onClick={() => { void loadStatus(); void refresh() }}>Actualiser l'état</Button>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
        <div className="xl:col-span-7 space-y-4">
          <Card>
            <CardTitle
              title="Mode connecté — Hub Cloud (facultatif)"
              subtitle="Synchronise l'état de l'agent, les journaux et des tâches distantes avec un Hub NEMESIS que vous contrôlez."
              icon={Cloud}
              action={
                <Badge tone={cloud.cloud_enabled ? 'success' : 'neutral'} icon={cloud.cloud_enabled ? Cloud : CloudOff}>
                  {cloud.cloud_enabled ? 'Activé' : 'Désactivé'}
                </Badge>
              }
            />
            <div className="space-y-4">
              <Alert tone="warning" title="Données transmises en mode connecté">
                {cloudStatus.disclosure}
              </Alert>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                <Field label="URL du Hub" hint="HTTPS obligatoire pour un Hub distant (HTTP accepté uniquement pour localhost).">
                  <input
                    className="input font-mono-code text-[12px]"
                    value={hubUrl}
                    onChange={(event) => setHubUrl(event.target.value)}
                    placeholder="https://votre-hub.example.workers.dev"
                  />
                </Field>
                <Field label="Identifiant d'agent">
                  <input className="input" value={agentId} onChange={(event) => setAgentId(event.target.value)} placeholder="nemesis-desktop" />
                </Field>
                <Field label="Jeton d'agent (Bearer)" hint={cloud.has_token ? 'Un jeton est enregistré (chiffré DPAPI). Laissez vide pour le conserver.' : 'Stocké chiffré via DPAPI, jamais exporté ni journalisé.'}>
                  <input
                    className="input font-mono-code text-[12px]"
                    type="password"
                    value={token}
                    onChange={(event) => setToken(event.target.value)}
                    placeholder={cloud.has_token ? '•••••••••••• (jeton enregistré)' : 'Collez le jeton AGENT_TOKEN'}
                    autoComplete="off"
                  />
                </Field>
                <Field label="Secret HMAC" hint={cloud.has_hmac ? 'Un secret est enregistré (chiffré DPAPI). Laissez vide pour le conserver.' : 'Sert à signer les requêtes (X-Nemesis-Signature).'}>
                  <input
                    className="input font-mono-code text-[12px]"
                    type="password"
                    value={hmacSecret}
                    onChange={(event) => setHmacSecret(event.target.value)}
                    placeholder={cloud.has_hmac ? '•••••••••••• (secret enregistré)' : 'Collez le secret HMAC'}
                    autoComplete="off"
                  />
                </Field>
              </div>

              <div className="rounded-xl p-3.5" style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)' }}>
                <div className="flex items-start gap-3">
                  <div className="mt-0.5">
                    <Toggle checked={cloudEnabled} onChange={setCloudEnabled} label="Activer le mode connecté" />
                  </div>
                  <div className="text-[12.5px] leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
                    <strong style={{ color: 'var(--text-primary)' }}>Activer le mode connecté</strong> — envoie périodiquement (toutes les 15 s, si Internet est disponible
                    et si « Accès réseau » est autorisé) : état de l'agent, journaux locaux non synchronisés et résultats des tâches exécutées.
                    Les tâches reçues restent soumises aux permissions locales (confirmation possible). Les fichiers ne sont jamais envoyés.
                  </div>
                </div>
                {cloudEnabled && !cloud.cloud_enabled && (
                  <label className="flex items-start gap-2 mt-3 cursor-pointer text-[12px] leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
                    <input type="checkbox" checked={cloudConsent} onChange={(event) => setCloudConsent(event.target.checked)} className="mt-0.5" />
                    <span>
                      J'ai lu la notice ci-dessus et j'accepte explicitement l'activation du mode connecté. Je peux le désactiver à tout moment ;
                      aucune requête n'est alors envoyée.
                    </span>
                  </label>
                )}
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <Button variant="primary" icon={Save} loading={busy === 'cloud'} onClick={() => void saveCloud()}>
                  {cloudEnabled ? 'Enregistrer / activer' : 'Enregistrer et désactiver'}
                </Button>
                <Button icon={Globe} loading={busy === 'test'} onClick={() => void testCloud()}>
                  Tester la connexion (/api/health)
                </Button>
                <Button icon={RefreshCw} loading={busy === 'sync'} disabled={!cloud.cloud_enabled} onClick={() => void syncCloud()}>
                  Synchroniser maintenant
                </Button>
              </div>

              {!networkAllowed && (
                <Alert tone="info" title="Permission « Accès réseau » non accordée">
                  Le mode local reste entièrement fonctionnel. Pour utiliser le mode connecté ou les mises à jour, autorisez « Accès réseau » dans la page Permissions.
                </Alert>
              )}

              {cloudTest && (
                <Alert tone={cloudTest.ok ? 'success' : 'warning'} icon={cloudTest.ok ? CheckCircle2 : Info} title={cloudTest.ok ? 'Hub joignable' : 'Test de connexion'}>
                  {cloudTest.message}
                  {typeof cloudTest.latency_ms === 'number' ? ` Latence : ${cloudTest.latency_ms} ms.` : ''}
                </Alert>
              )}
              {cloudSync && (
                <Alert tone={cloudSync.ok ? 'success' : cloudSync.skipped ? 'info' : 'warning'} title={cloudSync.ok ? 'Synchronisation terminée' : cloudSync.skipped ? 'Synchronisation ignorée' : 'Synchronisation impossible'}>
                  {cloudSync.ok
                    ? `${cloudSync.logs_pushed ?? 0} journal(aux) envoyé(s), ${cloudSync.tasks ?? 0} tâche(s) traitée(s).`
                    : cloudSync.error || `Raison : ${cloudSync.reason || 'inconnue'}`}
                </Alert>
              )}

              <div className="grid grid-cols-2 md:grid-cols-4 gap-2 text-[11.5px]">
                <div className="rounded-xl px-3 py-2" style={{ background: 'var(--bg-elevated)' }}>
                  <div style={{ color: 'var(--text-muted)' }}>Configuration</div>
                  <div className="font-semibold mt-0.5" style={{ color: cloudStatus.configured ? 'var(--success)' : 'var(--text-secondary)' }}>
                    {cloudStatus.configured ? 'Complète' : 'Incomplète'}
                  </div>
                </div>
                <div className="rounded-xl px-3 py-2" style={{ background: 'var(--bg-elevated)' }}>
                  <div style={{ color: 'var(--text-muted)' }}>Accès réseau</div>
                  <div className="mt-0.5">
                    <Badge tone={permissionTone}>{cloudStatus.network_permission === 'allowed' ? 'Autorisé' : cloudStatus.network_permission === 'confirm' ? 'Confirmer' : 'Refusé'}</Badge>
                  </div>
                </div>
                <div className="rounded-xl px-3 py-2" style={{ background: 'var(--bg-elevated)' }}>
                  <div style={{ color: 'var(--text-muted)' }}>Dernière synchro</div>
                  <div className="font-semibold mt-0.5" style={{ color: 'var(--text-primary)' }}>
                    {cloudStatus.last_sync_at ? relativeTime(cloudStatus.last_sync_at) : 'Jamais'}
                  </div>
                </div>
                <div className="rounded-xl px-3 py-2" style={{ background: 'var(--bg-elevated)' }}>
                  <div style={{ color: 'var(--text-muted)' }}>Clés enregistrées</div>
                  <div className="font-semibold mt-0.5" style={{ color: 'var(--text-primary)' }}>
                    {cloudStatus.has_token ? 'Jeton' : '—'} · {cloudStatus.has_hmac ? 'HMAC' : '—'}
                  </div>
                </div>
              </div>
              {(cloudStatus.last_error || cloudStatus.last_auth_error) && (
                <Alert tone="warning" title="Dernière erreur de synchronisation">
                  {cloudStatus.last_auth_error || cloudStatus.last_error}
                </Alert>
              )}
              <div className="hint flex flex-wrap gap-2">
                {boot.confirmations.length > 0 && (
                  <Button size="sm" variant="ghost" onClick={openConfirmations}>
                    {boot.confirmations.length} confirmation(s) locale(s) en attente
                  </Button>
                )}
                <span>
                  Le Hub Cloud reste un module séparé et facultatif (<span className="font-mono-code">cloud-hub/</span>). Aucun compte n'est requis pour utiliser NEMESIS en local.
                </span>
              </div>
            </div>
          </Card>

          <Card>
            <CardTitle
              title="Mises à jour"
              subtitle="Vérification facultative des releases GitHub. Le téléchargement n'installe rien automatiquement et exige une empreinte SHA-256 publiée."
              icon={Download}
              action={<Badge tone={checkUpdates ? 'info' : 'neutral'}>{checkUpdates ? 'Vérification autorisée' : 'Désactivée'}</Badge>}
            />
            <div className="space-y-4">
              <div className="divide-y" style={{ borderColor: 'var(--border-subtle)' }}>
                <SwitchRow
                  title="Autoriser la vérification des mises à jour"
                  description="Nécessite votre consentement car une requête est envoyée à l'API GitHub. Désactivé par défaut."
                  checked={checkUpdates}
                  onChange={setCheckUpdates}
                />
              </div>
              <Field label="Dépôt GitHub des releases" hint="Format : proprietaire/depot ou URL https://github.com/proprietaire/depot.">
                <input className="input font-mono-code text-[12px]" value={repo} onChange={(event) => setRepo(event.target.value)} placeholder="proprietaire/nemesis" />
              </Field>
              <div className="flex flex-wrap gap-2">
                <Button icon={Save} loading={busy === 'updates-save'} onClick={() => void saveUpdates()}>
                  Enregistrer les paramètres
                </Button>
                <Button variant="primary" icon={RefreshCw} loading={busy === 'updates-check'} onClick={() => void checkNow()}>
                  Vérifier maintenant
                </Button>
              </div>

              {updateInfo && (
                <div className="rounded-2xl p-4" style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)' }}>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-[14px] font-semibold" style={{ color: 'var(--text-primary)' }}>{updateInfo.latest_version || 'Release'}</span>
                    <Badge tone={updateInfo.update_available ? 'warning' : 'success'}>
                      {updateInfo.update_available ? 'Mise à jour disponible' : 'À jour'}
                    </Badge>
                    <span className="text-[11.5px]" style={{ color: 'var(--text-muted)' }}>
                      Version actuelle : {updateInfo.current_version}
                    </span>
                  </div>
                  {updateInfo.release?.published_at && (
                    <div className="text-[11.5px] mt-1" style={{ color: 'var(--text-secondary)' }}>
                      Publiée le {formatDateTime(updateInfo.release.published_at)}
                    </div>
                  )}
                  {updateInfo.release?.notes && (
                    <pre className="code-block mt-3 max-h-48 overflow-y-auto whitespace-pre-wrap">{updateInfo.release.notes}</pre>
                  )}
                  {updateInfo.update_available && (
                    <div className="mt-3 space-y-3">
                      {updateInfo.installer ? (
                        <>
                          <div className="flex flex-wrap items-center gap-2 text-[12.5px]" style={{ color: 'var(--text-secondary)' }}>
                            <span className="font-mono-code text-[11.5px]" style={{ color: 'var(--text-primary)' }}>{updateInfo.installer.name}</span>
                            <span>· {formatBytes(updateInfo.installer.size)}</span>
                            {updateInfo.checksums?.[updateInfo.installer.name] ? (
                              <Badge tone="success" icon={ShieldCheck}>SHA-256 publié</Badge>
                            ) : (
                              <Badge tone="danger" icon={Lock}>SHA-256 absent — téléchargement bloqué</Badge>
                            )}
                          </div>
                          {updateInfo.checksums?.[updateInfo.installer.name] && (
                            <div className="font-mono-code text-[10.5px] break-all" style={{ color: 'var(--text-muted)' }}>
                              {updateInfo.checksums[updateInfo.installer.name]}
                            </div>
                          )}
                          <div className="flex flex-wrap gap-2">
                            <Button
                              variant="primary"
                              icon={Download}
                              loading={busy === 'download'}
                              disabled={!updateInfo.checksums?.[updateInfo.installer.name]}
                              onClick={() => void downloadUpdate()}
                            >
                              Télécharger et vérifier (SHA-256)
                            </Button>
                            {updateInfo.release?.html_url && (
                              <Button icon={ExternalLink} onClick={() => void openUrl(updateInfo.release.html_url)}>
                                Ouvrir la release GitHub
                              </Button>
                            )}
                          </div>
                        </>
                      ) : (
                        <Alert tone="info" title="Aucun installateur .exe publié">
                          Cette release ne contient pas d'installateur Windows. Consultez la page GitHub de la release pour les fichiers disponibles.
                        </Alert>
                      )}
                    </div>
                  )}
                </div>
              )}

              {downloadResult && (
                <Alert tone="success" title="Mise à jour téléchargée et vérifiée">
                  <div className="space-y-1.5">
                    <div className="break-all">{downloadResult.path}</div>
                    <div className="font-mono-code text-[10.5px] break-all" style={{ color: 'var(--text-muted)' }}>
                      SHA-256 vérifié : {downloadResult.sha256}
                    </div>
                    <div className="text-[11.5px]">
                      Aucune installation n'a été lancée. Ouvrez le dossier des mises à jour et exécutez l'installateur vous-même quand vous le souhaitez.
                    </div>
                    <Button size="sm" variant="ghost" icon={FolderOpen} onClick={() => void openFolder('updates')}>Ouvrir le dossier des mises à jour</Button>
                  </div>
                </Alert>
              )}

              <Alert tone="info" title="Politique de mise à jour">
                NEMESIS ne s'installe jamais silencieusement et ne remplace aucun fichier sans votre action. Si vous refusez une mise à jour, la version actuelle continue de fonctionner normalement, y compris hors ligne.
              </Alert>
            </div>
          </Card>
        </div>

        <div className="xl:col-span-5 space-y-4">
          <Card>
            <CardTitle title="Connexion réseau" subtitle="Détection locale, sans transfert de données personnelles." icon={boot.network.online ? Wifi : WifiOff} />
            <div className="space-y-2.5 text-[12.5px]">
              <div className="flex items-center justify-between">
                <span style={{ color: 'var(--text-secondary)' }}>État détecté</span>
                <Badge tone={boot.network.online ? 'success' : 'neutral'} icon={boot.network.online ? Wifi : WifiOff}>
                  {boot.network.online ? 'En ligne' : 'Hors ligne'}
                </Badge>
              </div>
              <div className="flex items-center justify-between">
                <span style={{ color: 'var(--text-secondary)' }}>Mode de fonctionnement</span>
                <Badge tone="violet">{boot.network.online ? 'Local prioritaire · connecté disponible' : 'Local uniquement'}</Badge>
              </div>
              <div className="flex items-center justify-between">
                <span style={{ color: 'var(--text-secondary)' }}>Dernière vérification</span>
                <span style={{ color: 'var(--text-primary)' }}>{boot.network.checked_at ? formatDateTime(boot.network.checked_at) : '—'}</span>
              </div>
            </div>
            <div className="hint mt-3">
              La détection utilise l'API réseau locale de Windows. En cas de coupure, la surveillance, les règles, les rapports et l'interface continuent de fonctionner ; les services connectés se mettent simplement en pause et reprennent à la reconnexion.
            </div>
          </Card>

          <Card>
            <CardTitle title="Modules & extensions" subtitle="État de chaque brique de NEMESIS." icon={Server} />
            <div className="space-y-2">
              {modules.map((module) => {
                const Icon = module.icon
                return (
                  <div key={module.name} className="flex items-start gap-3 rounded-xl px-3 py-2.5" style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)' }}>
                    <span
                      className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg"
                      style={{
                        background: 'var(--bg-surface)',
                        color: module.active ? (module.local ? 'var(--success)' : 'var(--accent)') : 'var(--text-muted)',
                      }}
                    >
                      <Icon size={15} />
                    </span>
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="text-[12.5px] font-semibold" style={{ color: 'var(--text-primary)' }}>{module.name}</span>
                        <Badge tone={module.local ? 'success' : 'violet'}>{module.local ? 'Local' : 'Facultatif'}</Badge>
                      </div>
                      <div className="text-[11px] mt-0.5 leading-snug" style={{ color: 'var(--text-secondary)' }}>{module.description}</div>
                      <div className="text-[11px] mt-1 font-medium" style={{ color: module.active ? 'var(--success)' : 'var(--text-muted)' }}>{module.status}</div>
                    </div>
                  </div>
                )
              })}
            </div>
          </Card>

          <Card>
            <CardTitle title="Informations d'exécution" subtitle="Rappel des engagements local-first." icon={Info} />
            <ul className="space-y-2.5 text-[12px] leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
              <li className="flex gap-2"><ShieldCheck size={15} className="shrink-0 mt-0.5" style={{ color: 'var(--success)' }} /> Aucune requête réseau si le mode connecté, l'IA distante et les mises à jour sont désactivés.</li>
              <li className="flex gap-2"><ShieldCheck size={15} className="shrink-0 mt-0.5" style={{ color: 'var(--success)' }} /> Aucun transfert silencieux : chaque service distant indique les données concernées et demande votre accord.</li>
              <li className="flex gap-2"><ShieldCheck size={15} className="shrink-0 mt-0.5" style={{ color: 'var(--success)' }} /> Reconnexion automatique : les services connectés reprennent dès que le réseau revient.</li>
              <li className="flex gap-2"><ShieldCheck size={15} className="shrink-0 mt-0.5" style={{ color: 'var(--success)' }} /> Open source sous licence AGPL-3.0-or-later · version {boot.app.version}.</li>
            </ul>
            <div className="mt-4 flex flex-wrap gap-2">
              <Button size="sm" icon={History} onClick={() => navigate('activity')}>Historique & activités</Button>
              <Button size="sm" variant="ghost" icon={Cloud} onClick={() => navigate('permissions')}>Gérer les permissions</Button>
            </div>
          </Card>
        </div>
      </div>
    </div>
  )
}
