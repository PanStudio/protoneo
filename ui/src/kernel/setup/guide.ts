// What each setup step means for someone who has never run ProtoNeo: the step
// as an instruction, why it matters in plain words, and who does it. Kept
// apart from setup.ts, which derives state, so the words can change freely.
import type { SetupStepId } from './setup'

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
    why: 'ProtoNeo thinks with models you choose. Start the model gateway on this machine, or sign in to a cloud subscription; either one is enough to begin.',
    checked: true,
  },
  seats: {
    instruction: 'Seat the models',
    why: 'A lineup file says which model sits in which seat: the panel that weighs the work, the writers that draft, the readers that pull out figures. Point PROTONEO_LINEUP at one and restart the server.',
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

/** The guide for a step as it stands now: a chosen lineup whose gateway is down needs the gateway, not a new lineup. */
export function guideFor(id: SetupStepId, state: 'done' | 'attention' | 'pending', gatewayDown: boolean): StepGuide {
  if (id === 'seats' && state === 'attention' && gatewayDown) {
    return {
      instruction: 'Start the model gateway',
      why: 'Your lineup is chosen, but its seats reach their models through the gateway on this machine, and the gateway does not answer. Start it, then check again.',
      checked: true,
    }
  }
  return STEP_GUIDE[id]
}
