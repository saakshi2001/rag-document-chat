import * as React from 'react'
import { query, getDocuments, type DocumentSummary, type SourceCitation } from '../api'
import Answer from '../components/Answer'

interface ChatMessage {
  id: string
  question: string
  answer: string
  answered: boolean
  sources: SourceCitation[]
}

/** The conversation survives moving between pages; it is cleared on logout or when the tab closes. */
function loadMessages(): ChatMessage[] {
  try {
    return JSON.parse(sessionStorage.getItem('chat') || '[]')
  } catch {
    return []
  }
}

const EXAMPLES = [
  'What is the deadline for submitting expenses?',
  'How long is the warranty, and what voids it?',
  'Who is responsible for each action item?',
]

export default function Chat() {
  const [question, setQuestion] = React.useState('')
  const [messages, setMessages] = React.useState<ChatMessage[]>(loadMessages)
  const [pending, setPending] = React.useState<string | null>(null)
  const threadEnd = React.useRef<HTMLDivElement>(null)
  const [loading, setLoading] = React.useState(false)
  const [documents, setDocuments] = React.useState<DocumentSummary[]>([])
  const [selectedDocumentIds, setSelectedDocumentIds] = React.useState<number[]>([])
  const [error, setError] = React.useState<string | null>(null)

  const loadDocuments = async () => {
    try {
      const docs = await getDocuments()
      setDocuments(docs)
    } catch (err) {
      console.error('Failed to load documents', err)
    }
  }

  React.useEffect(() => {
    loadDocuments()
  }, [])

  React.useEffect(() => {
    sessionStorage.setItem('chat', JSON.stringify(messages))
  }, [messages])

  React.useEffect(() => {
    threadEnd.current?.scrollIntoView({ block: 'nearest' })
  }, [messages, pending])

  const toggleDocument = (documentId: number) => {
    setSelectedDocumentIds((prev) =>
      prev.includes(documentId)
        ? prev.filter((id) => id !== documentId)
        : [...prev, documentId]
    )
  }

  const selectAllDocuments = () => {
    setSelectedDocumentIds(documents.map((doc) => doc.id))
  }

  const clearDocumentSelection = () => {
    setSelectedDocumentIds([])
  }

  const scopeLabel =
    selectedDocumentIds.length === 0
      ? 'All documents'
      : `${selectedDocumentIds.length} selected`

  const handleAsk = async () => {
    if (!question.trim()) return
    setLoading(true)
    setError(null)
    const currentQuestion = question.trim()
    setQuestion('')
    setPending(currentQuestion)

    try {
      const resp = await query(
        currentQuestion,
        selectedDocumentIds.length > 0 ? selectedDocumentIds : undefined
      )
      setMessages((prev) => [
        ...prev,
        {
          id: `${Date.now()}`,
          question: currentQuestion,
          answer: resp.answer,
          answered: resp.answered,
          sources: resp.sources ?? [],
        },
      ])
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Query failed. Please try again.')
      setQuestion(currentQuestion)
    } finally {
      setLoading(false)
      setPending(null)
    }
  }

  const handleKeyDown = (event: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      handleAsk()
    }
  }

  return (
    <div className="chat">
      <div className="page-heading">
        <div>
          <h2>Ask your documents</h2>
          <p>Select one or more documents, or leave all unchecked to search everything.</p>
        </div>
        <span className="badge">{scopeLabel}</span>
      </div>

      <div className="document-selector">
        <div className="document-selector-header">
          <label>Search scope</label>
          <div className="document-selector-actions">
            <button type="button" className="link-button" onClick={selectAllDocuments}>
              Select all
            </button>
            <button type="button" className="link-button" onClick={clearDocumentSelection}>
              Clear
            </button>
          </div>
        </div>
        {documents.length === 0 ? (
          <div className="empty-state compact">
            Upload a PDF or text file first, then come back here to ask questions.
          </div>
        ) : (
          <ul className="document-checklist">
            {documents.map((doc) => {
              const checked = selectedDocumentIds.includes(doc.id)
              return (
                <li key={doc.id}>
                  <label className={`document-option ${checked ? 'selected' : ''}`}>
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={() => toggleDocument(doc.id)}
                    />
                    <span className="document-option-text">
                      <strong>{doc.filename}</strong>
                    </span>
                  </label>
                </li>
              )
            })}
          </ul>
        )}
      </div>

      <div className="chat-thread">
        {messages.length === 0 && !pending ? (
          <div className="chat-placeholder">
            <p>Try asking:</p>
            <ul>
              {EXAMPLES.map((example) => (
                <li key={example}>
                  <button type="button" className="link-button" onClick={() => setQuestion(example)}>
                    {example}
                  </button>
                </li>
              ))}
            </ul>
          </div>
        ) : (
          messages.map((message) => (
            <article key={message.id} className="chat-message">
              <div className="chat-bubble question">
                <span className="bubble-label">You</span>
                <p>{message.question}</p>
              </div>
              <Answer text={message.answer} answered={message.answered} sources={message.sources} />
            </article>
          ))
        )}
        {pending && (
          <article className="chat-message" aria-live="polite">
            <div className="chat-bubble question">
              <span className="bubble-label">You</span>
              <p>{pending}</p>
            </div>
            <div className="chat-bubble answer thinking">Reading your documents…</div>
          </article>
        )}
        <div ref={threadEnd} />
      </div>

      <div className="chat-composer">
        <textarea
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="Ask a question about your documents..."
          disabled={loading}
        />
        <button onClick={handleAsk} disabled={!question.trim() || loading}>
          {loading ? 'Answering…' : 'Ask'}
        </button>
      </div>
      {error && <div className="error">{error}</div>}
    </div>
  )
}
