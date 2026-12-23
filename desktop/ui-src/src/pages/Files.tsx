import { useCallback, useEffect, useState } from 'react'
import {
  Archive,
  Eye,
  FileSpreadsheet,
  FileText,
  FolderInput,
  FolderOpen,
  FolderSearch,
  FolderTree,
  Pencil,
  Play,
  RotateCcw,
  ScanSearch,
  Trash,
  X,
} from 'lucide-react'
import { call } from '../lib/bridge'
import { errMessage, useApp } from '../lib/app-context'
import { usePickFile, usePickFolder, useTask } from '../lib/actions'
import { formatBytes, formatDateTime, statusLabel } from '../lib/format'
import type { Batch, TaskEnvelope } from '../types'
import { Alert, Badge, Button, Card, CardTitle, EmptyState, IconButton } from '../components/ui'
import { ResultViewer } from '../components/ResultViewer'
import { cn } from '../lib/cn'

interface ReportItem {
  name: string
  path: string
  size: number
  modified_at: number
}

export function FilesPage() {
  const { boot, notify, refresh, openConfirmations } = useApp()
  const { busy, run } = useTask()
  const pickFile = usePickFile()
  const pickFolder = usePickFolder()
  const folders = boot.dashboard.watcher.watched_folders
  const [folder, setFolder] = useState<string>(folders[0] ?? '')
  const [lastResult, setLastResult] = useState<{ title: string; envelope: TaskEnvelope } | null>(null)
  const [batches, setBatches] = useState<Batch[]>([])
  const [reports, setReports] = useState<ReportItem[]>([])
  const [selectedFile, setSelectedFile] = useState('')
  const [destFolder, setDestFolder] = useState('')
  const [renameName, setRenameName] = useState('')

  const loadMeta = useCallback(async () => {
    try {
      const [b, r] = await Promise.all([
        call<Batch[]>('list_batches'),
        call<ReportItem[]>('list_reports'),
      ])
      setBatches(b || [])
      setReports(r || [])
    } catch {
      // silencieux : le noyau peut être momentanément occupé
    }
  }, [])

  useEffect(() => {
    void loadMeta()
  }, [loadMeta, boot.activity.batches.length, boot.dashboard.files.batches])

  useEffect(() => {
    if (folder && !folders.includes(folder)) {
      setFolder(folders[0] ?? '')
    }
    if (!folder && folders.length > 0) {
      setFolder(folders[0])
    }
  }, [folder, folders])

  const remember = (title: string, envelope: TaskEnvelope) => {
    if (envelope.status === 'completed') {
      setLastResult({ title, envelope })
    } else if (envelope.status === 'pending_confirmation') {
      setSelectedFile('')
    }
  }

  const scan = () =>
    run<TaskEnvelope>('scan', () => call('scan_folder', folder || null), {
      success: (r) => `${String(r.result?.total_files ?? 0)} fichier(s) analysé(s).`,
      onDone: (r) => remember('Analyse du dossier', r),
    })

  const previewSort = () =>
    run<TaskEnvelope>('preview', () => call('sort_folder', folder || null, true), {
      success: (r) => `Aperçu prêt : ${String(r.result?.total_processed ?? 0)} fichier(s) seraient classés.`,
      onDone: (r) => remember('Aperçu du classement (simulation)', r),
    })

  const realSort = () =>
    run<TaskEnvelope>('sort', () => call('sort_folder', folder || null, false), {
      success: (r) => `Classement terminé : ${String(r.result?.moved_count ?? 0)} fichier(s) déplacé(s).`,
      onDone: (r) => {
        remember('Classement exécuté', r)
        void loadMeta()
      },
    })

  const undoBatch = (batchId?: string) =>
    run<TaskEnvelope>('undo', () => call('undo_last_batch', batchId ?? null), {
      success: (r) => `${String(r.result?.restored_count ?? 0)} fichier(s) restauré(s) dans leur dossier d'origine.`,
      onDone: (r) => {
        remember('Annulation du lot', r)
        void loadMeta()
      },
    })

  const chooseFile = async () => {
    const path = await pickFile()
    if (path) {
      setSelectedFile(path)
      setRenameName('')
    }
  }

  const chooseDest = async () => {
    const path = await pickFolder()
    if (path) setDestFolder(path)
  }

  const runSingle = (key: string, title: string, fn: () => Promise<TaskEnvelope>) =>
    run<TaskEnvelope>(key, fn, {
      success: (r) => {
        const res = r.result || {}
        if (typeof res.error === 'string') return null
        if (res.skipped) return `Aucune modification : ${String(res.reason ?? 'fichier déjà propre')}.`
        if (title.includes('PDF')) return `PDF analysé : ${String(res.pages_total ?? 0)} page(s), rapport généré.`
        if (title.includes('Excel')) return `Classeur analysé : ${String(res.sheets_count ?? 0)} feuille(s), rapport généré.`
        if (title.includes('renomm')) return `Fichier renommé en « ${String(res.dest_name ?? res.new_name ?? '')} ».`
        if (title.includes('déplac')) return 'Fichier déplacé avec succès.'
        return 'Opération terminée.'
      },
      onDone: (r) => {
        remember(title, r)
        if (r.status === 'completed') {
          setSelectedFile('')
          setRenameName('')
        }
        void loadMeta()
      },
    })

  const organize = () => {
    if (!selectedFile) return
    void runSingle('org', 'Organisation du fichier', () =>
      call('organize_file', selectedFile, destFolder || null, true, false)
    )
  }

  const cleanRename = () => {
    if (!selectedFile) return
    void runSingle('rename-clean', 'Nettoyage du nom', () =>
      call('rename_file', selectedFile, null, null, true, false)
    )
  }

  const customRename = () => {
    if (!selectedFile) return
    const target = renameName.trim()
    if (!target) {
      notify('warning', 'Saisissez le nouveau nom du fichier.')
      return
    }
    void runSingle('rename', 'Renommage du fichier', () =>
      call('rename_file', selectedFile, target, null, false, false)
    )
  }

  const move = () => {
    if (!selectedFile) return
    if (!destFolder) {
      notify('warning', "Choisissez d'abord un dossier de destination.")
      return
    }
    void runSingle('move', 'Déplacement du fichier', () => call('move_file', selectedFile, destFolder, false))
  }

  const analyze = (kind: 'pdf' | 'excel') => {
    if (!selectedFile) return
    void runSingle(kind, kind === 'pdf' ? 'Analyse PDF' : 'Analyse Excel', () =>
      call('process_document', kind, selectedFile)
    )
  }

  const retryConfirmations = () => {
    void refresh()
    openConfirmations()
  }

  return (
    <div className="space-y-4">
      <Card>
        <CardTitle
          title="Dossiers surveillés"
          subtitle="Toutes les opérations restent dans le périmètre de ces dossiers (ou des scopes que vous avez ajoutés)."
          icon={FolderTree}
          action={<Badge tone={folders.length ? 'success' : 'warning'}>{folders.length} dossier(s)</Badge>}
        />
        {folders.length === 0 ? (
          <Alert tone="warning" title="Aucun dossier surveillé">
            Ajoutez un dossier dans la page Paramètres pour pouvoir analyser et classer des fichiers.
          </Alert>
        ) : (
          <>
            <div className="flex flex-wrap gap-2 mb-4">
              {folders.map((path) => (
                <button
                  key={path}
                  type="button"
                  onClick={() => setFolder(path)}
                  className={cn('inline-flex items-center gap-2 rounded-xl px-3 py-2 text-[12px] transition-colors max-w-full')}
                  style={{
                    background: folder === path ? 'var(--accent-soft)' : 'var(--bg-elevated)',
                    border: `1px solid ${folder === path ? 'color-mix(in srgb, var(--accent) 42%, transparent)' : 'var(--border-subtle)'}`,
                    color: folder === path ? 'var(--text-primary)' : 'var(--text-secondary)',
                    cursor: 'pointer',
                  }}
                  title={path}
                >
                  <FolderOpen size={14} style={{ color: 'var(--accent)' }} className="shrink-0" />
                  <span className="font-mono-code text-[11.5px] truncate">{path}</span>
                </button>
              ))}
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <Button icon={ScanSearch} loading={busy === 'scan'} onClick={() => void scan()}>
                Analyser
              </Button>
              <Button icon={Eye} loading={busy === 'preview'} onClick={() => void previewSort()}>
                Aperçu du tri (simulation)
              </Button>
              <Button variant="primary" icon={Play} loading={busy === 'sort'} onClick={() => void realSort()}>
                Trier maintenant
              </Button>
              <Button icon={RotateCcw} loading={busy === 'undo'} disabled={batches.length === 0 && boot.dashboard.files.active_moves === 0} onClick={() => void undoBatch()}>
                Annuler le dernier lot
              </Button>
            </div>
            <div className="hint mt-3">
              Le tri réel déplace des fichiers : selon vos permissions, une confirmation vous sera demandée avant toute exécution.
              Nettoyage des noms : {boot.config.clean_names ? 'activé' : 'désactivé'} · Détection des doublons SHA-256 : {boot.config.detect_duplicates ? 'activée' : 'désactivée'}.
            </div>
          </>
        )}
      </Card>

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
        <div className="xl:col-span-7">
          <Card className="h-full">
            <CardTitle
              title={lastResult ? lastResult.title : 'Résultat'}
              subtitle="Aperçu ou exécution des opérations locales."
              icon={Archive}
              action={
                lastResult && (
                  <Badge tone={lastResult.envelope.status === 'completed' ? 'success' : 'warning'}>
                    {statusLabel(lastResult.envelope.status)}
                  </Badge>
                )
              }
            />
            {lastResult ? (
              <ResultViewer result={lastResult.envelope.result} />
            ) : (
              <EmptyState
                icon={FolderSearch}
                title="Aucune opération affichée"
                description="Lancez une analyse ou un aperçu du tri : les fichiers concernés, leur catégorie, le nom nettoyé et les doublons éventuels apparaîtront ici."
              />
            )}
          </Card>
        </div>

        <div className="xl:col-span-5 space-y-4">
          <Card>
            <CardTitle
              title="Actions sur un fichier"
              subtitle="Choisissez un fichier situé dans un dossier surveillé."
              icon={FileText}
              action={
                selectedFile ? (
                  <IconButton title="Retirer la sélection" icon={X} onClick={() => setSelectedFile('')} />
                ) : undefined
              }
            />
            {selectedFile ? (
              <div
                className="flex items-center gap-2 rounded-xl px-3 py-2.5 mb-4 text-[12px]"
                style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)' }}
              >
                <FileText size={15} className="shrink-0" style={{ color: 'var(--accent)' }} />
                <span className="font-mono-code text-[11.5px] break-all" style={{ color: 'var(--text-primary)' }}>
                  {selectedFile}
                </span>
              </div>
            ) : (
              <Button icon={FileText} className="w-full mb-4" onClick={() => void chooseFile()}>
                Choisir un fichier…
              </Button>
            )}

            <div className="space-y-3">
              <div>
                <label className="label">Dossier de destination (facultatif pour organiser, requis pour déplacer)</label>
                <div className="flex gap-2">
                  <input
                    className="input font-mono-code text-[11.5px]"
                    value={destFolder}
                    onChange={(event) => setDestFolder(event.target.value)}
                    placeholder="Aucun dossier choisi"
                  />
                  <Button icon={FolderInput} onClick={() => void chooseDest()}>Choisir</Button>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-2">
                <Button icon={FolderTree} loading={busy === 'org'} disabled={!selectedFile || Boolean(busy)} onClick={organize}>
                  Organiser
                </Button>
                <Button icon={FolderInput} loading={busy === 'move'} disabled={!selectedFile || Boolean(busy)} onClick={move}>
                  Déplacer
                </Button>
              </div>

              <div>
                <label className="label">Renommage</label>
                <div className="flex gap-2">
                  <input
                    className="input"
                    value={renameName}
                    onChange={(event) => setRenameName(event.target.value)}
                    placeholder="Nouveau nom (extension conservée)"
                  />
                  <Button icon={Pencil} loading={busy === 'rename'} disabled={!selectedFile || Boolean(busy)} onClick={customRename}>
                    Renommer
                  </Button>
                </div>
                <Button
                  size="sm"
                  icon={Pencil}
                  className="mt-2"
                  loading={busy === 'rename-clean'}
                  disabled={!selectedFile || Boolean(busy)}
                  onClick={cleanRename}
                >
                  Nettoyer automatiquement le nom
                </Button>
              </div>

              <div className="grid grid-cols-2 gap-2">
                <Button icon={FileText} loading={busy === 'pdf'} disabled={!selectedFile || Boolean(busy)} onClick={() => analyze('pdf')}>
                  Analyser en PDF
                </Button>
                <Button icon={FileSpreadsheet} loading={busy === 'excel'} disabled={!selectedFile || Boolean(busy)} onClick={() => analyze('excel')}>
                  Analyser en Excel
                </Button>
              </div>
              <div className="hint">
                Les déplacements et renommages demandent une confirmation (sauf règle de permission modifiée).
                Les destinations hors dossiers surveillés nécessitent d'être ajoutées au périmètre de « Déplacement des fichiers ».
              </div>
            </div>
          </Card>
        </div>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
        <div className="xl:col-span-7">
          <Card className="h-full">
            <CardTitle
              title="Lots récents"
              subtitle="Chaque déplacement est réversible tant que le lot n'est pas annulé."
              icon={RotateCcw}
              action={
                <Badge tone="neutral">{boot.dashboard.files.active_moves} fichier(s) déplacé(s) actif(s)</Badge>
              }
            />
            {batches.length === 0 ? (
              <EmptyState
                icon={Archive}
                title="Aucun lot enregistré"
                description="Les classements, renommages et déplacements réels créent ici un lot annulable."
                action={
                  boot.confirmations.length > 0 ? (
                    <Button size="sm" icon={Eye} onClick={retryConfirmations}>Voir les confirmations en attente</Button>
                  ) : undefined
                }
              />
            ) : (
              <div className="space-y-2">
                {batches.slice(0, 8).map((batch) => (
                  <div
                    key={batch.batch_id}
                    className="flex items-center gap-3 rounded-xl px-3.5 py-2.5"
                    style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)' }}
                  >
                    <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg" style={{ background: 'var(--bg-surface)', color: 'var(--accent)' }}>
                      <Archive size={15} />
                    </span>
                    <div className="min-w-0 flex-1">
                      <div className="font-mono-code text-[12px] truncate" style={{ color: 'var(--text-primary)' }}>
                        {batch.batch_id}
                      </div>
                      <div className="text-[11px]" style={{ color: 'var(--text-secondary)' }}>
                        {batch.active}/{batch.total} actif(s) · {formatDateTime(batch.created_at)}
                      </div>
                    </div>
                    <Button
                      size="sm"
                      icon={RotateCcw}
                      loading={busy === 'undo'}
                      disabled={batch.active === 0 || Boolean(busy)}
                      onClick={() => void undoBatch(batch.batch_id)}
                    >
                      Annuler
                    </Button>
                  </div>
                ))}
              </div>
            )}
          </Card>
        </div>

        <div className="xl:col-span-5">
          <Card className="h-full">
            <CardTitle
              title="Rapports générés"
              subtitle="Rapports Markdown/TXT stockés localement."
              icon={FileSpreadsheet}
              action={
                <Button size="sm" variant="ghost" icon={FolderOpen} onClick={() => void call('open_data_folder', 'reports').catch((e) => notify('error', errMessage(e)))}>
                  Ouvrir
                </Button>
              }
            />
            {reports.length === 0 ? (
              <EmptyState
                icon={FileText}
                title="Aucun rapport pour l'instant"
                description="Les tris, analyses PDF/Excel et déplacements produisent des rapports consultables dans le dossier local."
              />
            ) : (
              <div className="space-y-2 max-h-80 overflow-y-auto pr-1">
                {reports.slice(0, 12).map((report) => (
                  <div key={report.path} className="flex items-center gap-3 py-1.5">
                    <FileText size={15} className="shrink-0" style={{ color: 'var(--info)' }} />
                    <div className="min-w-0 flex-1">
                      <div className="text-[12.5px] font-medium truncate" style={{ color: 'var(--text-primary)' }} title={report.name}>
                        {report.name}
                      </div>
                      <div className="text-[11px]" style={{ color: 'var(--text-muted)' }}>
                        {formatBytes(report.size)} · {formatDateTime(report.modified_at)}
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </Card>
        </div>
      </div>

      {boot.confirmations.length > 0 && (
        <div className="flex items-center justify-between gap-3 flex-wrap rounded-2xl px-4 py-3" style={{ background: 'var(--warning-soft)', border: '1px solid color-mix(in srgb, var(--warning) 30%, transparent)' }}>
          <div className="text-[12.5px]" style={{ color: 'var(--text-primary)' }}>
            {boot.confirmations.length} action(s) attendent votre confirmation pour s'exécuter.
          </div>
          <Button size="sm" variant="primary" icon={Eye} onClick={openConfirmations}>Examiner</Button>
        </div>
      )}
    </div>
  )
}
