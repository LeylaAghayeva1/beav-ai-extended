const BASE = '/api/v1'
const TOKEN_KEY = 'beav_token'

export function getToken() {
  try { return localStorage.getItem(TOKEN_KEY) } catch { return null }
}
export function setToken(token) {
  try { token ? localStorage.setItem(TOKEN_KEY, token) : localStorage.removeItem(TOKEN_KEY) } catch { /* private mode */ }
}

export class ApiError extends Error {
  constructor(status, error) {
    super(error?.message || 'Something went wrong.')
    this.status = status
    this.code = error?.code
    this.details = error?.details || []
  }
}

async function request(method, path, body, { raw = false } = {}) {
  const headers = {}
  const token = getToken()
  if (token) headers.Authorization = `Bearer ${token}`
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  let res
  try {
    res = await fetch(BASE + path, { method, headers, body: body !== undefined ? JSON.stringify(body) : undefined })
  } catch {
    throw new ApiError(0, { message: 'Cannot reach the server. Is the backend running?' })
  }
  if (raw && res.ok) return res
  const json = await res.json().catch(() => ({}))
  if (!res.ok || json.success === false) {
    if (res.status === 401 && token) {
      setToken(null)
      window.dispatchEvent(new Event('beav:logout'))
    }
    throw new ApiError(res.status, json.error)
  }
  return json
}

export const api = {
  get: (p) => request('GET', p),
  post: (p, b) => request('POST', p, b ?? {}),
  put: (p, b) => request('PUT', p, b),
  patch: (p, b) => request('PATCH', p, b),
  del: (p) => request('DELETE', p),
  download: async (p, filename) => {
    const res = await request('GET', p, undefined, { raw: true })
    const url = URL.createObjectURL(await res.blob())
    const a = document.createElement('a')
    a.href = url
    a.download = filename
    a.click()
    URL.revokeObjectURL(url)
  },
}

export const fetchData = (path) => api.get(path).then((r) => r.data)