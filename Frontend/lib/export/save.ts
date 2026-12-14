// Saves a file the browser built, and the date stamps used in file names and titles.
export function saveFile(name: string, data: Blob | string, mime: string): void {
  const blob = data instanceof Blob ? data : new Blob([data], { type: mime })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = name
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1500)
}

const pad = (n: number) => String(n).padStart(2, '0')

/** "14/12/2026 11:40" for people, "2026-12-14" for file names. */
export function stamp(at: Date = new Date()): { text: string; file: string } {
  return {
    text: `${pad(at.getDate())}/${pad(at.getMonth() + 1)}/${at.getFullYear()} ${pad(at.getHours())}:${pad(at.getMinutes())}`,
    file: `${at.getFullYear()}-${pad(at.getMonth() + 1)}-${pad(at.getDate())}`,
  }
}

/** Plain text with a BOM, so Windows Notepad shows the Vietnamese letters. */
export function textFile(lines: string[]): string {
  return '﻿' + lines.join('\r\n')
}
