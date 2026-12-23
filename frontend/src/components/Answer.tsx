import * as React from 'react'
import type { SourceCitation } from '../api'

interface AnswerProps {
  text: string
  answered: boolean
  sources: SourceCitation[]
}

/** Source numbers the answer refers to, e.g. "[1]" or "[2, 3]". */
function citedNumbers(text: string, count: number): Set<number> {
  const found = new Set<number>()
  for (const match of text.matchAll(/\[(\d+(?:\s*,\s*\d+)*)\]/g)) {
    for (const part of match[1].split(',')) {
      const n = Number(part)
      if (n >= 1 && n <= count) found.add(n)
    }
  }
  return found
}

export default function Answer({ text, answered, sources }: AnswerProps) {
  const [open, setOpen] = React.useState<number | null>(null)
  const [showAll, setShowAll] = React.useState(false)
  const cited = citedNumbers(text, sources.length)

  const numbered = sources.map((source, index) => ({ source, n: index + 1 }))
  const main = numbered.filter(({ n }) => cited.has(n))
  const visible = showAll ? numbered : main
  const hidden = numbered.length - main.length

  const renderText = () =>
    text.split(/(\[\d+(?:\s*,\s*\d+)*\])/g).map((part, index) => {
      const numbers = [...citedNumbers(part, sources.length)]
      if (!/^\[[\d,\s]+\]$/.test(part) || numbers.length === 0) return part
      return numbers.map((n) => (
        <button
          key={`${index}-${n}`}
          type="button"
          className="citation"
          aria-label={`Show source ${n}`}
          onClick={() => setOpen(n)}
        >
          {n}
        </button>
      ))
    })

  return (
    <div className={`chat-bubble answer ${answered ? '' : 'not-found'}`}>
      <span className="bubble-label">{answered ? 'Answer' : 'No answer found'}</span>
      <p>{renderText()}</p>
      {sources.length > 0 && (
        <div className="source-list">
          {visible.length > 0 && <h4>Sources</h4>}
          {visible.map(({ source, n }) => {
            const expanded = open === n
            return (
              <button
                key={source.chunk_id}
                type="button"
                className="source-card source-card-interactive"
                aria-expanded={expanded}
                onClick={() => setOpen(expanded ? null : n)}
              >
                <div className="source-meta">
                  <strong>
                    {n}. {source.filename}
                    {source.page ? `, page ${source.page}` : ''}
                  </strong>
                </div>
                <p>{expanded ? source.content ?? source.excerpt : `${source.excerpt.slice(0, 140)}…`}</p>
              </button>
            )
          })}
          {hidden > 0 && (
            <button type="button" className="link-button show-passages" onClick={() => setShowAll(!showAll)}>
              {showAll ? 'Hide passages' : `Show the ${hidden} ${main.length > 0 ? 'other ' : ''}passages searched`}
            </button>
          )}
        </div>
      )}
    </div>
  )
}
