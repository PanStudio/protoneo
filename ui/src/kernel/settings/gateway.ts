// The model gateway in plain words, shared by setup and settings: its state as
// a label, where it is when the server names it, and what the server said
// turned into the one thing to do next. The server's own words stay available.
import type { GatewayHealth, Lineup, Where } from './adapters'

export const GATEWAY_LABEL: Readonly<Record<GatewayHealth['state'], string>> = {
  ok: 'Answers',
  degraded: 'Degraded',
  unreachable: 'Not answering',
  unset: 'Not set up',
  unknown: 'Not checked yet',
}

const LOOPBACK = /^(localhost|127(?:\.\d+){3}|\[?::1\]?)$/i
const PRIVATE = /^(10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.|169\.254\.)|\.(local|lan|home|internal)$/i

/** The address the server named in its detail, as host and port. */
export function gatewayAddress(detail: string | null): { url: string; host: string; label: string } | null {
  const url = detail?.match(/gateway at (\S+?)(?: is |:?\s|$)/)?.[1]
  if (!url) return null
  try {
    const u = new URL(url)
    return { url, host: u.hostname, label: u.port ? `${u.hostname}:${u.port}` : u.hostname }
  } catch {
    return null
  }
}

/** Where the gateway is, when its address is known. */
export function gatewayWhere(g: GatewayHealth): Where | null {
  const addr = gatewayAddress(g.detail)
  if (!addr) return null
  if (LOOPBACK.test(addr.host)) return 'machine'
  return PRIVATE.test(addr.host) ? 'network' : 'cloud'
}

type Trouble = 'refused' | 'lineup' | 'down'

/** What kept the gateway from answering, read from what the server said. */
export function gatewayTrouble(detail: string | null): Trouble {
  const d = detail ?? ''
  if (/\b(401|403)\b|unauthori[sz]ed|forbidden/i.test(d)) return 'refused'
  if (!/gateway at /.test(d) && /lineup/i.test(d)) return 'lineup'
  return 'down'
}

const troubleOf = (g: GatewayHealth): Trouble => gatewayTrouble(g.detail)

/** The gateway's state as one plain sentence: what it means for the seats. */
export function gatewaySays(g: GatewayHealth, lineup: Lineup | null): string {
  const at = gatewayAddress(g.detail)
  const where = at ? ` at ${at.label}` : ''
  switch (g.state) {
    case 'ok':
      return lineup ? `Routes every seat to its model, for the ${lineup.name} lineup.` : 'Answers. Seats use it once a lineup is in use.'
    case 'degraded':
      return 'It answers, but some routes fail. Seats on those routes stop.'
    case 'unset':
      return 'None yet. A lineup names one, or start the server with --provider-url and the address of a model server.'
    case 'unreachable': {
      const t = troubleOf(g)
      if (t === 'lineup') return 'The server could not read its lineup file, so no seat has a model.'
      const cloud = lineup?.roles.filter((r) => r.locality === 'cloud').length ?? 0
      const home = (lineup?.roles.length ?? 0) - cloud
      const stops = cloud
        ? `so the ${home} ${home === 1 ? 'seat' : 'seats'} on your own machines cannot reach ${home === 1 ? 'its model' : 'their models'}. Cloud seats still run.`
        : 'so no seat can reach its model.'
      return t === 'refused' ? `The gateway${where} refused the server's key, ${stops}` : `The gateway${where} does not answer, ${stops}`
    }
    default:
      return 'Not checked yet.'
  }
}

/** When the gateway stops the work: the one thing to do about it, as a title and why. */
export function gatewayFix(g: GatewayHealth): { title: string; why: string } | null {
  if (g.state !== 'unreachable') return null
  const at = gatewayAddress(g.detail)
  const where = at ? ` at ${at.label}` : ''
  switch (troubleOf(g)) {
    case 'refused':
      return {
        title: 'Give the server the gateway key',
        why: `The gateway${where} answers but refused the server's key. Restart the server with the key the gateway expects, then check again.`,
      }
    case 'lineup':
      return {
        title: 'Fix the lineup file',
        why: 'The server could not read the lineup it was started with. Fix the file or start with another one, then check again.',
      }
    default:
      return {
        title: 'Start the model gateway',
        why: `Every seat reaches its model through the gateway${where}, and it does not answer. Start it, or check the address, then check again.`,
      }
  }
}
