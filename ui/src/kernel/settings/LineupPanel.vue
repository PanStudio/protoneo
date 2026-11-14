<script setup lang="ts">
// Settings › Models: the lineup in use, made concrete. First from the
// machines' side (each node, where it runs, whether it is ready, the models on
// it and the seats each model fills), then from the seats' side.
import { computed, ref } from 'vue'
import { ApiError } from '../api/problem'
import { useSettingsStore } from '../stores/settings'
import { useSystemStore } from '../stores/system'
import PButton from '../ui/PButton.vue'
import PIcon from '../ui/PIcon.vue'
import PStatus from '../ui/PStatus.vue'
import { groupLineupRoles, lineupNodes, roleLabel, seatDiversityNotice, subscriptionFor, WHERE_LABEL, type LineupNode } from './adapters'
import LineupEditor from './LineupEditor.vue'
import LineupHowTo from './LineupHowTo.vue'
import LineupOthers from './LineupOthers.vue'
import LineupSeats from './LineupSeats.vue'
import SettingsGroup from './SettingsGroup.vue'
import SettingsHead from './SettingsHead.vue'

const settings = useSettingsStore()
const system = useSystemStore()
const active = computed(() => system.lineup)
const nodes = computed(() => lineupNodes(active.value))
const seats = computed(() => (active.value ? (groupLineupRoles(active.value.roles).find((g) => g.id === 'seats')?.roles ?? []) : []))
const diversity = computed(() => seatDiversityNotice(seats.value))
const gateway = computed(() => system.health?.gateway.state ?? 'unknown')
const editing = ref(false)
const warnings = computed(() => settings.lineups.find((l) => l.active)?.warnings ?? [])
const switching = ref<string | null>(null)
const switchError = ref<string | null>(null)

async function use(name: string): Promise<void> {
  switching.value = name
  switchError.value = null
  try {
    await settings.activateLineup(name)
    await system.load()
  } catch (cause) {
    if (!(cause instanceof ApiError)) throw cause
    const errors = Array.isArray(cause.problem.errors) ? `: ${cause.problem.errors.join('; ')}` : ''
    switchError.value = `${cause.detail ?? cause.message}${errors}`
  } finally {
    switching.value = null
  }
}

// Cloud seats run on their subscription, not through the gateway, so only the others stop when it fails.
function readiness(n: LineupNode): { status: string; label: string } {
  if (n.where === 'cloud') {
    const subs = n.models.map((m) => subscriptionFor(m.route, system.subscriptions))
    const missing = subs.filter((s) => s && !s.loggedIn).map((s) => s!.name)
    if (missing.length) return { status: 'awaiting_human', label: 'Waits on your sign-in' }
    return { status: 'ready', label: 'Ready: signed in' }
  }
  if (gateway.value === 'unreachable') return { status: 'failed', label: 'Unreachable through the gateway' }
  if (gateway.value === 'degraded') return { status: 'paused', label: 'Degraded: some routes fail' }
  if (gateway.value === 'ok') return { status: 'ready', label: 'Ready: the gateway answers' }
  return { status: 'pending', label: 'Not checked yet' }
}

function checkAgain(): void {
  void system.load()
  void settings.load()
}

function through(route: string): string | null {
  const sub = subscriptionFor(route, system.subscriptions)
  return sub ? `through ${sub.name}${sub.loggedIn ? '' : ', not signed in'}` : null
}

function seatNames(roles: readonly { role: string }[]): string {
  const names = roles.slice(0, 4).map((r) => roleLabel(r.role))
  return roles.length > 4 ? `${names.join(', ')} and ${roles.length - 4} more` : names.join(', ')
}
</script>

<template>
  <section class="set-panel" aria-labelledby="set-models-h">
    <SettingsHead section="models">
      <template v-if="active" #meta>
        <span>Lineup <span class="pn-mono lineup">{{ active.name }}</span></span>
        <span class="pn-num">{{ active.roles.length }} seats on {{ nodes.length }} {{ nodes.length === 1 ? 'node' : 'nodes' }}</span>
      </template>
      <template v-if="!active" #actions>
        <PButton icon="refresh" :loading="system.status === 'loading'" @click="checkAgain">Check again</PButton>
      </template>
    </SettingsHead>

    <SettingsGroup v-if="!active" title="No lineup is in use yet" lede="A lineup file names the model in each seat and where it runs. Until one is in use, no seat has a model.">
      <LineupHowTo :lineups="settings.lineups" :switching="switching" @use="use" />
      <p v-if="switchError" class="err" role="alert">{{ switchError }}</p>
    </SettingsGroup>
    <template v-else>
      <SettingsGroup title="Where your models run" :count="nodes.length" lede="Each node, where it is, whether it is ready, and the seats each of its models fills.">
        <ul class="pn-rows nodes">
          <li v-for="n in nodes" :key="n.node" :class="['node', `w-${n.where}`]">
            <div class="n-head">
              <span class="where">
                <PIcon :name="n.where === 'cloud' ? 'cloud' : 'server'" :size="14" />
                {{ WHERE_LABEL[n.where] }}
              </span>
              <b class="pn-mono name">{{ n.node }}</b>
              <PStatus class="ready" :status="readiness(n).status" :label="readiness(n).label" />
            </div>
            <ul class="models">
              <li v-for="m in n.models" :key="m.route" class="model">
                <span class="pn-mono m-name">{{ m.name }}</span>
                <span v-if="n.where === 'cloud' && through(m.route)" class="via">{{ through(m.route) }}</span>
                <span class="used">
                  Fills <b class="pn-num">{{ m.roles.length }}</b> {{ m.roles.length === 1 ? 'seat' : 'seats' }}: {{ seatNames(m.roles) }}
                </span>
              </li>
            </ul>
          </li>
        </ul>
        <p v-if="diversity" class="pn-pencil note">
          <span class="pn-sign pn-sign--pencil" aria-hidden="true" />
          <span>{{ diversity }}</span>
        </p>
      </SettingsGroup>

      <SettingsGroup
        title="Seats"
        :count="active.roles.length"
        :lede="editing ? 'Pick the model for each seat. Any model the gateway serves, or a subscription model.' : 'Every seat in the lineup, the model in it and where that model runs.'"
      >
        <template v-if="!editing" #actions>
          <PButton icon="edit" @click="editing = true">Change seats</PButton>
        </template>
        <LineupEditor v-if="editing" :lineup="active" @done="editing = false" />
        <LineupSeats v-else :roles="active.roles" />
        <div v-if="!editing && settings.lastSaved" class="saved" role="status">
          <span>
            Saved <span class="pn-mono">{{ settings.lastSaved.name }}</span><template v-if="settings.lastSaved.name === active.name">, in use for new reviews</template>.
            <template v-if="settings.lastSaved.warnings?.length && settings.lastSaved.name !== active.name"> Its order makes a node swap more than it must: {{ settings.lastSaved.warnings.join(' ') }}</template>
          </span>
          <PButton size="sm" variant="ghost" @click="settings.lastSaved = null">Dismiss</PButton>
        </div>
        <div v-if="!editing && warnings.length" class="pn-pencil note">
          <span class="pn-sign pn-sign--pencil" aria-hidden="true" />
          <span>This order makes a node swap more than it must: {{ warnings.join(' ') }}</span>
        </div>
      </SettingsGroup>
    </template>

    <LineupOthers v-if="active" :active="active" :switching="switching" :error="switchError" @use="use" />
  </section>
</template>

<style scoped>
.lineup {
  color: var(--pn-text);
}

.node {
  flex-direction: column;
  align-items: stretch;
  gap: var(--pn-space-2);
  padding: var(--pn-space-4) 0;
}

.n-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--pn-space-2) var(--pn-space-4);
}

.where {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  width: 128px;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-xs);
  font-weight: 550;
}

.w-cloud .where {
  color: var(--pn-text);
}

.name {
  flex: 1 1 auto;
  max-width: 100%;
  overflow-wrap: break-word;
  font-size: var(--pn-text-sm) !important;
}

.ready {
  flex: 0 1 auto;
  min-width: 0;
  max-width: 100%;
}

.via {
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
}

.models {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-1);
  margin: 0;
  padding: 0 0 0 calc(128px + var(--pn-space-4));
  list-style: none;
}

.model {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 2px var(--pn-space-4);
}

.m-name {
  color: var(--pn-text);
}

.used {
  flex-basis: 100%;
  color: var(--pn-text-muted);
}

.used b {
  color: var(--pn-text);
  font-weight: 600;
}

.note {
  display: flex;
  align-items: baseline;
  gap: var(--pn-space-3);
  margin-top: var(--pn-space-2);
  padding: var(--pn-space-3) var(--pn-space-4) var(--pn-space-3) calc(var(--pn-edge) + var(--pn-space-4));
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
}

.saved {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--pn-space-2) var(--pn-space-4);
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
}

.err {
  color: var(--pn-danger);
}

@container shell-main (max-width: 640px) {
  .where {
    width: auto;
  }

  .models {
    padding-left: 0;
  }
}
</style>
