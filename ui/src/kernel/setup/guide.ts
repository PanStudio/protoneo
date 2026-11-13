// What each setup step means for someone who has never run ProtoNeo: the step
// as an instruction, why it matters in plain words, and who does it. Kept
// apart from setup.ts, which derives state, so the words can change freely.
import type { GatewayHealth } from '../settings/adapters'
import { gatewayFix } from '../settings/gateway'
import type { SetupStep, SetupStepId } from './setup'

export interface StepGuide {
  /** The step as something to do. */
  instruction: string
  /** Why, for a first-timer. */
  why: string
  /** Whether the machines can finish the step by themselves once you point them. */
  checked: boolean
}

export const STEP_GUIDE: Readonly<Record<SetupStepId, StepGuide>> = {
  models: {
    instruction: 'Connect a model',
    why: 'ProtoNeo thinks with models you choose. A model gateway on this machine or your network keeps your documents at home; a cloud subscription sends what a seat reads to its provider. Either is enough to begin.',
    checked: true,
  },
  seats: {
    instruction: 'Seat the models',
    why: 'A lineup file says which model sits in which seat: the panel that weighs the work, the writers that draft, the readers that pull out figures. The server reads it when it starts.',
    checked: true,
  },
  program: {
    instruction: 'Choose a program',
    why: 'A program is the brief for a run: what to weigh, on which scale, and how the seats talk to each other. Start from a built-in one; you can change it later.',
    checked: false,
  },
  documents: {
    instruction: 'Add your first document',
    why: 'Sources are what the seats read and quote. Add a PDF, Markdown, text or LaTeX file; it is cut into quotable spans here on this machine.',
    checked: false,
  },
}

/**
 * The guide for a step as it stands now: a chosen lineup whose gateway fails
 * needs the gateway fixed, not a new lineup, and one whose seats wait on a
 * sign-in needs the sign-in.
 */
export function guideFor(step: Pick<SetupStep, 'id' | 'state' | 'fix'>, gateway: GatewayHealth | null | undefined): StepGuide {
  const fix = step.id === 'seats' && step.state === 'attention' ? ((gateway ? gatewayFix(gateway) : null) ?? step.fix) : null
  return fix ? { instruction: fix.title, why: fix.why, checked: true } : STEP_GUIDE[step.id]
}

/**
 * Whether the lead's fix happens outside the app, at the gateway, so its one
 * action is to check again. A seat waiting on a sign-in keeps its own action.
 */
export function fixedOutside(step: Pick<SetupStep, 'id' | 'state'>, gateway: GatewayHealth | null | undefined): boolean {
  return step.id === 'seats' && step.state === 'attention' && !!gateway && !!gatewayFix(gateway)
}
