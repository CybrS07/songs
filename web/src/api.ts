export type Kind = 'audio' | 'video'

export interface VideoInfo {
  url: string
  title: string
  author: string
  length: number
  thumbnail: string
  resolutions: string[]
}

export const BASE = import.meta.env.BASE_URL.replace(/\/$/, '')
const HEAD = { 'Content-Type': 'application/json', 'X-Requested-With': 'app' }

async function req<T>(path: string, opts: RequestInit = {}): Promise<T> {
  const r = await fetch(BASE + path, { headers: HEAD, ...opts })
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
  get: async (item: { url: string; kind: Kind; resolution: string | null }) => {
    const r = await fetch(`${BASE}/api/get`, { method: 'POST', headers: HEAD, body: JSON.stringify(item) })
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || 'The server took too long or failed.')
    return { name: decodeURIComponent(r.headers.get('X-File-Name') || 'download'), blob: await r.blob() }
  },
  health: () => req<{ ok: boolean }>('/api/health'),
  config: () => req<SiteConfig>('/api/config'),
}

export interface SiteConfig {
  title: string; description: string; placeholder: string; hint: string; footer: string
  colors: Record<'bg' | 'card' | 'accent' | 'text', string>
  animated_background: boolean; animated_icons: boolean
  background_style: 'aurora' | 'blobs' | 'plain'; aurora_colors: { first: string; second: string; third: string }
  icon: 'note' | 'disc' | 'headphones' | 'wave' | 'film'; card_radius: string; font: 'system' | 'serif' | 'mono' | 'rounded'
  animated_title: boolean; click_sparks: boolean; spotlight_cards: boolean; add_button: string; download_button: string
  sections: { name: 'input' | 'pending' | 'queue' | 'library'; visible: boolean }[]
  links: { label: string; url: string }[]
}
export const fmtTime = (s: number) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`
export const fmtSize = (b: number) => (b > 1e6 ? `${(b / 1e6).toFixed(1)} MB` : `${(b / 1e3).toFixed(0)} KB`)
