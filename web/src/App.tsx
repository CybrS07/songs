import { useCallback, useEffect, useRef, useState } from 'react'
import FolderSettings from './FolderSettings'
import { api, fileUrl, fmtSize, fmtTime, type Job, type Kind, type MediaFile, type VideoInfo } from './api'

interface Pending extends VideoInfo {
  selected: boolean
  kind: Kind
  resolution: string
}

export default function App() {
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

  useEffect(() => {
    loadFiles()
  }, [loadFiles])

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
    tick()
    if (!active) return
    const t = setInterval(tick, 700)
    return () => clearInterval(t)
  }, [active, loadFiles])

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
  }

  async function remove(f: MediaFile) {
    if (!confirm(`Delete "${f.name}"?`)) return
    await api.deleteFile(f.name)
    if (playing?.name === f.name) setPlaying(null)
    loadFiles()
  }

  const finished = jobs.filter((j) => j.status === 'done' || j.status === 'error').length

  return (
    <main>
      <h1>Songs Downloader</h1>

      {!online && (
        <div className="banner">
          Can’t reach the Python server on port 5000. Start it with <code>npm run dev</code> (or{' '}
          <code>uv run songs</code>) — this page reconnects automatically.
        </div>
      )}

      <FolderSettings onChange={loadFiles} />

      {/* ---- add links ---- */}
      <section className="card">
        <textarea
          rows={3}
          value={text}
          placeholder="Paste YouTube links or playlists — one per line"
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) addLinks()
          }}
        />
        <div className="row spread">
          <span className="muted">Ctrl+Enter to add · playlists get expanded</span>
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

      {/* ---- pending list ---- */}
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

      {/* ---- queue ---- */}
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

      {/* ---- library ---- */}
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
            <span>{f.type === 'audio' ? '🎵' : '🎬'}</span>
            <span className="grow clip" title={f.name}>
              {f.name}
            </span>
            <span className="muted">{fmtSize(f.size)}</span>
            <button className="ghost small" onClick={() => setPlaying(f)}>
              Play
            </button>
            <a href={fileUrl(f.name, true)}>
              <button className="ghost small">Save</button>
            </a>
            <button className="ghost small" onClick={() => remove(f)}>
              Delete
            </button>
          </div>
        ))}
      </section>
    </main>
  )
}
