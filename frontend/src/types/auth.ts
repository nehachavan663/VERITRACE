export interface AuthUser {
  id: string
  email: string | null
  is_guest: boolean
  created_at: string
  updated_at: string
}

export interface AuthResponse {
  access_token: string
  token_type: 'bearer'
  expires_in: number
  user: AuthUser
}

export interface AuthCredentials {
  email: string
  password: string
}

export interface ApiErrorDetail {
  field: string
  message: string
  type?: string
}
