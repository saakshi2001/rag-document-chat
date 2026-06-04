import * as React from 'react'
import { useNavigate } from 'react-router-dom'
import { query, getDocuments, type DocumentSummary, type SourceCitation } from '../api'

interface ChatMessage {
  id: string
  question: string
  answer: string
  sources: SourceCitation[]
}

export default function Chat() {
  const navigate = useNavigate()
  const [question, setQuestion] = React.useState('')
  const [messages, setMessages] = React.useState<ChatMessage[]>([])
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
          sources: resp.sources ?? [],
        },
      ])
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Query failed. Please try again.')
      setQuestion(currentQuestion)
    } finally {
      setLoading(false)
    }
  }

  const handleSourceClick = (documentId: number) => {
    navigate(`/upload?document=${documentId}#doc-${documentId}`)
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
        {messages.length === 0 ? (
          <div className="chat-placeholder">
            <p>Try asking:</p>
            <ul>
              <li>What are the main topics in my document?</li>
              <li>Summarize the key findings.</li>
              <li>What does the document say about [topic]?</li>
            </ul>
          </div>
        ) : (
          messages.map((message) => (
            <article key={message.id} className="chat-message">
              <div className="chat-bubble question">
                <span className="bubble-label">You</span>
                <p>{message.question}</p>
              </div>
              <div className="chat-bubble answer">
                <span className="bubble-label">Answer</span>
                <p>{message.answer}</p>
                {message.sources.length > 0 && (
                  <div className="source-list">
                    <h4>Sources</h4>
                    {message.sources.map((source) => (
                      <button
                        key={source.chunk_id}
                        type="button"
                        className="source-card source-card-interactive"
                        onClick={() => handleSourceClick(source.document_id)}
                        title={`Open ${source.filename}`}
                      >
                        <div className="source-meta">
                          <strong>{source.filename}</strong>
                          {source.score != null && (
                            <span className="source-score">score {source.score.toFixed(3)}</span>
                          )}
                        </div>
                        <p>{source.excerpt}</p>
                        <span className="source-link-hint">View document →</span>
                      </button>
                    ))}
                  </div>
                )}
              </div>
            </article>
          ))
        )}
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
          {loading ? 'Searching...' : 'Ask'}
        </button>
      </div>
      {error && <div className="error">{error}</div>}
    </div>
  )
}
