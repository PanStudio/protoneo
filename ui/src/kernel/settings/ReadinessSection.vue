<script setup lang="ts">
// Settings › Readiness: a status board. One verdict line, then a card per
// dependency with its state, what it serves, and the measured latency.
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

const verdict = computed(() => {
  const list = rows.value
  const bad = list.filter((r) => r.status === 'failed').length
  const soft = list.filter((r) => r.status === 'paused').length
  const ok = list.filter((r) => r.status === 'ready').length
  if (bad) return { tone: 'bad', title: `${bad} of ${list.length} dependencies stopped`, ok }
  if (soft) return { tone: 'warn', title: `${soft} of ${list.length} dependencies degraded`, ok }
  return { tone: 'ok', title: `${ok} of ${list.length} dependencies answer`, ok }
})
const slowest = computed(() => Math.max(1, ...rows.value.map((r) => r.latencyMs ?? 0)))

async function checkAgain(): Promise<void> {
  await Promise.all([system.load(), settings.load()])
}
</script>

<template>
  <section class="readiness" aria-labelledby="readiness-h">
    <header :class="['verdict', `is-${verdict.tone}`]">
      <span class="lamp" aria-hidden="true" />
      <div class="words">
        <h2 id="readiness-h">{{ verdict.title }}</h2>
        <p>Live checks of model routing, nodes, subscriptions and document reading. Last checked <span class="pn-mono">{{ lastChecked }}</span>.</p>
      </div>
      <RouterLink to="/setup" class="setup-link">Open setup guide</RouterLink>
    </header>

    <ul class="board">
      <li v-for="row in rows" :key="row.id" :class="['dep', 'pn-card', `is-${row.status}`]">
        <div class="dep-head">
          <b class="dep-name">{{ row.name }}</b>
          <PStatus :status="row.status" :label="row.statusLabel" />
        </div>
        <p class="dep-detail">{{ row.detail }}</p>
        <div class="dep-foot">
          <span class="lat" :title="row.latencyMs !== null ? `Answered in ${row.latencyMs} ms` : 'No latency measured'">
            <span class="lat-bar" aria-hidden="true"><span :style="{ width: `${row.latencyMs !== null ? Math.max(4, (row.latencyMs / slowest) * 100) : 0}%` }" /></span>
            <span class="pn-mono">{{ row.latencyMs !== null ? `${row.latencyMs} ms` : '–' }}</span>
          </span>
          <PButton size="sm" variant="ghost" icon="refresh" :loading="checking" @click="checkAgain">Check again</PButton>
        </div>
      </li>
    </ul>
  </section>
</template>

<style scoped>
.readiness {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-5);
}

.verdict {
  display: flex;
  align-items: center;
  gap: var(--pn-space-4);
  padding: var(--pn-space-4) var(--pn-space-5);
  border: 1px solid var(--pn-border);
  border-radius: var(--pn-radius-md);
  background: var(--pn-surface);
}

.lamp {
  flex: none;
  width: 12px;
  height: 12px;
  border-radius: 50%;
  background: var(--pn-ok);
  box-shadow: 0 0 0 5px var(--pn-ok-soft);
}

.is-warn .lamp {
  background: var(--pn-warn);
  box-shadow: 0 0 0 5px var(--pn-warn-soft);
}

.is-bad .lamp {
  background: var(--pn-danger);
  box-shadow: 0 0 0 5px var(--pn-danger-soft);
}

.words {
  flex: 1;
  min-width: 0;
}

h2 {
  font-size: var(--pn-text-lg);
}

.words p {
  margin-top: 2px;
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
}

.setup-link {
  flex: none;
  font-size: var(--pn-text-sm);
}

.board {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(300px, 1fr));
  gap: var(--pn-space-3);
  margin: 0;
  padding: 0;
  list-style: none;
}

.dep {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: var(--pn-space-4) var(--pn-space-4) var(--pn-space-3);
}

.dep.is-failed {
  border-color: color-mix(in oklch, var(--pn-danger) 50%, var(--pn-border));
}

.dep-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--pn-space-3);
}

.dep-name {
  font-weight: 600;
  letter-spacing: -0.01em;
}

.dep-detail {
  flex: 1;
  font-size: 13px;
  line-height: 1.45;
  color: var(--pn-text-muted);
  overflow-wrap: anywhere;
}

.dep-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--pn-space-3);
  margin-top: var(--pn-space-2);
  padding-top: var(--pn-space-2);
  border-top: 1px solid var(--pn-border);
}

.lat {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  color: var(--pn-text-faint);
}

.lat .pn-mono {
  font-size: 12px;
}

.lat-bar {
  display: block;
  width: 64px;
  height: 3px;
  border-radius: 2px;
  background: var(--pn-border);
  overflow: hidden;
}

.lat-bar span {
  display: block;
  height: 100%;
  background: var(--pn-text-faint);
}

@media (max-width: 600px) {
  .verdict {
    flex-wrap: wrap;
  }

  /* The words take the line beside the lamp; the link drops under them. */
  .verdict .words {
    flex: 1 1 calc(100% - 40px);
  }
}
</style>
