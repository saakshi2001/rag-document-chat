import axios from 'axios'

export interface DocumentSummary {
  id: number
  filename: string
  created_at: string
  chunk_count?: number
}

export interface SourceCitation {
  chunk_id: number
  document_id: number
  filename: string
  excerpt: string
  score?: number | null
}

export interface QueryResult {
  answer: string
  sources: SourceCitation[]
}

const API = axios.create({
  baseURL: import.meta.env.VITE_API_URL || 'http://localhost:8000',
})

export function setAuthToken(token: string | null) {
  if (token) {
    API.defaults.headers.common.Authorization = `Bearer ${token}`
  } else {
    delete API.defaults.headers.common.Authorization
  }
}

export async function signup(email: string, password: string) {
  const resp = await API.post('/signup', { email, password })
  return resp.data.access_token as string
}

export async function login(email: string, password: string) {
  const params = new URLSearchParams()
  params.append('username', email)
  params.append('password', password)
  const resp = await API.post('/login', params)
  return resp.data.access_token as string
}

export async function uploadFile(file: File) {
  const form = new FormData()
  form.append('file', file)
  const resp = await API.post('/upload', form)
  return resp.data as { document_id: number; chunk_count: number }
}

export async function getDocuments(): Promise<DocumentSummary[]> {
  const resp = await API.get('/documents')
  return resp.data
}

export async function deleteDocument(documentId: number) {
  const resp = await API.delete(`/documents/${documentId}`)
  return resp.data
}

export async function query(q: string, documentIds?: number[]): Promise<QueryResult> {
  const body: Record<string, unknown> = { query: q }
  if (documentIds && documentIds.length > 0) {
    body.document_ids = documentIds
  }
  const resp = await API.post('/query', body)
  return resp.data
}

export async function checkHealth() {
  const resp = await API.get('/health')
  return resp.data as { status: string; database: boolean; redis: boolean }
}

export default API
