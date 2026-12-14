'use client'
// The rule list from GET /api/v1/rules, loaded once per page load and shared by every screen.
import { createContext, useContext, useEffect, useState, type ReactNode } from 'react'

import { getRules, type Area, type Rule, type RuleList } from '@/lib/api'
import { hasWord } from '@/lib/highlight'

interface RulesState {
  data: RuleList | null
  failed: boolean
  retry: () => void
}

const RulesContext = createContext<RulesState>({ data: null, failed: false, retry: () => {} })

export function RulesProvider({ children }: { children: ReactNode }) {
  const [data, setData] = useState<RuleList | null>(null)
  const [failed, setFailed] = useState(false)
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    let live = true
    setFailed(false)
    getRules()
      .then((r) => live && setData(r))
      .catch(() => live && setFailed(true))
    return () => {
      live = false
    }
  }, [attempt])
  return (
    <RulesContext.Provider value={{ data, failed, retry: () => setAttempt((n) => n + 1) }}>{children}</RulesContext.Provider>
  )
}

export const useRules = () => useContext(RulesContext)

export function areaName(data: RuleList | null, id: string | null | undefined): string {
  if (!id || id === 'unknown') return 'Ngoài phạm vi'
  return data?.areas.find((a) => a.id === id)?.name ?? id
}

/** Areas whose keywords appear in the text: the live panel's preview of what the server will read. */
export function detectAreas(areas: Area[], text: string): string[] {
  const lower = text.toLowerCase()
  return areas.filter((a) => a.keywords.some((k) => hasWord(lower, k))).map((a) => a.id)
}

/** The keywords found, longest first, without ones contained in another found keyword. */
export function foundKeywords(areas: Area[], text: string): string[] {
  const lower = text.toLowerCase()
  const found = [...new Set(areas.flatMap((a) => a.keywords.filter((k) => hasWord(lower, k))))]
  return found.filter((k) => !found.some((x) => x !== k && x.includes(k))).slice(0, 10)
}

export function rulesOf(rules: Rule[], areaIds: string[]): Rule[] {
  return rules.filter((r) => areaIds.includes(r.area))
}
