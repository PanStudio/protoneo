// Pure state derivation and persistence for first-run setup (/setup) and the
// embeddable SetupChecklist card. Contains zero domain vocabulary (rule 2).
import { groupLineupRoles, modelName, seatDiversityNotice, signInsWanted, type Lineup, type Subscription, type SystemHealth } from '../settings/adapters'
import type { AppRegistry } from '../shell/registry'

export type SetupStepId = 'models' | 'seats' | 'program' | 'documents'
export type SetupStepState = 'done' | 'attention' | 'pending'

export interface SetupStep {
  id: SetupStepId
  number: number
  title: string
  state: SetupStepState
  summary: string
  detail: string | null
  actionLabel: string
  actionTo: string
  secondaryLabel?: string
  secondaryTo?: string
  /** What the step needs from you when it is not the usual thing, as a title and why. */
  fix?: { title: string; why: string }
}

export interface SetupInputs {
  health: SystemHealth | null
  lineup: Lineup | null
  subscriptions: readonly Subscription[]
  catalogCount: number
  /** Sources parsed into spans; one that failed to parse cannot be cited. */
  sourceCount: number
  /** Sources that could not be parsed, said beside the count. */
  sourceFailed?: number
  runCount: number
  completedSteps: ReadonlySet<SetupStepId>
  apps: AppRegistry
}

const VISITED_KEY = 'protoneo.setup.visited'
const DONE_KEY = 'protoneo.setup.done'

export function hasVisitedSetup(storage: Pick<Storage, 'getItem'> | null = safeStorage()): boolean {
  try {
    return storage?.getItem(VISITED_KEY) === '1'
  } catch {
    return false
  }
}

export function markSetupVisited(storage: Pick<Storage, 'setItem'> | null = safeStorage()): void {
  try {
    storage?.setItem(VISITED_KEY, '1')
  } catch {
    // Private browsing or disabled storage; session continues without persistence.
  }
}

export function readCompletedSteps(storage: Pick<Storage, 'getItem'> | null = safeStorage()): Set<SetupStepId> {
  try {
    const raw = storage?.getItem(DONE_KEY)
    if (!raw) return new Set()
    const parsed = JSON.parse(raw)
    if (!Array.isArray(parsed)) return new Set()
    return new Set(parsed.filter((x): x is SetupStepId => x === 'models' || x === 'seats' || x === 'program' || x === 'documents'))
  } catch {
    return new Set()
  }
}

export function writeCompletedSteps(steps: ReadonlySet<SetupStepId>, storage: Pick<Storage, 'setItem'> | null = safeStorage()): void {
  try {
    storage?.setItem(DONE_KEY, JSON.stringify([...steps]))
  } catch {
    // Ignore unavailable storage.
  }
}

function safeStorage(): Storage | null {
  try {
    return typeof window !== 'undefined' ? window.localStorage : null
  } catch {
    return null
  }
}

/** True only when readiness shows no active lineup, no working gateway, no signed-in subscription and no discovered models. */
export function isNothingConfigured(state: {
  health: SystemHealth | null
  lineup: Lineup | null
  subscriptions: readonly Subscription[]
  catalogCount: number
}): boolean {
  const gatewayOk = state.health?.gateway.state === 'ok'
  const signedIn = state.subscriptions.some((s) => s.loggedIn && !s.legacy)
  return !gatewayOk && !state.lineup && !signedIn && state.catalogCount === 0
}

/** Discovers program and document routes from the injected app registry without importing any app module. */
export function discoverAppRoutes(apps: AppRegistry): {
  programsTo: string | null
  programImportTo: string | null
  documentsTo: string
} {
  let programsTo: string | null = null
  let programImportTo: string | null = null
  let appDocsTo: string | null = null

  for (const app of apps) {
    for (const r of app.routes) {
      if (!programsTo && r.path.endsWith('/programs')) programsTo = r.path
      if (!programImportTo && r.path.endsWith('/programs/import')) programImportTo = r.path
      if (!appDocsTo && r.path.endsWith('/new')) appDocsTo = r.path
    }
    if (!appDocsTo && app.routes[0]?.path) appDocsTo = app.routes[0].path
  }

  return {
    programsTo,
    programImportTo,
    documentsTo: appDocsTo ?? '/sources',
  }
}

function contextRangeText(lineup: Lineup | null): string | null {
  const windows = (lineup?.roles ?? []).map((r) => r.contextWindow).filter((w): w is number => w !== null && w > 0)
  if (!windows.length) return null
  const minK = Math.round(Math.min(...windows) / 1024)
  const maxK = Math.round(Math.max(...windows) / 1024)
  return minK === maxK ? `${minK}K context` : `${minK}K to ${maxK}K context`
}

export function deriveSetupSteps(input: SetupInputs): SetupStep[] {
  const routes = discoverAppRoutes(input.apps)
  const gwState = input.health?.gateway.state ?? 'unknown'
  const signedSubs = input.subscriptions.filter((s) => s.loggedIn && !s.legacy)
  const modelsReady = gwState === 'ok' || signedSubs.length > 0
  const ctxText = contextRangeText(input.lineup)

  const cloudNames = signedSubs.map((s) => s.name.replace(/\s+subscription$/i, ''))
  const gatewayPart: Partial<Record<typeof gwState, string>> = {
    ok: 'Gateway answers',
    degraded: 'Gateway degraded',
    unreachable: 'Gateway not answering',
    unset: 'No gateway yet',
  }
  const modelsStep: SetupStep = {
    id: 'models',
    number: 1,
    title: 'Models',
    state: modelsReady ? 'done' : gwState === 'unreachable' || gwState === 'degraded' ? 'attention' : 'pending',
    summary: [
      gatewayPart[gwState] ?? null,
      cloudNames.length ? `Cloud: ${cloudNames.join(', ')} signed in` : null,
      modelsReady ? ctxText : null,
    ]
      .filter(Boolean)
      .join(' · ') || 'Connect a model gateway or sign in to a cloud subscription.',
    detail:
      cloudNames.length && gwState !== 'ok'
        ? 'Cloud models read what a seat sends them on their provider’s servers. To keep documents on your own machines, add a gateway: a lineup names one.'
        : 'Every reply is checked against the model you chose; a reply from any other model is rejected.',
    actionLabel: modelsReady ? 'Inspect readiness' : 'Configure models',
    actionTo: '/settings',
    secondaryLabel: 'Subscriptions',
    secondaryTo: '/settings/subscriptions',
  }

  const groups = input.lineup ? groupLineupRoles(input.lineup.roles) : []
  const seats = groups.find((g) => g.id === 'seats')?.roles ?? []
  const writers = groups.find((g) => g.id === 'writers')?.roles ?? []
  const reading = groups.find((g) => g.id === 'reading')?.roles ?? []
  // Cloud seats run on their subscription; only the others need the gateway to answer.
  const gatewaySeats = (input.lineup?.roles ?? []).filter((r) => r.locality !== 'cloud').length
  const gatewayStops = gwState === 'unreachable' && gatewaySeats > 0
  // Seats on a cloud sign-in nobody holds fail their turns, and a panel short of its quorum stops.
  const [signIn] = signInsWanted((input.lineup?.roles ?? []).map((r) => r.route), input.subscriptions)
  const signInFix = !gatewayStops && signIn
    ? {
        title: `Sign in to ${signIn.name}`,
        why: `${signIn.seats} ${signIn.seats === 1 ? 'seat runs' : 'seats run'} on its models. Without the sign-in ${signIn.seats === 1 ? 'that seat fails' : 'they fail'}, and a panel short of seats stops.`,
      }
    : undefined
  const seatsReady = !!input.lineup && input.lineup.roles.length > 0 && !gatewayStops && !signIn
  const diversity = seatDiversityNotice(seats)

  const seatsStep: SetupStep = {
    id: 'seats',
    number: 2,
    title: 'Seats',
    state: seatsReady ? 'done' : input.lineup ? 'attention' : 'pending',
    summary: input.lineup
      ? `${input.lineup.name}: ${seats.length} panel ${seats.length === 1 ? 'seat' : 'seats'}, ${writers.length} ${writers.length === 1 ? 'writer' : 'writers'}, ${reading.length} reading` +
        (gatewayStops ? `. ${gatewaySeats} ${gatewaySeats === 1 ? 'seat needs' : 'seats need'} the gateway, and it does not answer.` : '') +
        (signInFix && signIn ? `. ${signIn.seats} ${signIn.seats === 1 ? 'seat waits' : 'seats wait'} on your ${signIn.name} sign-in.` : '')
      : 'No lineup in use yet.',
    detail: input.lineup
      ? (diversity ?? (seats.length ? `Panel models: ${[...new Set(seats.map((s) => modelName(s.route)))].join(', ')}.` : null))
      : 'The server reads a lineup file from your data folder when it starts.',
    actionLabel: seatsReady ? 'Inspect seats' : signInFix ? 'Open subscriptions' : input.lineup ? 'Open models' : 'Put a lineup in use',
    actionTo: signInFix ? '/settings/subscriptions' : '/settings/models',
    fix: signInFix,
  }

  const programDone = input.completedSteps.has('program') || input.runCount > 0
  const programStep: SetupStep = {
    id: 'program',
    number: 3,
    title: 'First program',
    state: programDone ? 'done' : 'pending',
    summary: programDone
      ? input.runCount > 0
        ? `${input.runCount} ${input.runCount === 1 ? 'run' : 'runs'} recorded under a program`
        : 'Program step marked complete'
      : 'Pick a built-in program template or import criteria and a form.',
    detail: 'A program defines the criteria, scales, seat roles and protocol for each run.',
    actionLabel: 'Choose a program',
    actionTo: routes.programsTo ?? '/',
    secondaryLabel: routes.programImportTo ? 'Import a form' : undefined,
    secondaryTo: routes.programImportTo ?? undefined,
  }

  const docsDone = input.completedSteps.has('documents') || input.sourceCount > 0
  const failed = input.sourceFailed ?? 0
  const docs = (n: number) => `${n} ${n === 1 ? 'document' : 'documents'}`
  const docsStep: SetupStep = {
    id: 'documents',
    number: 4,
    title: 'Add documents',
    state: docsDone ? 'done' : 'pending',
    summary:
      input.sourceCount > 0
        ? `${docs(input.sourceCount)} parsed into citable spans${failed ? `; ${failed} could not be read` : ''}`
        : docsDone
          ? 'Document step marked complete'
          : failed
            ? `${docs(failed)} could not be read. Upload a PDF, Markdown, text or LaTeX source to parse into spans.`
            : 'Upload a PDF, Markdown, text or LaTeX source to parse into spans.',
    detail: 'Files are kept in your data folder and cut into spans on this machine.',
    actionLabel: 'Add documents',
    actionTo: routes.documentsTo,
    secondaryLabel: routes.documentsTo !== '/sources' ? 'Open sources' : undefined,
    secondaryTo: routes.documentsTo !== '/sources' ? '/sources' : undefined,
  }

  return [modelsStep, seatsStep, programStep, docsStep]
}

/** The sources setup counts: parsed ones, and apart from them the ones that failed. */
export function sourceTally(items: readonly { status: string }[]): Pick<SetupInputs, 'sourceCount' | 'sourceFailed'> {
  return {
    sourceCount: items.filter((s) => s.status === 'ready').length,
    sourceFailed: items.filter((s) => s.status === 'failed').length,
  }
}

/** True when any foundational check (models or seats) has regressed or setup is still incomplete. */
export function setupNeedsChecklist(steps: readonly SetupStep[]): boolean {
  return steps.some((s) => s.state !== 'done')
}
