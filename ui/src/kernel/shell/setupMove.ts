// What setup still asks of you, for Home's headline and first lane: the same
// steps the setup strip shows, read only once system, sources and runs are in,
// so Home never says "nothing waits" while a step does.
import { computed, onMounted } from 'vue'
import { guideFor } from '../setup/guide'
import { deriveSetupSteps, readCompletedSteps, setupNeedsChecklist } from '../setup/setup'
import { useKernelServices } from '../services'
import { useRunsStore } from '../stores/runs'
import { useSourcesStore } from '../stores/sources'
import { useSystemStore } from '../stores/system'

const settled = (status: string) => status === 'ready' || status === 'error'

export function useSetupMove() {
  const { apps } = useKernelServices()
  const system = useSystemStore()
  const sources = useSourcesStore()
  const runs = useRunsStore()
  const completed = readCompletedSteps()

  const known = computed(() => settled(system.status) && settled(sources.status) && settled(runs.status))
  const steps = computed(() =>
    deriveSetupSteps({
      health: system.health,
      lineup: system.lineup,
      subscriptions: system.subscriptions,
      catalogCount: system.catalog.length,
      sourceCount: sources.items.length,
      runCount: runs.items.length,
      completedSteps: completed,
      apps,
    }),
  )
  const open = computed(() => known.value && system.status === 'ready' && setupNeedsChecklist(steps.value))
  const next = computed(() => (open.value ? (steps.value.find((s) => s.state !== 'done') ?? null) : null))
  const left = computed(() => steps.value.filter((s) => s.state !== 'done').length)
  const firstRun = computed(() => runs.items.length === 0)
  const guide = computed(() => (next.value ? guideFor(next.value.id, next.value.state, system.health?.gateway.state === 'unreachable') : null))

  onMounted(() => {
    if (system.status === 'idle') void system.load()
    if (sources.status === 'idle') void sources.load()
    if (runs.status === 'idle') void runs.load({})
  })

  return { known, steps, next, left, firstRun, guide }
}
