const DEFAULT_DESTINATION = '/workspace'
const AUTH_ROUTES = new Set(['/login', '/register'])

/** Read a safe post-authentication destination from router location state. */
export function postAuthDestination(state: unknown): string {
  if (typeof state !== 'object' || state === null || !('from' in state)) {
    return DEFAULT_DESTINATION
  }
  const from = state.from
  if (
    typeof from !== 'string' ||
    !from.startsWith('/') ||
    from.startsWith('//') ||
    AUTH_ROUTES.has(from.split('?')[0] ?? '')
  ) {
    return DEFAULT_DESTINATION
  }
  return from
}
