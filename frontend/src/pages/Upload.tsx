import React, { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { uploadFile, getDocuments, deleteDocument, type DocumentSummary } from '../api'

export default function Upload() {
  const [searchParams] = useSearchParams()
  const highlightedDocumentId = searchParams.get('document')
  const [file, setFile] = useState<File | null>(null)
  const [status, setStatus] = useState<string | null>(null)
  const [documents, setDocuments] = useState<DocumentSummary[]>([])
  const [uploading, setUploading] = useState(false)

  const loadDocuments = async () => {
    try {
      const docs = await getDocuments()
      setDocuments(docs)
    } catch (err) {
      console.error('Failed to load documents', err)
    }
  }

  useEffect(() => {
    loadDocuments()
  }, [])

  useEffect(() => {
    if (!highlightedDocumentId || documents.length === 0) return

    const target = document.getElementById(`doc-${highlightedDocumentId}`)
    if (!target) return

    target.scrollIntoView({ behavior: 'smooth', block: 'center' })
    target.classList.add('doc-row-highlighted')

    const timer = window.setTimeout(() => {
      target.classList.remove('doc-row-highlighted')
    }, 2600)

    return () => window.clearTimeout(timer)
  }, [highlightedDocumentId, documents])

  const handleUpload = async () => {
    if (!file) return
    setUploading(true)
    setStatus('Uploading and indexing...')
    try {
      const resp = await uploadFile(file)
      setStatus(`Indexed "${file.name}"`)
      setFile(null)
      await loadDocuments()
    } catch (err: any) {
      setStatus(err?.response?.data?.detail || 'Upload failed')
    } finally {
      setUploading(false)
    }
  }

  const handleDelete = async (documentId: number, filename: string) => {
    if (!window.confirm(`Delete "${filename}"?`)) return
    try {
      await deleteDocument(documentId)
      setStatus(`Deleted "${filename}"`)
      await loadDocuments()
    } catch (err: any) {
      setStatus(err?.response?.data?.detail || 'Delete failed')
    }
  }

  return (
    <div className="upload">
      <div className="upload-panel">
        <div className="page-heading">
          <div>
            <h2>Upload documents</h2>
            <p>PDF and plain-text files up to 50 MB. Text is chunked and embedded for retrieval.</p>
          </div>
        </div>

        <div className="upload-dropzone">
          <input
            type="file"
            accept=".pdf,.txt,application/pdf,text/plain"
            onChange={(e) => setFile(e.target.files?.[0] || null)}
          />
          {file && <p className="file-name">Selected: {file.name}</p>}
        </div>

        <button onClick={handleUpload} disabled={!file || uploading}>
          {uploading ? 'Processing...' : 'Upload & Index'}
        </button>
        {status && (
          <div
            className={`status ${
              status.includes('failed') || status.includes('Delete failed') ? 'status-error' : ''
            }`}
          >
            {status}
          </div>
        )}
      </div>

      <div className="upload-history">
        <h3>Your library</h3>
        {documents.length === 0 ? (
          <div className="empty-state">No documents yet. Upload your first file to get started.</div>
        ) : (
          <ul>
            {documents.map((doc) => (
              <li
                key={doc.id}
                id={`doc-${doc.id}`}
                className={
                  highlightedDocumentId === String(doc.id) ? 'doc-row-highlighted' : undefined
                }
              >
                <div className="doc-info">
                  <strong>{doc.filename}</strong>
                  <span>
                    {new Date(doc.created_at).toLocaleString()}
                  </span>
                </div>
                <button
                  className="danger-button"
                  onClick={() => handleDelete(doc.id, doc.filename)}
                >
                  Delete
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  )
}
