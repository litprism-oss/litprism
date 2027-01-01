import { create } from 'zustand'
import type { CriteriaDraft } from '@/lib/benchmarkCriteria'

interface BenchmarkDraftStore {
  /** Reworded criteria per dataset slug. Survives navigation, not a reload (not persisted). */
  drafts: Record<string, CriteriaDraft>
  /** Whether the run uses the variant (true) or the published wording, per dataset slug. */
  useVariant: Record<string, boolean>
  setDraft: (slug: string, draft: CriteriaDraft) => void
  clearDraft: (slug: string) => void
  setUseVariant: (slug: string, v: boolean) => void
}

export const useBenchmarkDraftStore = create<BenchmarkDraftStore>()((set) => ({
  drafts: {},
  useVariant: {},
  setDraft: (slug, draft) => set((s) => ({ drafts: { ...s.drafts, [slug]: draft } })),
  clearDraft: (slug) =>
    set((s) => ({
      drafts: Object.fromEntries(Object.entries(s.drafts).filter(([k]) => k !== slug)),
      useVariant: Object.fromEntries(Object.entries(s.useVariant).filter(([k]) => k !== slug)),
    })),
  setUseVariant: (slug, v) => set((s) => ({ useVariant: { ...s.useVariant, [slug]: v } })),
}))
