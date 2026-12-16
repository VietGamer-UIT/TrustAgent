'use client'
// Whether a feedback form is set, so client components can show the "Góp ý" link.
import { createContext, useContext, type ReactNode } from 'react'

const Ctx = createContext(false)

export function FeedbackProvider({ on, children }: { on: boolean; children: ReactNode }) {
  return <Ctx.Provider value={on}>{children}</Ctx.Provider>
}

export const useFeedback = () => useContext(Ctx)
