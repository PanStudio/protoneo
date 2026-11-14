// What setup still asks of you, for Home's headline and first lane: the same
// steps the setup strip shows, read only once system, sources and runs are in,
// so Home never says "nothing waits" while a step does. The steps need the
// readiness summary (health, sign-ins, the lineup's seats), not the catalog.
import { computed, onMounted } from 'vue'
import { guideFor } from '../setup/guide'
import { deriveSetupSteps, readCompletedSteps, setupNeedsChecklist, sourceTally } from '../setup/setup'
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

  const systemKnown = computed(() => settled(system.status) || settled(system.summaryStatus))
  const systemRead = computed(() => system.status === 'ready' || system.summaryStatus === 'ready')
  const known = computed(() => systemKnown.value && settled(sources.status) && settled(runs.status))
  const steps = computed(() =>
    deriveSetupSteps({
      health: system.health,
      lineup: system.lineup,
      subscriptions: system.subscriptions,
      catalogCount: system.catalog.length,
      ...sourceTally(sources.items),
      runCount: runs.items.length,
      completedSteps: completed,
      apps,
    }),
  )
  const open = computed(() => known.value && systemRead.value && setupNeedsChecklist(steps.value))
  const next = computed(() => (open.value ? (steps.value.find((s) => s.state !== 'done') ?? null) : null))
  const left = computed(() => steps.value.filter((s) => s.state !== 'done').length)
  const firstRun = computed(() => runs.items.length === 0)
  const guide = computed(() => (next.value ? guideFor(next.value, system.health?.gateway) : null))

  onMounted(() => {
    void system.loadSummary()
    if (sources.status === 'idle') void sources.load()
    if (runs.status === 'idle') void runs.load({})
  })

  return { known, steps, next, left, firstRun, guide }
}
