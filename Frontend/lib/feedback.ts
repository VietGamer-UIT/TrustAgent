// Link to the trial feedback form, set at build time with NEXT_PUBLIC_FEEDBACK_URL.
// Only an https address is used; anything else (or nothing) hides the feedback links.
const raw = process.env.NEXT_PUBLIC_FEEDBACK_URL?.trim() ?? ''

export const FEEDBACK_URL: string | null = /^https:\/\/[^\s"'<>]+$/.test(raw) ? raw : null
