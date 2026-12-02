const API_PREFIX = (
  import.meta.env.VITE_API_BASE_URL || '/api'
).replace(/\/+$/, '')
const TOKEN_KEY = 'linkforge_access_token'

export function getToken(): string | null {
  return sessionStorage.getItem(TOKEN_KEY)
}

export function saveToken(token: string): void {
  sessionStorage.setItem(TOKEN_KEY, token)
}

export function clearToken(): void {
  sessionStorage.removeItem(TOKEN_KEY)
}

export async function apiRequest(
  path: string,
  options: RequestInit = {},
): Promise<Response> {
  const headers = new Headers(options.headers)
  const token = getToken()

  if (token) {
    headers.set('Authorization', `Bearer ${token}`)
  }

  return fetch(`${API_PREFIX}${path}`, {
    ...options,
    headers,
  })
}

export async function login(email: string, password: string) {
  const body = new URLSearchParams({
    username: email,
    password,
  })

  const response = await apiRequest('/auth/login', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/x-www-form-urlencoded',
    },
    body,
  })

  const data = await response.json()

  if (!response.ok) {
    throw new Error(data.detail || 'Unable to sign in.')
  }

  saveToken(data.access_token)
  return data
}

export async function register(email: string, password: string) {
  const response = await apiRequest('/auth/register', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({ email, password }),
  })

  const data = await response.json()

  if (!response.ok) {
    throw new Error(data.detail || 'Unable to create your account.')
  }

  return data
}
