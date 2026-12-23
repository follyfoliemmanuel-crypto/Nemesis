import { useCallback, useEffect, useState } from 'react'
import {
  Archive,
  Bot,
  BrainCircuit,
  CheckCircle2,
  Cloud,
  CloudOff,
  Download,
  FileSpreadsheet,
  FolderOpen,
  Info,
  ListChecks,
  RefreshCw,
  Server,
  ShieldCheck,
  Sparkles,
  UserRound,
  Wifi,
  WifiOff,
} from 'lucide-react'
import { call } from '../lib/bridge'
import { errMessage, useApp } from '../lib/app-context'
import { formatDateTime } from '../lib/format'
import type { UserServicesStatus } from '../types'
import { Alert, Badge, Button, Card, CardTitle } from '../components/ui'

interface LocalProfile {
  id: string
  display_name: string
  default: boolean
}

const REASON_LABELS: Record<string, string> = {
  no_provider: "Aucun fournisseur IA n'est activé sur cet ordinateur.",
  disabled: 'Le service IA est temporairement désactivé.',
  permission_denied: 'Les permissions « Services IA externes » et « Accès réseau » ne sont pas accordées.',
  offline: 'Aucune connexion Internet : le fournisseur IA distant est indisponible.',
  quota_exceeded: "La limite quotidienne d'utilisation de l'IA est atteinte.",
}

export function ServicesPage() {
  const { boot, refresh, notify, navigate, openConfirmations } = useApp()
  const [status, setStatus] = useState<UserServicesStatus | null>(null)
  const [profiles, setProfiles] = useState<LocalProfile[]>([])
  const [busy, setBusy] = useState(false)

  const services: UserServicesStatus = status || boot.services
  const ai = boot.ai
  const configured = Boolean(ai.provider) && ai.provider !== 'none'
  const isLocalAi = configured && !ai.external

  const load = useCallback(async () => {
    try {
      const [result, list] = await Promise.all([
        call<UserServicesStatus>('services_status'),
        call<LocalProfile[]>('list_local_profiles'),
      ])
      setStatus(result)
      setProfiles(Array.isArray(list) ? list : [])
    } catch {
      // silencieux : le bootstrap fournit déjà l'essentiel
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load, boot.dashboard.total_events, boot.network.online, boot.ai.available])

  const reloadAll = async () => {
    setBusy(true)
    try {
      await refresh()
      await load()
    } catch (e) {
      notify('error', errMessage(e))
    } finally {
      setBusy(false)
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
      name: 'IA locale (Ollama)',
      description: 'Modèle exécuté sur 127.0.0.1, sans compte ni Internet.',
      icon: Bot,
      active: isLocalAi,
      status: isLocalAi ? (ai.available ? (ai.provider_label || 'Configurée') : 'Indisponible') : 'Inactive',
      local: true,
    },
    {
      name: 'Fournisseurs IA distants',
      description: 'Gemini, Groq ou compatible OpenAI — activés par le propriétaire, accès après consentement.',
      icon: Sparkles,
      active: configured && ai.external,
      status: configured && ai.external ? ai.provider_label || 'Configuré' : 'Inactifs',
      local: false,
    },
    {
      name: 'Hub Cloud NEMESIS',
      description: 'Synchronisation facultative (heartbeat, journaux, tâches distantes contrôlées localement).',
      icon: services.cloud.available ? Cloud : CloudOff,
      active: services.cloud.available,
      status: services.cloud.available
        ? services.cloud.online
          ? 'Actif en ligne'
          : 'Actif hors ligne'
        : 'Désactivé',
      local: false,
    },
    {
      name: 'Mises à jour GitHub',
      description: 'Vérification facultative des releases et téléchargement vérifié par SHA-256. Jamais d’installation silencieuse.',
      icon: Download,
      active: services.update.enabled,
      status: services.update.enabled
        ? services.update.update_available
          ? 'Mise à jour disponible'
          : 'Vérification autorisée'
        : 'Désactivée',
      local: false,
    },
  ]

  const aiReason = ai.reason ? REASON_LABELS[ai.reason] || ai.message : ai.message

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
              aucun n'est activé sans autorisation explicite. Leur configuration technique est réservée au propriétaire de l'installation
              dans <strong style={{ color: 'var(--text-primary)' }}>NEMESIS ADMIN</strong>.
            </p>
            <div className="flex flex-wrap gap-2 mt-3">
              <Badge tone="success" icon={ShieldCheck}>Mode local toujours actif</Badge>
              <Badge tone={boot.network.online ? 'info' : 'neutral'} icon={boot.network.online ? Wifi : WifiOff}>
                {boot.network.online ? 'Connexion détectée' : 'Hors ligne'}
              </Badge>
              <Badge tone={services.cloud.available ? 'violet' : 'neutral'} icon={services.cloud.available ? Cloud : CloudOff}>
                Mode connecté {services.cloud.available ? 'actif' : 'désactivé'}
              </Badge>
            </div>
          </div>
          <div className="flex flex-col gap-2 shrink-0">
            <Button icon={ShieldCheck} onClick={() => navigate('permissions')}>Permissions réseau & IA</Button>
            <Button variant="ghost" icon={RefreshCw} loading={busy} onClick={() => void reloadAll()}>Actualiser l'état</Button>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
        <div className="xl:col-span-7 space-y-4">
          <Card>
            <CardTitle
              title="État des services"
              subtitle="Vue en lecture seule : la configuration est gérée par le propriétaire dans NEMESIS ADMIN."
              icon={Info}
            />
            <div className="space-y-3">
              <div className="rounded-xl p-3.5" style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)' }}>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="flex items-center gap-2 text-[13px] font-semibold" style={{ color: 'var(--text-primary)' }}>
                    <BrainCircuit size={16} style={{ color: 'var(--accent)' }} />
                    Intelligence artificielle
                  </span>
                  <Badge tone={!configured ? 'neutral' : ai.available ? 'success' : 'warning'}>
                    {!configured ? 'Non configurée' : ai.available ? 'Disponible' : 'Indisponible'}
                  </Badge>
                </div>
                <div className="text-[12px] mt-1.5 leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
                  {configured ? (
                    <>
                      <strong style={{ color: 'var(--text-primary)' }}>{ai.provider_label}</strong>
                      {' · '}
                      {ai.external ? 'fournisseur distant (consentement requis)' : 'modèle local (aucune donnée envoyée)'}
                      {!ai.available && aiReason ? ` — ${aiReason}` : ''}
                    </>
                  ) : (
                    aiReason || "Aucun fournisseur IA n'est activé sur cet ordinateur. Tout le reste fonctionne localement."
                  )}
                </div>
                <div className="mt-2.5">
                  <Button size="sm" icon={BrainCircuit} onClick={() => navigate('ai')}>État de l'IA & préférences</Button>
                </div>
              </div>

              <div className="rounded-xl p-3.5" style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)' }}>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="flex items-center gap-2 text-[13px] font-semibold" style={{ color: 'var(--text-primary)' }}>
                    <Cloud size={16} style={{ color: 'var(--accent)' }} />
                    Mode connecté — Hub Cloud
                  </span>
                  <Badge tone={services.cloud.available ? 'success' : 'neutral'} icon={services.cloud.available ? Cloud : CloudOff}>
                    {services.cloud.available ? 'Actif' : 'Désactivé'}
                  </Badge>
                </div>
                <div className="text-[12px] mt-1.5 leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
                  {services.cloud.available
                    ? 'La synchronisation avec le Hub configuré est active. Les fichiers personnels ne sont jamais envoyés.'
                    : "La synchronisation facultative avec un Hub NEMESIS n'est pas active sur cet ordinateur."}
                </div>
              </div>

              <div className="rounded-xl p-3.5" style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)' }}>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="flex items-center gap-2 text-[13px] font-semibold" style={{ color: 'var(--text-primary)' }}>
                    <Download size={16} style={{ color: 'var(--accent)' }} />
                    Mises à jour
                  </span>
                  <Badge tone={services.update.enabled ? 'info' : 'neutral'}>
                    {services.update.enabled
                      ? services.update.update_available
                        ? 'Mise à jour disponible'
                        : 'Vérification autorisée'
                      : 'Désactivées'}
                  </Badge>
                </div>
                <div className="text-[12px] mt-1.5 leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
                  {services.update.enabled
                    ? "La vérification des releases est autorisée. Les mises à jour sont téléchargées et vérifiées par le propriétaire dans NEMESIS ADMIN ; aucune installation silencieuse."
                    : "La vérification des mises à jour n'est pas activée. Votre version actuelle continue de fonctionner normalement, y compris hors ligne."}
                </div>
              </div>

              <Alert tone="info" title="Configuration réservée à NEMESIS ADMIN">
                L'activation du Hub Cloud, des fournisseurs IA, des mises à jour et des secrets techniques est protégée par
                l'authentification du propriétaire. Cette interface ne peut ni les lire ni les modifier.
              </Alert>
            </div>
          </Card>

          <Card>
            <CardTitle
              title="Profils locaux"
              subtitle="Conteneurs de données sans compte ni mot de passe. Les profils sont créés et gérés dans NEMESIS ADMIN."
              icon={UserRound}
            />
            {profiles.length === 0 ? (
              <div className="text-[12px]" style={{ color: 'var(--text-secondary)' }}>
                Profil local par défaut actif.
              </div>
            ) : (
              <div className="space-y-2">
                {profiles.map((profile) => (
                  <div
                    key={profile.id}
                    className="flex items-center gap-3 rounded-xl px-3.5 py-2.5"
                    style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)' }}
                  >
                    <UserRound size={16} style={{ color: 'var(--accent)' }} />
                    <div className="min-w-0 flex-1">
                      <div className="text-[12.5px] font-semibold truncate" style={{ color: 'var(--text-primary)' }}>
                        {profile.display_name || profile.id}
                      </div>
                      <div className="text-[11px] truncate" style={{ color: 'var(--text-muted)' }}>{profile.id}</div>
                    </div>
                    {profile.default && <Badge tone="violet">Par défaut</Badge>}
                  </div>
                ))}
              </div>
            )}
            <div className="hint mt-3">
              Chaque profil local possède ses propres fichiers, règles et historique. Aucun profil local ne dispose de privilèges d'administration.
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
              <li className="flex gap-2"><CheckCircle2 size={15} className="shrink-0 mt-0.5" style={{ color: 'var(--success)' }} /> Open source sous licence AGPL-3.0-or-later · version {services.app.version || boot.app.version}.</li>
            </ul>
            <div className="mt-4 flex flex-wrap gap-2">
              <Button size="sm" icon={ShieldCheck} onClick={() => navigate('permissions')}>Gérer les permissions</Button>
              {boot.confirmations.length > 0 && (
                <Button size="sm" variant="ghost" onClick={openConfirmations}>
                  {boot.confirmations.length} confirmation(s) en attente
                </Button>
              )}
            </div>
          </Card>
        </div>
      </div>
    </div>
  )
}
