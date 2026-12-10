import axios from 'axios'

/** Dev: same-origin `/api` via Vite proxy. Prod: same host, backend :8000. */
export const API_BASE = import.meta.env.DEV
  ? ''
  : `${window.location.protocol}//${window.location.hostname}:8000`

export const api = axios.create({
  baseURL: API_BASE,
})
