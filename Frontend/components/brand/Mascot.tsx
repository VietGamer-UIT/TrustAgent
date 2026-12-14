// The toad with its clipboard (DESIGN.md 6.3). Pose 0 is the mark; 1 reading, 2 violation, 3 a question, 4 no violation.
// Decorative: the words beside it always carry the meaning.
export function Mascot({ pose = 0, className }: { pose?: 0 | 1 | 2 | 3 | 4; className?: string }) {
  return (
    <svg className={className} aria-hidden="true" viewBox="0 0 84 78">
      <use href={pose === 0 ? '#b-mark' : `#b-coc${pose}`} />
    </svg>
  )
}

export function Icon({ name, className = 'i' }: { name: string; className?: string }) {
  return (
    <svg className={className} aria-hidden="true">
      <use href={`#i-${name}`} />
    </svg>
  )
}
