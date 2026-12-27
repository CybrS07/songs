import { useCallback, useEffect, useRef, useState } from 'react'
import { api, fileUrl, fmtSize, fmtTime, type Job, type Kind, type SiteConfig, type MediaFile, type VideoInfo } from './api'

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
  const doneCount = useRef(0)
  const [online, setOnline] = useState(true)

  // Keep checking that the Python server is reachable; reload data when it comes back.
  useEffect(() => {
    let wasOnline = true
    const check = () =>
      api.health().then(
        () => {
          if (!wasOnline) loadFilesRef.current()
          wasOnline = true
          setOnline(true)
        },
        () => {
          wasOnline = false
          setOnline(false)
        },
      )
    check()
    const t = setInterval(check, 3000)
    return () => clearInterval(t)
  }, [])

  const loadFiles = useCallback(() => api.files().then(setFiles).catch(() => {}), [])
  const loadFilesRef = useRef(loadFiles)

  // Config first: it issues the visitor cookie the other calls rely on.
  useEffect(() => {
    api.config().then((c) => {
      for (const [k, v] of Object.entries(c.colors)) document.documentElement.style.setProperty(`--${k}`, v)
      setSite(c)
      loadFiles()
    }).catch(() => setOnline(false))
  }, [loadFiles, online])

  // Poll the queue while anything is active; refresh the library when jobs finish.
  const active = jobs.some((j) => j.status === 'queued' || j.status === 'running')
  useEffect(() => {
    const tick = () =>
      api.jobs().catch(() => null).then((js) => {
        if (!js) return
        setJobs(js)
        const done = js.filter((j) => j.status === 'done').length
        if (done !== doneCount.current) {
          doneCount.current = done
          loadFiles()
        }
      })
    if (!site) return
    tick()
    if (!active) return
    const t = setInterval(tick, 700)
    return () => clearInterval(t)
  }, [active, loadFiles, site])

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

  async function downloadSelected() {
    if (!selected.length) return
    try {
    await api.download(
      selected.map((p) => ({
        url: p.url,
        title: p.title,
        thumbnail: p.thumbnail,
        kind: p.kind,
        resolution: p.kind === 'video' ? p.resolution : null,
      })),
    )
    setPending((ps) => ps.filter((p) => !p.selected))
    setJobs(await api.jobs())
    } catch (e) {
      setErrors([(e as Error).message])
    }
  }

  async function remove(f: MediaFile) {
    if (!confirm(`Delete "${f.name}"?`)) return
    await api.deleteFile(f.name)
    if (playing?.name === f.name) setPlaying(null)
    loadFiles()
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
            {loading ? 'Loading…' : 'Add links'}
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
                Download {selected.length || ''}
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
              <button className="ghost small" onClick={() => api.clearJobs().then(api.jobs).then(setJobs)}>
                Clear finished
              </button>
            )}
          </div>
          <section className="card">
            {jobs.map((j) => (
              <div key={j.id} className="job">
                {j.thumbnail && <img src={j.thumbnail} alt="" />}
                <div className="grow">
                  <div className="row spread">
                    <span className="title clip">{j.title}</span>
                    <span className={`badge ${j.status}`}>{j.status}</span>
                  </div>
                  <div className="bar">
                    <div className={j.status} style={{ width: `${j.status === 'error' ? 100 : j.progress}%` }} />
                  </div>
                  <div className={j.status === 'error' ? 'error' : 'muted'}>
                    {j.kind === 'video' ? `Video ${j.resolution ?? ''}` : 'Audio'} ·{' '}
                    {j.status === 'done' ? j.file : j.status === 'running' ? `${j.message} — ${Math.round(j.progress)}%` : j.message}
                  </div>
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
      <section className="card">
        {playing && (
          <div className="player">
            {playing.type === 'audio' ? (
              <audio key={playing.name} controls autoPlay src={fileUrl(playing.name)} />
            ) : (
              <video key={playing.name} controls autoPlay src={fileUrl(playing.name)} />
            )}
            <div className="muted">{playing.name}</div>
          </div>
        )}
        {files.length === 0 && <div className="muted">Nothing yet.</div>}
        {files.map((f) => (
          <div key={f.name} className={`file ${playing?.name === f.name ? 'current' : ''}`}>
            <Icon d={f.type === 'audio' ? NOTE : FILM} />
            <span className="grow clip" title={f.name}>
              {f.name}
            </span>
            <span className="muted">{fmtSize(f.size)}</span>
            <button className="ghost small" onClick={() => setPlaying(f)}>
              Play
            </button>
            <a className="btn" href={fileUrl(f.name, true)}>Save</a>
            <button className="ghost small" onClick={() => remove(f)}>
              Delete
            </button>
          </div>
        ))}
      </section>
      </>
    ),
  }
  return (
    <div className={site.animated_icons ? 'animate' : ''}>
      {site.animated_background && <div className="backdrop" aria-hidden="true"><i /><i /><i /></div>}
      <main>
        <h1><Icon d={NOTE} /> {site.title}</h1>
        {!online && <div className="banner">Can’t reach the server. This page reconnects automatically.</div>}
        <p className="notice">Video downloads are limited to 480p (no HD) to discourage reuse. Good enough to watch and keep for yourself.</p>
        <div className="center">
            {site.sections.filter((s) => s.visible).map((s) => <div key={s.name}>{blocks[s.name]}</div>)}
        </div>
        <footer>
          <p>{site.footer}</p>
          <nav>
            <a href="/privacy">Privacy policy</a>
            {site.links.filter((l) => l.url).map((l) => <a key={l.label} href={l.url} target="_blank" rel="noopener noreferrer">{l.label}</a>)}
          </nav>
          <p className="muted">This site sets one cookie to keep your queue and files private to you.</p>
        </footer>
      </main>
    </div>
  )
}
