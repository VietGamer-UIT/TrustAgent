// Link to the trial feedback form, read on the server from FEEDBACK_URL. The browser only ever sees /gop-y,
// which redirects there. Only an https address is used; anything else (or nothing) hides the feedback links.
export function feedbackUrl(): string | null {
  const raw = process.env.FEEDBACK_URL?.trim() ?? ''
  return /^https:\/\/[^\s"'<>]+$/.test(raw) ? raw : null
}

export const FEEDBACK_PATH = '/gop-y'
