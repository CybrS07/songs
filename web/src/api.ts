export type Kind = 'audio' | 'video'

export interface VideoInfo {
  url: string
  title: string
  author: string
  length: number
  thumbnail: string
  resolutions: string[]
}

export interface Job {
  id: string
  url: string
  title: string
  thumbnail: string | null
  kind: Kind
  resolution: string | null
  status: 'queued' | 'running' | 'done' | 'error'
  progress: number
  message: string
  file: string | null
}

export interface MediaFile {
  name: string
  size: number
  type: Kind
}

async function req<T>(path: string, opts: RequestInit = {}): Promise<T> {
  const r = await fetch(path, { headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'app' }, ...opts })
  const data = await r.json().catch(() => ({}))
  if (!r.ok) throw new Error(data.error || r.statusText)
  return data as T
}

export const api = {
  info: (urls: string[]) =>
    req<{ items: VideoInfo[]; errors: { url: string; error: string }[] }>('/api/info', {
      method: 'POST',
      body: JSON.stringify({ urls }),
    }),
  download: (items: { url: string; title: string; thumbnail: string; kind: Kind; resolution: string | null }[]) =>
    req('/api/download', { method: 'POST', body: JSON.stringify({ items }) }),
  jobs: () => req<Job[]>('/api/jobs'),
  clearJobs: () => req('/api/jobs/clear', { method: 'POST' }),
  files: () => req<MediaFile[]>('/api/files'),
  deleteFile: (name: string) => req(`/api/files/${encodeURIComponent(name)}`, { method: 'DELETE' }),
  health: () => req<{ ok: boolean }>('/api/health'),
  config: () => req<SiteConfig>('/api/config'),
}

export interface SiteConfig {
  title: string; description: string; placeholder: string; hint: string; footer: string
  colors: Record<'bg' | 'card' | 'accent' | 'text', string>
  animated_background: boolean; animated_icons: boolean
  sections: { name: 'input' | 'pending' | 'queue' | 'library'; visible: boolean }[]
  links: { label: string; url: string }[]
}
export const fileUrl = (name: string, dl = false) =>
  `/files/${encodeURIComponent(name)}${dl ? '?dl=1' : ''}`

export const fmtTime = (s: number) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`
export const fmtSize = (b: number) => (b > 1e6 ? `${(b / 1e6).toFixed(1)} MB` : `${(b / 1e3).toFixed(0)} KB`)
