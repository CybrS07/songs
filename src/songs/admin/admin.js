const base = location.pathname.replace(/\/$/, '')
const root = document.getElementById('root')
const el = (tag, props = {}, ...kids) => {
  const e = Object.assign(document.createElement(tag), props)
  e.append(...kids)
  return e
}
const call = async (path, body) => {
  const r = await fetch(base + path, body === undefined ? {} : {
    method: 'POST', headers: { 'X-Requested-With': 'app', 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  })
  const d = await r.json().catch(() => ({}))
  if (!r.ok) throw new Error(d.error || 'Signed out. Reload and sign in again.')
  return d
}
let data, meta
const msg = el('p', { role: 'status' })

// One generic editor covers every setting, so new settings need no admin code.
function field(obj, key) {
  const v = obj[key]
  if (Array.isArray(v)) {
    const box = el('fieldset', {}, el('legend', { textContent: key }))
    v.forEach((_, i) => {
      const move = (d) => { [v[i], v[i + d]] = [v[i + d], v[i]]; draw() }
      box.append(field(v, i),
        el('button', { type: 'button', textContent: 'Up', disabled: !i, onclick: () => move(-1) }),
        el('button', { type: 'button', textContent: 'Remove', onclick: () => { v.splice(i, 1); draw() } }))
    })
    if (v.length < meta.limits[key])
      box.append(el('button', { type: 'button', textContent: 'Add', onclick: () => { v.push({ ...meta.templates[key] }); draw() } }))
    return box
  }
  if (typeof v === 'object')
    return el('fieldset', {}, el('legend', { textContent: key }), ...Object.keys(v).map((k) => field(v, k)))
  const name = String(key).replaceAll('_', ' ')
  if (meta.choices[key]?.length) {
    const pick = el('select', {}, ...meta.choices[key].map((c) => el('option', { textContent: c })))
    pick.value = v
    pick.onchange = () => { obj[key] = pick.value }
    return el('label', {}, `${name} `, pick)
  }
  const bool = typeof v === 'boolean'
  const input = el('input', { type: bool ? 'checkbox' : String(v).startsWith('#') ? 'color' : 'text' })
  input[bool ? 'checked' : 'value'] = v
  input.oninput = () => { obj[key] = bool ? input.checked : input.value }
  return el('label', {}, `${name} `, input)
}
function draw() {
  const form = el('form', {}, ...Object.keys(data).map((k) => field(data, k)),
    el('button', { textContent: 'Save changes' }),
    el('button', { type: 'button', textContent: 'Sign out', onclick: () => call('/logout', {}).then(() => location.reload()) }))
  form.onsubmit = (e) => {
    e.preventDefault()
    call('/config', data).then((d) => { data = d.config; draw(); msg.textContent = 'Saved. The live site updates after it redeploys (a few minutes).' })
      .catch((x) => { msg.textContent = x.message })
  }
  root.replaceChildren(el('h1', { textContent: 'Site settings' }), msg, form)
}
async function open() {
  meta = await call('/config'); data = meta.config; draw()
}
open().catch(() => {
  const user = el('input', { autocomplete: 'username', required: true })
  const password = el('input', { type: 'password', autocomplete: 'current-password', required: true })
  const form = el('form', {}, el('label', {}, 'Username', user), el('label', {}, 'Password', password), el('button', { textContent: 'Sign in' }))
  form.onsubmit = (e) => {
    e.preventDefault()
    call('/login', { user: user.value, password: password.value }).then(open).catch((x) => { msg.textContent = x.message })
  }
  root.replaceChildren(form, msg)
})
