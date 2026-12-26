const AUTH_TOKEN_STORAGE_KEY = 'veritrace.auth.token'

function getSessionStorage(): Storage | null {
  try {
    return window.sessionStorage
  } catch {
    return null
  }
}

export function readStoredToken(): string | null {
  const storage = getSessionStorage()
  const token = storage?.getItem(AUTH_TOKEN_STORAGE_KEY)?.trim()
  return token ? token : null
}

export function storeToken(token: string): void {
  getSessionStorage()?.setItem(AUTH_TOKEN_STORAGE_KEY, token)
}

export function clearStoredToken(): void {
  getSessionStorage()?.removeItem(AUTH_TOKEN_STORAGE_KEY)
}
