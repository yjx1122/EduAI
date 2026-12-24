import http, { getData } from './http'

import type { AuthUser, LoginData } from '@/types'

export function login(username: string, password: string) {
  return getData<LoginData>(http.post('/auth/login', { username, password }))
}

export function fetchMe() {
  return getData<AuthUser>(http.get('/auth/me'))
}
