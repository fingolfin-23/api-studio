export const api = 'http://127.0.0.1:8000'
export const methods = ['GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'HEAD', 'OPTIONS']
export const row = () => ({ key: '', value: '', on: true })
export type Pair = ReturnType<typeof row>
export function draft(name = 'Untitled request', path = '', method = 'GET', body = '') {
  return {
    name,
    group: path ? 'Examples' : 'My collection',
    method,
    body,
    url: path ? 'https://jsonplaceholder.typicode.com/' + path : '',
    params: [row()],
    headers: [row()],
    status: '',
    limit: '',
    path: '',
    expected: '',
  }
}
export type Draft = ReturnType<typeof draft>
export interface Run {
  id: number
  method: string
  endpoint: string
  time: string
  status: number
  size: number
  ms: number
}
export interface Result {
  status: number
  size: number
  ms: number
  body: string
  headers: string[][]
  checks: Record<string, boolean>
  error?: string
}
export interface Stats {
  total: number
  average: number
  median: number
  success: number
  failure: number
  codes: Record<string, number>
  slow: Run[]
  trend: Run[]
}

export function parseCollection(text: string): Draft[] {
  const list = JSON.parse(text)
  if (!Array.isArray(list) || list.length > 500) throw Error('Invalid collection')
  return list.map((item) => {
    const d = draft()
    for (const k of Object.keys(d) as (keyof Draft)[]) {
      const v = item[k]
      if (k === 'params' || k === 'headers') {
        if (!Array.isArray(v) || v.length > 101) throw Error('Invalid rows')
        d[k] = v.map(({ key, value, on }) => {
          if (typeof key !== 'string' || typeof value !== 'string' || typeof on !== 'boolean')
            throw Error('Invalid row')
          return { key, value, on }
        })
        if (!d[k].length) d[k].push(row())
      } else {
        if (typeof v !== 'string') throw Error('Invalid field')
        d[k] = v
      }
    }
    if (!methods.includes(d.method) || !d.group.trim() || !d.name.trim()) throw Error('Invalid request')
    return d
  })
}
export function pairs(rows: Pair[]): [string, string][] {
  return rows.filter((r) => r.on && r.key).map((r) => [r.key, r.value])
}
export function payload(d: Draft) {
  const query = new URLSearchParams(pairs(d.params)).toString()
  return {
    method: d.method,
    url: d.url.trim() + (query ? (d.url.includes('?') ? '&' : '?') + query : ''),
    body: d.body,
    headers: pairs(d.headers),
    status: d.status || null,
    limit: d.limit || null,
    path: d.path,
    expected: d.expected,
  }
}
export async function call<T>(path: string, data?: unknown): Promise<T> {
  let response
  try {
    response = await fetch(
      api + path,
      data
        ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) }
        : {},
    )
  } catch {
    throw Error('Cannot reach API Studio. Check that the backend is running.')
  }
  if (!response.ok) {
    const info = await response.json().catch(() => ({}))
    throw Error(
      typeof info.detail === 'string'
        ? info.detail
        : response.status === 413
          ? 'Request exceeds 1 MiB'
          : 'Check request fields (HTTP ' + response.status + ')',
    )
  }
  return response.json()
}
export function download(text: string, name: string) {
  const link = document.createElement('a')
  link.href = URL.createObjectURL(new Blob([text], { type: 'application/octet-stream' }))
  link.download = name
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 1000)
}
