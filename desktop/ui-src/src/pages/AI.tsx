import { useMemo, useState } from 'react'
import {
  Bot,
  BrainCircuit,
  CheckCircle2,
  FolderOpen,
  Info,
  Moon,
  Rocket,
  ShieldCheck,
  Sparkles,
  Sun,
  UserRound,
  Wand2,
  X,
} from 'lucide-react'
import logo from '../assets/logo.png'
import { call } from '../lib/bridge'
import { errMessage, useApp } from '../lib/app-context'
import type { ThemeMode } from '../types'
import { cn } from '../lib/cn'
import { useNavigate } from 'react-router-dom'

export function AIPage() {
  const { boot, refresh, notify } = useApp()
  const navigate = useNavigate()
  const ai = boot.ai
  const cfg = boot.config

  const configured = Boolean(ai.provider) && ai.provider !== 'none'
  const isExternal = configured && Boolean(ai.external)
  const [showMemory, setShowMemory] = useState(Boolean(ai.memory_enabled))
  const [name, setName] = useState(cfg.assistant_name)
  const [busy, setBusy] = useState(false)

  // Compute AI reason text
  const aiReason = ai.reason
    ? ai.available
      ? isExternal
        ? 'Prête après consentement explicite pour chaque envoi.'
        : 'Le modèle fonctionne localement : aucune donnée ne quitte ce PC.'
      : ai.reason
    : ai.message

  // Sparkles element to avoid JSX brace issues
  const sparkles = (
    <span
      className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl"
      style={{ background: configured ? 'var(--gradient-brand)' : 'var(--bg-surface)', color: configured ? '#fff' : 'var(--text-secondary)' }}
    >
      <Sparkles size={18} />
    </span>
  )

  return (
    <div className="fixed inset-0 z-[85] overflow-y-auto" style={{ background: 'var(--bg-app)' }}>
      <div className="mx-auto max-w-5xl px-4 py-6 md:py-10">
        <div className="flex items-center justify-between gap-3 mb-5">
          <div className="flex items-center gap-3">
            <div
              className="flex h-11 w-11 items-center justify-center rounded-2xl overflow-hidden"
              style={{ background: 'var(--gradient-brand)', boxShadow: 'var(--shadow-glow)' }}
            >
              <img src={logo} alt="" className="h-10 w-10 object-contain" />
            </div>
            <div>
              <div className="text-[16px] font-bold leading-tight" style={{ color: 'var(--text-primary)' }}>
                Intelligence Artificielle
              </div>
              <div className="text-[11.5px]" style={{ color: 'var(--text-muted)' }}>
                Configuration globale par NEMESIS ADMIN · tout reste sur cet ordinateur
              </div>
            </div>
          </div>

          <button className="btn btn-ghost w-8 h-8 rounded-full flex items-center justify-center" onClick={() => void navigate('settings')}>
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="card p-5 md:p-7">
          <div className="flex items-start gap-3 mb-5">
            <span className="flex h-11 w-11 items-center justify-center rounded-2xl overflow-hidden">
              {sparkles}
            </span>
            <div>
              <h2 className="text-lg md:text-xl font-bold" style={{ color: 'var(--text-primary)' }}>
                {configured ? 'IA configurée' : 'IA inactive (mode local)'}
              </h2>
              <p className="text-[12.5px] mt-1 leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
                {configured
                  ? isExternal
                    ? 'Fournisseur distant : une envoi de messages est déclenché après votre consentement.'
                    : 'Modèle local : aucune donnée ne quitte cet ordinateur.'
                  : aiReason}
              </p>
            </div>
          </div>

          <div className="space-y-4">
            <div className="rounded-2xl p-4" style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)' }}>
              <div className="flex items-start gap-3">
                <span
                  className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl"
                  style={{ background: configured ? 'var(--gradient-brand)' : 'var(--bg-surface)', color: configured ? '#fff' : 'var(--text-secondary)' }}
                >
                  {sparkles}
                </span>
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-[13.5px] font-semibold" style={{ color: 'var(--text-primary)' }}>
                      {ai.provider_label}
                    </span>
                    {configured && (
                      <span className="inline-flex items-center gap-2 rounded bg-[var(--accent-soft)] px-2.5 py-0.5 text-sm">
                        {ai.available ? <ShieldCheck className="h-4 w-4" /> : <X className="h-4 w-4" />}
                        {ai.available ? 'Disponible' : 'Indisponible'}
                      </span>
                    )}
                    {configured && isExternal && (
                      <span className="inline-flex items-center gap-2 rounded bg-[var(--accent-soft)] px-2.5 py-0.5 text-sm">
                        <Bot className="h-4 w-4" /> Fournisseur distant
                      </span>
                    )}
                  </div>
                  <div className="text-[12px] mt-1 leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
                    {configured
                      ? ai.available
                        ? isExternal
                          ? 'Prête après consentement explicite pour chaque envoi.'
                          : 'Le modèle fonctionne localement : aucune donnée ne quitte ce PC.'
                        : aiReason
                      : aiReason}
                  </div>
                </div>
              </div>
            </div>

            {configured && !ai.available && (
              <div className="rounded-2xl p-4 bg-[var(--bg-surface)] border border-[var(--border-subtle)]">
                <p className="text-[12px] text-[var(--warning)]">
                  {aiReason}
                </p>
              </div>
            )}

            {isExternal && (
              <>
                <div className="rounded-2xl p-4 bg-[var(--bg-surface)] border border-[var(--border-subtle)]">
                  <p className="text-[12px] text-[var(--warning)]">
                    Données transmises à {ai.provider_label}
                    {ai.disclosure || 'En utilisant l\'IA, le texte de vos messages est transmis au fournisseur choisi. NEMESIS n\'envoie jamais vos fichiers automatiquement.'}
                  </p>
                  <label className="flex items-start gap-2.5 cursor-pointer text-[12px] leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
                    <input type="checkbox" className="mt-1" checked={true} onChange={(event) => setShowMemory(event.target.checked)} />
                    <span>
                      J'ai lu la notice et j'accepte la transmission de mes messages à <strong>{ai.provider_label}</strong>. Aucun fichier n'est envoyé automatiquement. Je peux retirer ce consentement à tout moment dans la page Paramètres.
                    </span>
                  </label>
                </div>
              </>
            )}

            {configured && !isExternal && ai.available && (
              <div className="rounded-2xl p-4 bg-[var(--success)] text-[var(--success)]">
                <p className="text-[12px]">
                  Traitement local: le modèle d'intelligence artificielle fonctionne sur votre ordinateur : aucune donnée ne quitte la machine.
                </p>
              </div>
            )}

            {configured && !ai.available && (
              <div className="rounded-2xl p-4 bg-[var(--warning)] text-[var(--warning)]">
                <p className="text-[12px]">
                  IA indisponible pour le moment: {aiReason}
                </p>
              </div>
            )}

            {configured && (
              <div className="flex items-center justify-between gap-4 rounded-2xl px-4 py-3" style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)' }}>
                <div>
                  <div className="text-[12.5px] font-semibold" style={{ color: 'var(--text-primary)' }}>Mémoriser les conversations (facultatif)</div>
                  <div className="text-[11.5px] mt-0.5" style={{ color: 'var(--text-secondary)' }}>
                    Stockées uniquement dans la base locale NEMESIS de votre profil. Effaçables à tout moment.
                  </div>
                </div>
                <button
                  onClick={(e: any) => { e.target.checked = !e.target.checked; setShowMemory(e.target.checked); }}
                  className="btn btn-sm px-3 py-1 rounded text-[11px]"
                >
                  {showMemory ? 'Désactiver mémoire' : 'Activer mémoire'}
                </button>
              </div>
            )}

            {!configured && (
              <div className="rounded-2xl p-4 bg-[var(--bg-surface)] border border-[var(--border-subtle)]">
                <p className="text-[12px] text-[var(--success)]">
                  Sans IA : un choix complet
                  Le tri, la surveillance, les règles, les rapports PDF/Excel, les notifications et l'historique fonctionnent sans IA.
                  Vous pourrez en profiter plus tard si le propriétaire active un fournisseur.
                </p>
              </div>
            )}

            {configured && !ai.available && (
              <div className="rounded-2xl p-4 bg-[var(--warning)] text-[var(--warning)]">
                <p className="text-[12px]">
                  IA indisponible pour le moment: {aiReason}
                </p>
              </div>
            )}

            {configured && ai.available && (
              <div className="flex items-center justify-between gap-4 rounded-2xl px-4 py-3" style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)' }}>
                <div>
                  <div className="text-[12.5px] font-semibold" style={{ color: 'var(--text-primary)' }}>Mémoriser les conversations (facultatif)</div>
                  <div className="text-[11.5px] mt-0.5" style={{ color: 'var(--text-secondary)' }}>
                    Stockées uniquement dans la base locale NEMESIS de votre profil. Effaçables à tout moment.
                  </div>
                </div>
                <button
                  onClick={(e: any) => { e.target.checked = !e.target.checked; setShowMemory(e.target.checked); }}
                  className="btn btn-sm px-3 py-1 rounded text-[11px]"
                >
                  {showMemory ? 'Désactiver mémoire' : 'Activer mémoire'}
                </button>
              </div>
            )}
          </div>
        </div>

        <div
          className="flex flex-wrap items-center justify-between gap-2 mt-6 pt-4"
          style={{ borderTop: '1px solid var(--border-subtle)' }}
        >
          <button className="btn btn-ghost w-8 h-8 rounded-full flex items-center justify-center" onClick={() => void navigate('settings')}>
            <X className="w-4 h-4" />
          </button>
          <button className="btn btn-primary w-8 h-8 rounded-full flex items-center justify-center" onClick={() => void navigate('dashboard')}>
            <CheckCircle2 className="w-4 h-4" />
          </button>
        </div>
      </div>
    </div>
  )
}