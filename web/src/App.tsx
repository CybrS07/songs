import { useEffect, useRef, useState } from 'react'
import { api, fmtSize, fmtTime, BASE, type Kind, type SiteConfig, type VideoInfo } from './api'
import Aurora from './bits/Aurora'
import BlurText from './bits/BlurText'
import ClickSpark from './bits/ClickSpark'
import SpotlightCard from './bits/SpotlightCard'

interface Job { id: number; item: Pending; status: 'queued' | 'running' | 'done' | 'error'; message: string }
interface MediaFile { name: string; size: number; type: Kind; url: string }

interface Pending extends VideoInfo {
  selected: boolean
  kind: Kind
  resolution: string
}

function Icon({ d }: { d: string }) {
  return <svg className="icon" viewBox="0 0 24 24" aria-hidden="true"><path d={d} /></svg>
}
const NOTE = 'M9 18V5l11-2v13M9 18a3 3 0 1 1-6 0 3 3 0 0 1 6 0zm11-2a3 3 0 1 1-6 0 3 3 0 0 1 6 0z'
const FILM = 'M3 5h18v14H3zM10 9l5 3-5 3z'
const ICONS = {
  note: NOTE, film: FILM, wave: 'M3 12h2M8 6v12M13 3v18M18 7v10M22 12h-1',
  disc: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zm0 7a2 2 0 1 0 0 4 2 2 0 0 0 0-4z',
  headphones: 'M4 15v-3a8 8 0 0 1 16 0v3M4 14h4v6H4zM16 14h4v6h-4z',
}
const FONTS = { system: 'system-ui, sans-serif', serif: 'Georgia, serif', mono: 'ui-monospace, monospace', rounded: 'ui-rounded, "Trebuchet MS", sans-serif' }

export default function App() {
  const [site, setSite] = useState<SiteConfig | null>(null)
  const [text, setText] = useState('')
  const [loading, setLoading] = useState(false)
  const [errors, setErrors] = useState<string[]>([])
  const [pending, setPending] = useState<Pending[]>([])
  const [defaultKind, setDefaultKind] = useState<Kind>('audio')
  const [jobs, setJobs] = useState<Job[]>([])
  const [files, setFiles] = useState<MediaFile[]>([])
  const [playing, setPlaying] = useState<MediaFile | null>(null)
  const nextId = useRef(0)
  const [online, setOnline] = useState(true)

  useEffect(() => {
    api.config().then((c) => {
      const root = document.documentElement.style
      for (const [k, v] of Object.entries(c.colors)) root.setProperty(`--${k}`, v)
      root.setProperty('--radius', `${c.card_radius}px`)
      root.setProperty('--font', FONTS[c.font])
      setSite(c)
    }).catch(() => setOnline(false))
  }, [])

  // The queue lives in the browser: one server request per file, one at a time.
  useEffect(() => {
    if (jobs.some((j) => j.status === 'running')) return
    const job = jobs.find((j) => j.status === 'queued')
    if (!job) return
    const set = (patch: Partial<Job>) => setJobs((js) => js.map((j) => (j.id === job.id ? { ...j, ...patch } : j)))
    set({ status: 'running', message: 'Preparing your file' })
    const { url, kind, resolution } = job.item
    api.get({ url, kind, resolution: kind === 'video' ? resolution : null }).then(
      ({ name, blob }) => {
        setFiles((fs) => [{ name, size: blob.size, type: kind, url: URL.createObjectURL(blob) }, ...fs])
        set({ status: 'done', message: name })
      },
      (e: Error) => set({ status: 'error', message: e.message }),
    )
  }, [jobs])

  async function addLinks() {
    const urls = text.split(/[\s,]+/).filter(Boolean)
    if (!urls.length) return
    setLoading(true)
    setErrors([])
    try {
      const { items, errors } = await api.info(urls)
      const known = new Set(pending.map((p) => p.url))
      setPending((prev) => [
        ...prev,
        ...items
          .filter((i) => !known.has(i.url))
          .map((i) => ({ ...i, selected: true, kind: defaultKind, resolution: i.resolutions[0] ?? '' })),
      ])
      setErrors(errors.map((e) => `${e.url}: ${e.error}`))
      setText('')
    } catch (e) {
      setErrors([(e as Error).message])
    }
    setLoading(false)
  }

  const update = (url: string, patch: Partial<Pending>) =>
    setPending((ps) => ps.map((p) => (p.url === url ? { ...p, ...patch } : p)))

  const setAllKind = (kind: Kind) => {
    setDefaultKind(kind)
    setPending((ps) => ps.map((p) => ({ ...p, kind })))
  }

  const selected = pending.filter((p) => p.selected)
  const allSelected = pending.length > 0 && selected.length === pending.length

  function downloadSelected() {
    setJobs((js) => [...js, ...selected.map((item) => ({ id: nextId.current++, item, status: 'queued' as const, message: 'Waiting in queue' }))])
    setPending((ps) => ps.filter((p) => !p.selected))
  }

  function remove(f: MediaFile) {
    URL.revokeObjectURL(f.url)
    if (playing?.url === f.url) setPlaying(null)
    setFiles((fs) => fs.filter((x) => x.url !== f.url))
  }

  const finished = jobs.filter((j) => j.status === 'done' || j.status === 'error').length

  if (!site) return <main>{online ? 'Loading…' : 'Can’t reach the server. Retrying…'}</main>

  const blocks = {
    input: (
      <>
      <section className="card">
        <textarea
          rows={3}
          value={text}
          placeholder={site?.placeholder}
          aria-label="Links"
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) addLinks()
          }}
        />
        <div className="row spread">
          <span className="muted">{site?.hint}</span>
          <button onClick={addLinks} disabled={loading || !text.trim()}>
            {loading ? 'Loading…' : site.add_button}
          </button>
        </div>
        {errors.map((e) => (
          <div key={e} className="error">
            {e}
          </div>
        ))}
      </section>
      </>
    ),
    pending: (
      <>
      {pending.length > 0 && (
        <section className="card">
          <div className="row spread toolbar">
            <label className="row">
              <input
                type="checkbox"
                checked={allSelected}
                onChange={(e) => setPending((ps) => ps.map((p) => ({ ...p, selected: e.target.checked })))}
              />
              {selected.length} of {pending.length} selected
            </label>
            <div className="row">
              <span className="muted">Set all:</span>
              <div className="seg">
                {(['audio', 'video'] as Kind[]).map((k) => (
                  <button key={k} className={defaultKind === k ? 'on' : ''} onClick={() => setAllKind(k)}>
                    {k === 'audio' ? 'Audio' : 'Video'}
                  </button>
                ))}
              </div>
              <button className="ghost" onClick={() => setPending([])}>
                Clear
              </button>
              <button onClick={downloadSelected} disabled={!selected.length}>
                {site.download_button} {selected.length || ''}
              </button>
            </div>
          </div>

          {pending.map((p) => (
            <div key={p.url} className={`item ${p.selected ? '' : 'dim'}`}>
              <input type="checkbox" checked={p.selected} onChange={(e) => update(p.url, { selected: e.target.checked })} />
              <img src={p.thumbnail} alt="" />
              <div className="grow">
                <div className="title">{p.title}</div>
                <div className="muted">
                  {p.author} · {fmtTime(p.length)}
                </div>
              </div>
              <select value={p.kind} onChange={(e) => update(p.url, { kind: e.target.value as Kind })}>
                <option value="audio">Audio .m4a</option>
                <option value="video">Video .mp4</option>
              </select>
              {p.kind === 'video' && (
                <select value={p.resolution} onChange={(e) => update(p.url, { resolution: e.target.value })}>
                  {p.resolutions.map((r) => (
                    <option key={r}>{r}</option>
                  ))}
                </select>
              )}
              <button className="ghost x" title="Remove" onClick={() => setPending((ps) => ps.filter((x) => x.url !== p.url))}>
                ✕
              </button>
            </div>
          ))}
        </section>
      )}
      </>
    ),
    queue: (
      <>
      {jobs.length > 0 && (
        <>
          <div className="row spread">
            <h2>
              Queue <span className="muted">({finished}/{jobs.length} finished)</span>
            </h2>
            {finished > 0 && (
              <button className="ghost small" onClick={() => setJobs((js) => js.filter((j) => j.status === 'queued' || j.status === 'running'))}>
                Clear finished
              </button>
            )}
          </div>
          <section className="card">
            {jobs.map((j) => (
              <div key={j.id} className="job">
                <img src={j.item.thumbnail} alt="" />
                <div className="grow">
                  <div className="row spread">
                    <span className="title clip">{j.item.title}</span>
                    <span className={`badge ${j.status}`}>{j.status}</span>
                  </div>
                  <div className="bar"><div className={j.status} /></div>
                  <div className={j.status === 'error' ? 'error' : 'muted'}>{j.message}</div>
                </div>
              </div>
            ))}
          </section>
        </>
      )}
      </>
    ),
    library: (
      <>
      <h2>Downloaded</h2>
      <p className="muted">Press Save to keep a file. This list clears when you close the page.</p>
      <section className="card">
        {playing && (
          <div className="player">
            {playing.type === 'audio' ? (
              <audio key={playing.url} controls autoPlay src={playing.url} />
            ) : (
              <video key={playing.url} controls autoPlay src={playing.url} />
            )}
            <div className="muted">{playing.name}</div>
          </div>
        )}
        {files.length === 0 && <div className="muted">Nothing yet.</div>}
        {files.map((f) => (
          <div key={f.url} className={`file ${playing?.url === f.url ? 'current' : ''}`}>
            <Icon d={f.type === 'audio' ? NOTE : FILM} />
            <span className="grow clip" title={f.name}>
              {f.name}
            </span>
            <span className="muted">{fmtSize(f.size)}</span>
            <button className="ghost small" onClick={() => setPlaying(f)}>
              Play
            </button>
            <a className="btn" href={f.url} download={f.name}>Save</a>
            <button className="ghost small" onClick={() => remove(f)}>
              Delete
            </button>
          </div>
        ))}
      </section>
      </>
    ),
  }
  const bg = site.animated_background ? site.background_style : 'plain'
  const page = (
    <div className={site.animated_icons ? 'animate' : ''}>
      {bg === 'blobs' && <div className="backdrop" aria-hidden="true"><i /><i /><i /></div>}
      {bg === 'aurora' && (
        <div className="backdrop" aria-hidden="true">
          <Aurora colorStops={[site.aurora_colors.first, site.aurora_colors.second, site.aurora_colors.third]} />
        </div>
      )}
      <main>
        <h1>
          <Icon d={ICONS[site.icon]} />
          {site.animated_title ? <BlurText text={site.title} delay={120} /> : site.title}
        </h1>
        {!online && <div className="banner">Can’t reach the server. Reload to try again.</div>}
        <p className="notice">Video downloads are limited to 480p (no HD) to discourage reuse. Good enough to watch and keep for yourself.</p>
        <div className="center">
          {site.sections.filter((s) => s.visible).map((s) =>
            site.spotlight_cards && s.name === 'input'
              ? <SpotlightCard key={s.name} className="spot">{blocks[s.name]}</SpotlightCard>
              : <div key={s.name}>{blocks[s.name]}</div>)}
        </div>
        <footer>
          <p>{site.footer}</p>
          <nav>
            <a href={`${BASE}/privacy`}>Privacy policy</a>
            {site.links.filter((l) => l.url).map((l) => <a key={l.label} href={l.url} target="_blank" rel="noopener noreferrer">{l.label}</a>)}
          </nav>
          <p className="muted">This site sets one cookie for your visit.</p>
        </footer>
      </main>
    </div>
  )
  return site.click_sparks ? <ClickSpark>{page}</ClickSpark> : page
}
