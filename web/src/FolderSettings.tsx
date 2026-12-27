import { useEffect, useState } from 'react'
import { api } from './api'

/** Lets the user pick where on their PC downloads are saved. */
export default function FolderSettings({ onChange }: { onChange: () => void }) {
  const [saved, setSaved] = useState('')
  const [draft, setDraft] = useState('')
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState<{ text: string; error?: boolean } | null>(null)

  useEffect(() => {
    api.settings().then((s) => {
      setSaved(s.download_dir)
      setDraft(s.download_dir)
    }).catch(() => {})
  }, [])

  function applied(dir: string, text: string) {
    setSaved(dir)
    setDraft(dir)
    setMsg({ text })
    onChange()
  }

  async function save() {
    setBusy(true)
    try {
      const s = await api.saveSettings(draft)
      applied(s.download_dir, 'Saved.')
    } catch (e) {
      setMsg({ text: (e as Error).message, error: true })
    }
    setBusy(false)
  }

  async function browse() {
    setBusy(true)
    setMsg({ text: 'A folder picker opened on your PC (check the taskbar if you don’t see it)…' })
    try {
      const s = await api.browseFolder()
      if (s.cancelled) setMsg(null)
      else applied(s.download_dir, 'Saved.')
    } catch (e) {
      setMsg({ text: (e as Error).message, error: true })
    }
    setBusy(false)
  }

  return (
    <section className="card">
      <div className="label">Save downloads to</div>
      <div className="row">
        <input
          className="grow mono"
          value={draft}
          spellCheck={false}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => e.key === 'Enter' && draft !== saved && save()}
        />
        <button className="ghost" onClick={browse} disabled={busy}>
          Browse…
        </button>
        {draft !== saved ? (
          <button onClick={save} disabled={busy || !draft.trim()}>
            Save
          </button>
        ) : (
          <button className="ghost" onClick={() => api.openFolder()}>
            Open folder
          </button>
        )}
      </div>
      {msg && <div className={msg.error ? 'error' : 'muted note'}>{msg.text}</div>}
    </section>
  )
}
