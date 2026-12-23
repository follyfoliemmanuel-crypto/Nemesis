import { AlertTriangle, CheckCircle2, Copy, FileSpreadsheet, FileText, FolderSearch, Info, RotateCcw } from 'lucide-react'
import { Badge, CodeBlock } from './ui'
import { lastPathPart } from '../lib/format'

type ResultRecord = Record<string, unknown>

function asArray(value: unknown): ResultRecord[] {
  return Array.isArray(value) ? (value as ResultRecord[]) : []
}

export function ResultViewer({ result }: { result: ResultRecord | null | undefined }) {
  if (!result || Object.keys(result).length === 0) return null
  const error = typeof result.error === 'string' ? result.error : null
  const operations = asArray(result.operations)
  const categories = result.categories as Record<string, number> | undefined
  const sheets = asArray(result.sheets)
  const hasPdf = typeof result.pages_total === 'number'
  const hasRestored = typeof result.restored_count === 'number'
  const hasScan = Boolean(categories && typeof categories === 'object')
  const isSingleOp = Boolean(result.dest_path && result.source_path)
  const skipped = result.skipped === true

  return (
    <div className="space-y-3">
      {error && (
        <div className="rounded-xl px-3.5 py-3 text-xs" style={{ background: 'var(--danger-soft)', color: 'var(--danger)', border: '1px solid color-mix(in srgb, var(--danger) 28%, transparent)' }}>
          <div className="flex items-start gap-2">
            <AlertTriangle size={15} className="mt-0.5 shrink-0" />
            <span>{error}</span>
          </div>
        </div>
      )}
      {skipped && (
        <div className="rounded-xl px-3.5 py-3 text-xs" style={{ background: 'var(--info-soft)', color: 'var(--info)' }}>
          <div className="flex items-start gap-2">
            <Info size={15} className="mt-0.5 shrink-0" />
            <span>Opération ignorée : {String(result.reason ?? 'aucune modification nécessaire')}.</span>
          </div>
        </div>
      )}

      {operations.length > 0 && (
        <>
          <div className="flex flex-wrap gap-2">
            <Badge tone="info">{operations.length} fichier(s)</Badge>
            {typeof result.duplicates_detected === 'number' && (
              <Badge tone={Number(result.duplicates_detected) > 0 ? 'warning' : 'neutral'} icon={Copy}>
                {String(result.duplicates_detected)} doublon(s) SHA-256
              </Badge>
            )}
            {typeof result.moved_count === 'number' && result.dry_run !== true && (
              <Badge tone="success" icon={CheckCircle2}>{String(result.moved_count)} déplacé(s)</Badge>
            )}
            {result.dry_run === true && <Badge tone="violet">Simulation — aucun fichier modifié</Badge>}
            {typeof result.ignored_temporary === 'number' && Number(result.ignored_temporary) > 0 && (
              <Badge tone="neutral">{String(result.ignored_temporary)} temporaire(s) ignoré(s)</Badge>
            )}
          </div>
          <div className="rounded-xl overflow-hidden" style={{ border: '1px solid var(--border-subtle)' }}>
            <div className="overflow-x-auto max-h-72 overflow-y-auto">
              <table className="w-full text-[12px] border-collapse">
                <thead className="sticky top-0" style={{ background: 'var(--bg-elevated)' }}>
                  <tr style={{ color: 'var(--text-secondary)' }}>
                    <th className="text-left font-semibold px-3 py-2">Fichier d'origine</th>
                    <th className="text-left font-semibold px-3 py-2">Catégorie</th>
                    <th className="text-left font-semibold px-3 py-2">Nom final</th>
                    <th className="text-left font-semibold px-3 py-2">Doublon</th>
                  </tr>
                </thead>
                <tbody>
                  {operations.map((op, index) => (
                    <tr key={index} style={{ borderTop: '1px solid var(--border-subtle)' }}>
                      <td className="px-3 py-2 font-mono-code text-[11.5px]" style={{ color: 'var(--text-primary)' }}>
                        {String(op.original_name ?? lastPathPart(String(op.source_path ?? '')))}
                      </td>
                      <td className="px-3 py-2" style={{ color: 'var(--text-secondary)' }}>
                        {String(op.category ?? '—')}
                      </td>
                      <td className="px-3 py-2 font-mono-code text-[11.5px]" style={{ color: 'var(--text-primary)' }}>
                        {String(op.dest_name ?? lastPathPart(String(op.dest_path ?? '')))}
                      </td>
                      <td className="px-3 py-2">
                        {op.is_duplicate ? <Badge tone="warning">Oui</Badge> : <span style={{ color: 'var(--text-muted)' }}>Non</span>}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}

      {hasScan && categories && (
        <div>
          <div className="flex flex-wrap items-center gap-2 mb-2.5">
            <Badge tone="violet" icon={FolderSearch}>
              {String(result.total_files ?? 0)} fichier(s) analysé(s)
            </Badge>
            {typeof result.ignored_temporary === 'number' && Number(result.ignored_temporary) > 0 && (
              <Badge tone="neutral">{String(result.ignored_temporary)} temporaire(s) ignoré(s)</Badge>
            )}
          </div>
          <div className="flex flex-wrap gap-2">
            {Object.entries(categories).map(([category, count]) => (
              <span
                key={category}
                className="inline-flex items-center gap-2 rounded-xl px-3 py-1.5 text-[12px]"
                style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)', color: 'var(--text-primary)' }}
              >
                {category}
                <strong style={{ color: 'var(--accent)' }}>{count}</strong>
              </span>
            ))}
          </div>
          {typeof result.folder === 'string' && (
            <div className="hint mt-2.5 font-mono-code break-all">{result.folder}</div>
          )}
        </div>
      )}

      {hasRestored && (
        <div className="flex flex-wrap gap-2">
          <Badge tone="success" icon={RotateCcw}>{String(result.restored_count)} fichier(s) restauré(s)</Badge>
          {Number(result.skipped_count ?? 0) > 0 && (
            <Badge tone="warning">{String(result.skipped_count)} ignoré(s)</Badge>
          )}
        </div>
      )}

      {sheets.length > 0 && (
        <div className="flex flex-wrap gap-2">
          <Badge tone="success" icon={FileSpreadsheet}>
            {String(result.sheets_count ?? sheets.length)} feuille(s) analysée(s)
          </Badge>
          {sheets.map((sheet, index) => (
            <span
              key={index}
              className="inline-flex items-center gap-2 rounded-xl px-3 py-1.5 text-[12px]"
              style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)', color: 'var(--text-primary)' }}
            >
              {String(sheet.sheet)} · {String(sheet.rows ?? '?')} ligne(s) · {String(sheet.columns ?? '?')} colonne(s)
            </span>
          ))}
        </div>
      )}

      {hasPdf && (
        <>
          <div className="flex flex-wrap gap-2">
            <Badge tone="success" icon={FileText}>{String(result.pages_total)} page(s)</Badge>
            <Badge tone="info">{String(result.pages_extracted)} page(s) extraite(s)</Badge>
            {Boolean(result.title) && <Badge tone="neutral">Titre : {String(result.title)}</Badge>}
            {Boolean(result.author) && <Badge tone="neutral">Auteur : {String(result.author)}</Badge>}
          </div>
          {Boolean(result.preview) && (
            <CodeBlock className="max-h-48 overflow-y-auto">{String(result.preview)}</CodeBlock>
          )}
        </>
      )}

      {isSingleOp && operations.length === 0 && (
        <div className="grid gap-1.5 text-[12px]">
          <div className="flex flex-wrap items-center gap-2">
            {Boolean(result.renamed) && <Badge tone="success">Renommé</Badge>}
            {Boolean(result.moved) && <Badge tone="success">Déplacé</Badge>}
            {result.dry_run === true && <Badge tone="violet">Simulation</Badge>}
            {typeof result.category === 'string' && <Badge tone="info">{String(result.category)}</Badge>}
          </div>
          <div className="font-mono-code text-[11.5px] break-all" style={{ color: 'var(--text-secondary)' }}>
            {String(result.source_path)} → {String(result.dest_path)}
          </div>
        </div>
      )}

      {operations.length === 0 && !hasScan && !hasRestored && sheets.length === 0 && !hasPdf && !isSingleOp && !error && !skipped && (
        <CodeBlock>{JSON.stringify(result, null, 2)}</CodeBlock>
      )}

      {typeof result.report_path === 'string' && (
        <div className="hint break-all">
          Rapport généré : <span className="font-mono-code">{result.report_path}</span>
        </div>
      )}
    </div>
  )
}
