<script setup lang="ts">
// Settings › Readiness: one row per dependency with its state, last check,
// measured latency and a "Check again" action.
import { computed } from 'vue'
import { useSettingsStore } from '../stores/settings'
import { useSystemStore } from '../stores/system'
import PButton from '../ui/PButton.vue'
import PStatus from '../ui/PStatus.vue'
import { formatWhen } from '../ui/status'
import { modelName, nodesOf } from './adapters'

const system = useSystemStore()
const settings = useSettingsStore()

const checking = computed(() => system.status === 'loading' || system.discovering)

interface DependencyRow {
  id: string
  name: string
  detail: string
  status: string
  statusLabel: string
  latencyMs: number | null
}

const rows = computed<DependencyRow[]>(() => {
  const out: DependencyRow[] = []
  const g = system.health?.gateway ?? { state: 'unknown' as const, detail: null }
  const gwStatus = g.state === 'ok' ? 'ready' : g.state === 'degraded' ? 'paused' : g.state === 'unreachable' ? 'failed' : 'pending'
  const gwLabel =
    g.state === 'ok'
      ? 'Reachable'
      : g.state === 'degraded'
        ? 'Degraded'
        : g.state === 'unreachable'
          ? 'Not reachable'
          : 'Answered discovery'
  out.push({
    id: 'gateway',
    name: 'Model gateway',
    detail: g.detail ?? (system.lineup ? `Serving lineup ${system.lineup.name}` : 'No active lineup'),
    status: gwStatus,
    statusLabel: gwLabel,
    latencyMs: system.latencies.health,
  })

  for (const n of nodesOf(system.lineup)) {
    const summary = n.models.map((m) => `${modelName(m.route)} (${m.roles.length} ${m.roles.length === 1 ? 'role' : 'roles'})`).join(', ')
    out.push({
      id: `node:${n.node}`,
      name: `Node · ${n.node}`,
      detail: summary,
      status: g.state === 'unreachable' ? 'failed' : 'ready',
      statusLabel: g.state === 'unreachable' ? 'Stopped: gateway offline' : 'Ready',
      latencyMs: system.latencies.models,
    })
  }

  const activeSubs = system.subscriptions.filter((s) => !s.legacy)
  const signedIn = activeSubs.filter((s) => s.loggedIn)
  out.push({
    id: 'subscriptions',
    name: 'Subscriptions',
    detail: signedIn.length ? signedIn.map((s) => s.name).join(', ') : 'None signed in (optional)',
    status: signedIn.length ? 'ready' : 'pending',
    statusLabel: signedIn.length ? `${signedIn.length} signed in` : 'Not signed in',
    latencyMs: system.latencies.providers,
  })

  const enabledEps = system.endpoints.filter((e) => e.enabled)
  out.push({
    id: 'endpoints',
    name: 'Model servers',
    detail: enabledEps.length
      ? `${enabledEps.length} enabled · ${system.catalog.length} models in catalog`
      : `${system.catalog.length} models in catalog`,
    status: enabledEps.length || system.catalog.length ? 'ready' : 'pending',
    statusLabel: enabledEps.length ? 'Probed' : 'Idle',
    latencyMs: system.latencies.providers,
  })

  const visionRoute = system.lineup?.roles.find((r) => r.role === 'vision')?.route ?? null
  out.push({
    id: 'vision',
    name: 'Figure reading',
    detail: visionRoute ? `Vision model ${modelName(visionRoute)}` : 'No vision role in lineup; figures keep placeholders',
    status: visionRoute ? 'ready' : 'pending',
    statusLabel: visionRoute ? 'Ready' : 'Not configured',
    latencyMs: system.latencies.models,
  })

  return out
})

const lastChecked = computed(() => {
  if (!system.checkedAt) return 'Not checked'
  const d = new Date(system.checkedAt)
  if (Number.isNaN(d.getTime())) return formatWhen(system.checkedAt)
  return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false })
})

async function checkAgain(): Promise<void> {
  await Promise.all([system.load(), settings.load()])
}
</script>

<template>
  <section class="readiness" aria-labelledby="readiness-h">
    <div class="head pn-section-rule">
      <div>
        <h2 id="readiness-h">Readiness</h2>
        <p class="pn-muted sub">Live dependency checks for model routing, nodes, subscriptions and document reading.</p>
      </div>
      <RouterLink to="/setup" class="setup-link">Open setup guide</RouterLink>
    </div>

    <table class="pn-table pn-table--stack">
      <thead>
        <tr>
          <th scope="col">Dependency</th>
          <th scope="col">State</th>
          <th scope="col" class="r">Last check</th>
          <th scope="col" class="r">Latency</th>
          <th scope="col" class="r"><span class="pn-sr-only">Action</span></th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in rows" :key="row.id">
          <td data-label="Dependency">
            <b class="dep-name">{{ row.name }}</b>
            <span class="dep-detail pn-muted">{{ row.detail }}</span>
          </td>
          <td data-label="State">
            <PStatus :status="row.status" :label="row.statusLabel" />
          </td>
          <td data-label="Last check" class="r pn-mono pn-faint">{{ lastChecked }}</td>
          <td data-label="Latency" class="r pn-mono pn-faint">
            {{ row.latencyMs !== null ? `${row.latencyMs} ms` : '–' }}
          </td>
          <td class="r act">
            <PButton size="sm" variant="secondary" :loading="checking" @click="checkAgain">Check again</PButton>
          </td>
        </tr>
      </tbody>
    </table>
  </section>
</template>

<style scoped>
.readiness {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-4);
}

.head {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--pn-space-3);
}

h2 {
  font-size: var(--pn-text-lg);
}

.sub {
  margin-top: var(--pn-space-1);
  font-size: var(--pn-text-sm);
}

.setup-link {
  font-size: var(--pn-text-sm);
}

.dep-name {
  display: block;
  font-weight: 600;
}

.dep-detail {
  display: block;
  margin-top: 2px;
  font-size: var(--pn-text-xs);
  overflow-wrap: anywhere;
}

.r {
  text-align: right;
  white-space: nowrap;
}

@media (max-width: 600px) {
  .r {
    text-align: left;
  }

  .act {
    margin-top: var(--pn-space-1);
  }
}
</style>
