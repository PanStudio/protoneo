<script setup lang="ts">
// Setup readiness at a glance: gateway, the nodes and models of the active
// lineup, and signed-in subscriptions. Reads the system store only.
import { computed, onMounted } from 'vue'
import { useSystemStore } from '../stores/system'
import PSkeleton from '../ui/PSkeleton.vue'
import { modelName, nodesOf } from './adapters'

const system = useSystemStore()
onMounted(() => {
  if (system.status === 'idle') void system.load()
})

const nodes = computed(() => nodesOf(system.lineup))
const gateway = computed(() => system.health?.gateway ?? { state: 'unknown' as const, detail: null })
const signedIn = computed(() => system.subscriptions.filter((s) => s.loggedIn && !s.legacy))
const ready = computed(() => system.status === 'ready' && gateway.value.state !== 'unreachable' && !!system.lineup)
const gatewayText = computed(() => {
  const g = gateway.value
  if (g.state === 'ok') return 'Reachable'
  if (g.state === 'degraded') return g.detail ?? 'Reachable with problems'
  if (g.state === 'unreachable') return g.detail ?? 'Not reachable. Runs cannot start.'
  return 'Answered model discovery'
})
</script>

<template>
  <section class="ready" aria-labelledby="ready-h">
    <div class="top">
      <h2 id="ready-h">Ready to run</h2>
      <span v-if="system.status === 'ready'" :class="['state', ready ? 'ok' : 'bad']">
        <span class="dot" />{{ ready ? 'All checks pass' : 'Needs attention' }}
      </span>
    </div>
    <PSkeleton v-if="system.status === 'loading' || system.status === 'idle'" :lines="4" />
    <p v-else-if="system.status === 'error'" class="err">
      Could not read the setup: {{ system.error?.message }}
      <button type="button" class="link" @click="system.load()">Retry</button>
    </p>
    <template v-else>
      <div class="row">
        <span :class="['dot', gateway.state === 'unreachable' ? 'bad' : 'ok']" />
        <div class="col">
          <span><b>Gateway</b> <span class="pn-muted">{{ gatewayText }}</span></span>
        </div>
      </div>
      <div v-for="n in nodes" :key="n.node" class="row">
        <span class="dot ok" />
        <div class="col">
          <b>{{ n.node }}</b>
          <span v-for="m in n.models" :key="m.route" class="model">
            <span class="pn-mono">{{ modelName(m.route) }}</span>
            <span class="pn-faint"> · {{ m.roles.length }} {{ m.roles.length === 1 ? 'role' : 'roles' }}{{ m.thinking ? ', thinking' : '' }}</span>
          </span>
        </div>
      </div>
      <div v-if="signedIn.length" class="row">
        <span class="dot ok" />
        <div class="col">
          <b>Subscriptions</b><span class="pn-muted">{{ signedIn.map((s) => s.name).join(', ') }}</span>
        </div>
      </div>
      <p v-if="!system.lineup" class="warn">No lineup is active. Set PROTONEO_LINEUP or pick one in Settings.</p>
      <div class="foot">
        <span class="pn-faint">Lineup</span>
        <span class="pn-mono">{{ system.lineup?.name ?? 'none' }}</span>
        <RouterLink to="/settings/models" class="more">Models</RouterLink>
      </div>
    </template>
  </section>
</template>

<style scoped>
.ready {
  display: flex;
  flex-direction: column;
  border-top: 1px solid var(--pn-border-strong);
  padding-top: 12px;
}

.top {
  display: flex;
  align-items: center;
  margin-bottom: 8px;
}

h2 {
  font-size: var(--pn-text-lg);
}

.state {
  margin-left: auto;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: var(--pn-text-sm);
}

.state.ok {
  color: var(--pn-ok);
}

.state.bad {
  color: var(--pn-danger);
}

.row {
  display: flex;
  gap: 10px;
  padding: 8px 0;
  border-top: 1px solid var(--pn-border);
  font-size: var(--pn-text-sm);
}

.col {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.model {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: var(--pn-text-xs);
}

.dot {
  flex: none;
  width: 7px;
  height: 7px;
  margin-top: 6px;
  border-radius: 50%;
  background: var(--pn-ok);
}

.state .dot {
  margin-top: 0;
}

.state.bad .dot,
.dot.bad {
  background: var(--pn-danger);
}

.foot {
  display: flex;
  gap: 8px;
  align-items: baseline;
  padding-top: 8px;
  border-top: 1px solid var(--pn-border);
  font-size: var(--pn-text-sm);
}

.more {
  margin-left: auto;
}

.err,
.warn {
  font-size: var(--pn-text-sm);
  color: var(--pn-danger);
  padding: 8px 0;
}

.link {
  border: 0;
  background: none;
  color: var(--pn-accent);
  cursor: pointer;
  font: inherit;
}
</style>
