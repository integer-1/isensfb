import { useCallback, useEffect, useState } from 'react'

export async function request(path, options) {
  const response = await fetch(`/api${path}`, options)
  const body = await response.json().catch(() => null)
  if (!response.ok) {
    const detail = body?.detail
    throw new Error(typeof detail === 'string' ? detail : `요청 실패 (${response.status})`)
  }
  return body
}

export function sendJson(path, method, data) {
  return request(path, {
    method,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  })
}

/** Load a GET resource. A null path skips loading. Stale responses are ignored. */
export function useApi(path) {
  const [state, setState] = useState({ path: null, data: null, error: null })
  const [version, setVersion] = useState(0)

  useEffect(() => {
    if (path === null) return undefined
    let current = true
    request(path)
      .then((data) => current && setState({ path, data, error: null }))
      .catch((error) => current && setState({ path, data: null, error: error.message }))
    return () => { current = false }
  }, [path, version])

  const reload = useCallback(() => setVersion((v) => v + 1), [])
  const fresh = state.path === path
  return { data: fresh ? state.data : null, error: fresh ? state.error : null, reload }
}
