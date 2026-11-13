<script setup lang="ts">
// Settings › Models: the lineup in use, made concrete. First from the
// machines' side (each node, where it runs, whether it is ready, the models on
// it and the seats each model fills), then from the seats' side.
import { computed } from 'vue'
import { useSettingsStore } from '../stores/settings'
import { useSystemStore } from '../stores/system'
import PButton from '../ui/PButton.vue'
import PIcon from '../ui/PIcon.vue'
import PStatus from '../ui/PStatus.vue'
import { groupLineupRoles, lineupChanges, lineupNodes, roleLabel, seatDiversityNotice, subscriptionFor, WHERE_LABEL, type LineupNode } from './adapters'
import CopyCommand from './CopyCommand.vue'
import LineupHowTo from './LineupHowTo.vue'
import LineupSeats from './LineupSeats.vue'
import SettingsGroup from './SettingsGroup.vue'
import SettingsHead from './SettingsHead.vue'

const settings = useSettingsStore()
const system = useSystemStore()
const active = computed(() => system.lineup)
const nodes = computed(() => lineupNodes(active.value))
const seats = computed(() => (active.value ? (groupLineupRoles(active.value.roles).find((g) => g.id === 'seats')?.roles ?? []) : []))
const diversity = computed(() => seatDiversityNotice(seats.value))
const others = computed(() =>
  settings.lineups.filter((l) => !l.active).map((l) => ({ ...l, changes: active.value && l.valid ? lineupChanges(active.value.roles, l.roles) : [] })),
)
const gateway = computed(() => system.health?.gateway.state ?? 'unknown')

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
      <LineupHowTo :lineups="settings.lineups" />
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

      <SettingsGroup title="Seats" :count="active.roles.length" lede="Every seat in the lineup, the model in it and where that model runs.">
        <LineupSeats :roles="active.roles" />
      </SettingsGroup>
    </template>

    <SettingsGroup
      v-if="active && others.length"
      title="Other lineup files"
      :count="others.length"
      lede="In your data folder, not in use. The server reads one lineup when it starts; to switch, restart it with another."
    >
      <ul class="pn-rows">
        <li v-for="l in others" :key="l.name" class="other">
          <b class="pn-mono">{{ l.name }}</b>
          <template v-if="l.valid">
            <span class="pn-muted">
              <span class="pn-num">{{ l.roles.length }}</span> seats ·
              <template v-if="l.changes.length">switching changes <span class="pn-num">{{ l.changes.length }}</span></template>
              <template v-else>the same models as {{ active.name }}</template>
            </span>
            <CopyCommand class="cmd" :command="`protoneo serve --lineup ${l.name}`" :label="`the command for ${l.name}`" />
            <details v-if="l.changes.length" class="diff">
              <summary>Seat by seat, {{ active.name }} to {{ l.name }}</summary>
              <ul class="changes">
                <li v-for="c in l.changes" :key="c.role" class="change">
                  <span class="seat">{{ roleLabel(c.role) }}</span>
                  <template v-if="c.thinking">
                    <span class="same">same model</span>
                    <span class="to"><span class="pn-mono">{{ c.to }}</span>, {{ l.roles.find((x) => x.role === c.role)?.thinking ? 'now thinks first' : 'stops thinking first' }}</span>
                  </template>
                  <template v-else>
                    <span :class="['pn-mono', 'from', { none: !c.from }]">{{ c.from ?? 'no seat' }}</span>
                    <PIcon class="arrow" name="right" :size="12" />
                    <span :class="['pn-mono', 'to', { none: !c.to }]">{{ c.to ?? 'no seat' }}</span>
                  </template>
                </li>
              </ul>
            </details>
          </template>
          <span v-else class="err">Cannot be used: {{ l.error ?? 'the file does not parse' }}</span>
        </li>
      </ul>
    </SettingsGroup>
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

.other {
  flex-wrap: wrap;
}

.err {
  color: var(--pn-danger);
}

.diff {
  flex-basis: 100%;
}

.diff summary {
  width: fit-content;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
  cursor: pointer;
}

.diff summary:hover {
  color: var(--pn-text);
}

.changes {
  display: grid;
  grid-template-columns: max-content max-content max-content 1fr;
  gap: var(--pn-space-1) var(--pn-space-3);
  margin: var(--pn-space-3) 0 0;
  padding: 0;
  list-style: none;
  font-size: var(--pn-text-sm);
}

.change {
  display: grid;
  grid-column: 1 / -1;
  grid-template-columns: subgrid;
  align-items: baseline;
}

.seat {
  padding-right: var(--pn-space-2);
}

.same {
  grid-column: 2 / 4;
  color: var(--pn-text-faint);
  font-style: italic;
}

.to {
  grid-column: 4;
  min-width: 0;
  overflow-wrap: anywhere;
}

.seat {
  color: var(--pn-text);
  font-weight: 550;
}

@container shell-main (max-width: 640px) {
  .changes {
    grid-template-columns: max-content 1fr;
  }

  .from,
  .same {
    grid-column: 2;
  }

  .arrow {
    display: none;
  }

  .to {
    grid-column: 2;
  }
}

.from {
  color: var(--pn-text-faint);
  text-decoration: line-through;
  text-decoration-color: color-mix(in srgb, var(--pn-text-faint) 60%, transparent);
}

.to {
  color: var(--pn-text);
}

.none {
  font-family: inherit;
  font-style: italic;
  text-decoration: none;
}

.arrow {
  align-self: center;
  color: var(--pn-text-faint);
}

.cmd {
  flex: 0 1 auto;
  margin-left: auto;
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
