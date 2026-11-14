<script setup lang="ts">
// Settings › Readiness: the machines you drive: the gateway asked when you check, the rest read from it. When something
// waits on you it leads as the one decision, with why; then every check as a
// ruled row in plain words, with what the server said folded underneath.
import { computed, ref } from 'vue'
import { useSettingsStore } from '../stores/settings'
import { useSystemStore } from '../stores/system'
import PButton from '../ui/PButton.vue'
import PDecision from '../ui/PDecision.vue'
import PStatus from '../ui/PStatus.vue'
import PWorking from '../ui/PWorking.vue'
import { formatWhen } from '../ui/status'
import { lineupNodes, modelName, signInsWanted, subscriptionFor, whereOfRole, WHERE_LABEL } from './adapters'
import { GATEWAY_LABEL, gatewayFix, gatewaySays, gatewayWhere } from './gateway'
import SettingsGroup from './SettingsGroup.vue'
import SettingsHead from './SettingsHead.vue'

const system = useSystemStore()
const settings = useSettingsStore()

const checking = computed(() => system.status === 'loading' || system.discovering)

interface Check {
  id: string
  name: string
  where: string | null
  detail: string
  status: 'ready' | 'failed' | 'paused' | 'pending' | 'awaiting_human'
  statusLabel: string
  raw: string | null
  latencyMs: number | null
}

const gateway = computed(() => system.health?.gateway ?? { state: 'unknown' as const, detail: null })
const nodes = computed(() => lineupNodes(system.lineup))
/** Whether any seat reaches its model through the gateway; with no lineup yet, the gateway is all there is. */
const gatewaySeats = computed(() => !system.lineup || system.lineup.roles.some((r) => whereOfRole(r) !== 'cloud'))

// Cloud sign-ins the lineup routes seats through but nobody has signed in to.
const missingSignIns = computed(() => signInsWanted(system.lineup?.roles.map((r) => r.route) ?? [], system.subscriptions))

const foundWords = (n: number) => (n ? `${n} ${n === 1 ? 'model' : 'models'} found on them` : 'no models found on them yet')

const checks = computed<Check[]>(() => {
  const g = gateway.value
  const gw = { where: gatewayWhere(g) }
  const out: Check[] = [
    {
      id: 'gateway',
      name: 'Model gateway',
      where: gw.where ? WHERE_LABEL[gw.where] : null,
      detail: gatewaySays(g, system.lineup),
      status: g.state === 'ok' ? 'ready' : g.state === 'degraded' ? 'paused' : g.state === 'unreachable' ? 'failed' : 'pending',
      statusLabel: GATEWAY_LABEL[g.state],
      raw: g.detail,
      latencyMs: system.latencies.health,
    },
  ]

  for (const n of nodes.value) {
    const seats = n.models.reduce((sum, m) => sum + m.roles.length, 0)
    const models = n.models.map((m) => m.name).join(', ')
    const subs = n.where === 'cloud' ? n.models.map((m) => subscriptionFor(m.route, system.subscriptions)) : []
    const needsSignIn = subs.some((s) => s && !s.loggedIn)
    // Cloud seats run on their subscription, not through the gateway.
    const down = g.state === 'unreachable' && n.where !== 'cloud'
    out.push({
      id: `node:${n.node}`,
      name: n.node,
      where: WHERE_LABEL[n.where],
      detail: `Runs ${models} for ${seats} ${seats === 1 ? 'seat' : 'seats'}${n.where === 'cloud' ? '' : ', reached through the model gateway'}.`,
      status: down ? 'failed' : needsSignIn ? 'awaiting_human' : 'ready',
      statusLabel: down ? 'Unreachable: gateway down' : needsSignIn ? 'Needs your sign-in' : n.where === 'cloud' ? 'Signed in' : 'Ready',
      raw: n.models.map((m) => m.route).join('\n'),
      // Read from the lineup through the gateway, not timed on its own.
      latencyMs: null,
    })
  }

  const live = system.subscriptions.filter((s) => !s.legacy)
  const signedIn = live.filter((s) => s.loggedIn)
  out.push({
    id: 'subscriptions',
    name: 'Cloud sign-ins',
    where: 'Cloud',
    detail: signedIn.length ? `Signed in to ${signedIn.map((s) => s.name).join(', ')}.` : 'None yet. They are optional: local models work without them.',
    status: signedIn.length ? 'ready' : 'pending',
    statusLabel: signedIn.length ? `${signedIn.length} of ${live.length} signed in` : 'None signed in',
    raw: null,
    latencyMs: system.latencies.providers,
  })

  const eps = [...settings.endpoints().localhost, ...settings.endpoints().lan]
  const on = eps.filter((e) => e.enabled).length
  out.push({
    id: 'endpoints',
    name: 'Model servers',
    where: null,
    detail: eps.length
      ? `${on} of ${eps.length} ${eps.length === 1 ? 'server is' : 'servers are'} switched on; ${foundWords(system.catalog.length)}.`
      : 'No local servers listed; seats reach their models through the gateway.',
    status: on ? 'ready' : 'pending',
    statusLabel: on ? `${on} on` : 'None on',
    raw: null,
    latencyMs: null,
  })

  const vision = system.lineup?.roles.find((r) => r.role === 'vision')?.route ?? null
  out.push({
    id: 'vision',
    name: 'Figure reading',
    where: null,
    detail: vision ? `${modelName(vision)} describes figures and equations as sources come in.` : 'No vision seat in the lineup, so figures keep a placeholder.',
    status: vision ? 'ready' : 'pending',
    statusLabel: vision ? 'Ready' : 'Not set up',
    raw: vision,
    latencyMs: null,
  })
  return out
})

const unchecked = computed(() => gateway.value.state === 'unknown')
const unset = computed(() => checks.value.filter((c) => c.status === 'pending' && c.id !== 'gateway'))
const trouble = computed(() => checks.value.filter((c) => c.status !== 'ready' && c.status !== 'pending'))
const names = (list: Check[]): string =>
  list.length < 2 ? (list[0]?.name ?? '') : `${list.slice(0, -1).map((c) => c.name).join(', ')} and ${list.at(-1)!.name}`

const decision = computed(() => {
  const fix = gatewayFix(gateway.value)
  if (fix && gatewaySeats.value) return { state: 'blocked' as const, ...fix }
  if (!system.lineup)
    return {
      state: 'waiting' as const,
      title: 'Put a lineup in use',
      why: 'No lineup is in use, so no seat has a model. The server reads a lineup file when it starts; Models shows how, step by step.',
      to: '/settings/models',
      action: 'Show me how',
    }
  const [first] = missingSignIns.value
  if (first)
    return {
      state: 'waiting' as const,
      title: `Sign in to ${first.name}`,
      why: `${first.seats} ${first.seats === 1 ? 'seat runs' : 'seats run'} on its models and ${first.seats === 1 ? 'waits' : 'wait'} on your sign-in.`,
      to: '/settings/subscriptions',
      action: 'Open subscriptions',
    }
  return null
})

const lastChecked = computed(() => {
  if (!system.checkedAt) return 'not yet'
  const d = new Date(system.checkedAt)
  if (Number.isNaN(d.getTime())) return formatWhen(system.checkedAt)
  return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false })
})

/** What the last Check again changed, in a few words; empty until one is asked for. */
const outcome = ref('')

async function checkAgain(): Promise<void> {
  const before = new Map(checks.value.map((c) => [c.id, c.statusLabel]))
  outcome.value = ''
  await Promise.all([system.recheck(), settings.load()])
  const moved = checks.value.filter((c) => before.get(c.id) !== c.statusLabel)
  const [one] = moved
  outcome.value = !one
    ? 'Nothing changed'
    : moved.length > 1
      ? `${moved.length} checks changed`
      : `${one.name}: ${before.has(one.id) ? `now ${one.statusLabel.toLowerCase()}` : 'new'}`
}
</script>

<template>
  <section class="set-panel" aria-labelledby="set-readiness-h">
    <SettingsHead section="readiness">
      <template #meta>
        <span>Last checked <span class="pn-mono">{{ lastChecked }}</span><span role="status" class="outcome">{{ outcome && ` · ${outcome}` }}</span></span>
        <RouterLink to="/setup">Open the setup guide</RouterLink>
      </template>
      <template #actions>
        <PButton :variant="decision ? 'secondary' : 'primary'" icon="refresh" :loading="checking" @click="checkAgain">Check again</PButton>
      </template>
    </SettingsHead>

    <PWorking v-if="checking" label="Asking the gateway, each node and the providers" phase="Checking" />
    <PDecision v-else-if="decision" :title="decision.title" :state="decision.state">
      {{ decision.why }}
      <template #primary>
        <PButton v-if="decision.to" variant="primary" :to="decision.to">{{ decision.action }}</PButton>
        <PButton v-else variant="primary" to="/setup">Open the setup guide</PButton>
      </template>
    </PDecision>
    <p v-else class="verdict">
      <PStatus v-if="trouble.length" status="paused" :label="`${trouble.length} ${trouble.length === 1 ? 'check needs' : 'checks need'} a look`" />
      <PStatus v-else-if="unchecked" status="pending" label="Not checked yet" />
      <PStatus v-else status="ready" label="Everything answers" />
      <span class="pn-muted">
        <template v-if="trouble.length">{{ names(trouble) }}: the {{ trouble.length === 1 ? 'row says' : 'rows say' }} what the server reported.</template>
        <template v-else-if="unchecked">Check again asks the gateway, each node and the providers.</template>
        <template v-else-if="unset.length">Not set up: {{ names(unset) }}. Nothing in use waits on {{ unset.length === 1 ? 'it' : 'them' }}.</template>
        <template v-else>All <span class="pn-num">{{ checks.length }}</span> checks passed. Nothing here waits on you.</template>
      </span>
    </p>

    <SettingsGroup title="Checks" :count="checks.length" lede="What the machines answered, in plain words. Open a row for what the server said.">
      <ul class="pn-rows">
        <li v-for="c in checks" :key="c.id" :class="['check', `is-${c.status}`]">
          <span class="pn-sign pn-sign--pencil" aria-hidden="true" />
          <div class="what">
            <p class="name">
              <b :class="{ 'pn-mono': c.id.startsWith('node:') }">{{ c.name }}</b>
              <span v-if="c.where" class="where">{{ c.where }}</span>
            </p>
            <p class="detail">{{ c.detail }}</p>
            <details v-if="c.raw" class="raw">
              <summary>What the server said</summary>
              <pre class="pn-mono">{{ c.raw }}</pre>
            </details>
          </div>
          <PStatus :status="c.status" :label="c.statusLabel" class="state" />
          <span class="lat pn-mono pn-num" :title="c.latencyMs !== null ? `Answered in ${c.latencyMs} ms` : 'Not timed'">
            {{ c.latencyMs !== null ? `${c.latencyMs} ms` : '–' }}
          </span>
        </li>
      </ul>
    </SettingsGroup>
  </section>
</template>

<style scoped>
/* The head's conclusion: it sits under the head's rule, not between sections. */
.verdict {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--pn-space-2) var(--pn-space-4);
  margin-top: calc(var(--pn-space-4) - var(--pn-space-7));
  font-size: var(--pn-text-sm);
}

.check {
  align-items: flex-start;
  padding: var(--pn-space-4) 0;
}

.check > .pn-sign {
  margin-top: 5px;
}

.what {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.name {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 2px var(--pn-space-3);
}

.name b {
  font-weight: 600;
}

.where {
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
}

.detail {
  max-width: 64ch;
  color: var(--pn-text-muted);
}

.is-failed .detail {
  color: var(--pn-text);
}

.raw {
  margin-top: var(--pn-space-1);
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
}

.raw summary {
  width: fit-content;
  cursor: pointer;
}

.raw pre {
  margin: var(--pn-space-1) 0 0;
  white-space: pre-wrap;
  word-break: break-word;
}

.state {
  flex: none;
  width: 190px;
  margin-top: 1px;
}

.lat {
  flex: none;
  width: 64px;
  white-space: nowrap;
  margin-top: 2px;
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
  text-align: right;
}

@container shell-main (max-width: 640px) {
  .check {
    flex-wrap: wrap;
  }

  .state {
    width: auto;
    margin-left: calc(var(--pn-sign) + var(--pn-space-4));
  }

  .lat {
    width: auto;
  }
}
</style>
