'use client'
// The result on screen, shared with "Hỏi TrustAgent" so it can answer "why" questions about it.
import { createContext, useContext, useState, type ReactNode } from 'react'

import type { ResultSummary } from '@/lib/ask'

type Current = (ResultSummary & { status: string }) | null
const Ctx = createContext<{ current: Current; setCurrent: (c: Current) => void }>({ current: null, setCurrent: () => {} })

export function CurrentResultProvider({ children }: { children: ReactNode }) {
  const [current, setCurrent] = useState<Current>(null)
  return <Ctx.Provider value={{ current, setCurrent }}>{children}</Ctx.Provider>
}

export const useCurrentResult = () => useContext(Ctx)
