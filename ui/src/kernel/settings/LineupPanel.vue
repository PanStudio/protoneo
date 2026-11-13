<script setup lang="ts">
// Settings › Models: active lineup grouped into Panel seats, Writers and
// Reading, with model in mono, role id secondary, and a diversity notice when
// panel seats share one model.
import { computed } from 'vue'
import { useSettingsStore } from '../stores/settings'
import { useSystemStore } from '../stores/system'
import PBadge from '../ui/PBadge.vue'
import PEmpty from '../ui/PEmpty.vue'
import PIcon from '../ui/PIcon.vue'
import POwn from '../ui/POwn.vue'
import { groupLineupRoles, modelName, roleLabel, seatDiversityNotice } from './adapters'

const settings = useSettingsStore()
const system = useSystemStore()
const active = computed(() => system.lineup)
const groups = computed(() => (active.value ? groupLineupRoles(active.value.roles) : []))
const seats = computed(() => groups.value.find((g) => g.id === 'seats')?.roles ?? [])
const diversity = computed(() => seatDiversityNotice(seats.value))
const others = computed(() => settings.lineups.filter((l) => !l.active))
const gateway = computed(() => system.health?.gateway ?? null)
</script>

<template>
  <div class="lineups">
    <PEmpty
      v-if="gateway && gateway.state !== 'ok' && gateway.state !== 'unknown'"
      :title="`The model gateway is ${gateway.state}`"
      tone="bad"
    >
      {{ gateway.detail ?? 'Runs that route through the gateway will stop until it answers.' }}
    </PEmpty>

    <PEmpty v-if="!active" title="No lineup is active">
      Set <code class="pn-mono">PROTONEO_LINEUP</code> to a profile in <code class="pn-mono">$PROTONEO_HOME/lineups</code> and restart the server.
    </PEmpty>
    <template v-else>
      <div class="pn-section-head">
        <div>
          <h2>Models</h2>
          <p><span class="pn-mono name">{{ active.name }}</span> · {{ active.roles.length }} roles bound</p>
        </div>
        <PBadge tone="ok">Active lineup</PBadge>
      </div>

      <POwn v-if="diversity" by="panel" label="Seat model diversity" class="diversity">
        <p class="pn-muted">{{ diversity }}</p>
      </POwn>

      <!-- The lineup as a seating chart: one card per seat, grouped by what the seat does. -->
      <section v-for="g in groups" :key="g.id" class="group" :aria-labelledby="`grp-${g.id}`">
        <div class="group-head">
          <h3 :id="`grp-${g.id}`">{{ g.label }} <span class="pn-num count">{{ g.roles.length }}</span></h3>
          <p class="pn-muted desc">{{ g.description }}</p>
        </div>
        <ul class="seats">
          <li v-for="r in g.roles" :key="r.role" class="seat pn-card">
            <div class="seat-head">
              <b class="role-title">{{ roleLabel(r.role) }}</b>
              <span class="pn-mono pn-faint role-id">{{ r.role }}</span>
            </div>
            <span class="pn-mono model">{{ modelName(r.route) }}</span>
            <div class="facts">
              <span v-if="r.node" class="fact"><PIcon name="server" :size="13" />{{ r.node }}</span>
              <span class="fact pn-num">{{ r.contextWindow ? `${Math.round(r.contextWindow / 1024)}K context` : 'Context unknown' }}</span>
              <span :class="['fact', { on: r.thinking }]">{{ r.thinking ? 'Thinking on' : 'Thinking off' }}</span>
              <PBadge v-if="r.locality === 'cloud'" tone="warn">Cloud</PBadge>
            </div>
          </li>
        </ul>
      </section>
    </template>

    <section v-if="others.length" class="others" aria-labelledby="other-lu-h">
      <h3 id="other-lu-h" class="pn-label">Other lineup files</h3>
      <div v-for="l in others" :key="l.name" class="other">
        <b class="pn-mono">{{ l.name }}</b>
        <PBadge :tone="l.valid ? 'neutral' : 'bad'">{{ l.valid ? `${l.roles.length} roles` : 'Invalid' }}</PBadge>
        <span v-if="l.error" class="err">{{ l.error }}</span>
      </div>
      <p class="pn-faint note">Switch profiles by setting <code class="pn-mono">PROTONEO_LINEUP</code> and restarting the server.</p>
    </section>
  </div>
</template>

<style scoped>
.lineups {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-5);
}

.name {
  color: var(--pn-text);
}

.diversity {
  padding-block: var(--pn-space-1);
}

.diversity p {
  font-size: var(--pn-text-sm);
}

.group {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
}

.group-head h3 {
  font-size: var(--pn-text-md);
}

.count {
  margin-left: 4px;
  font: 400 12px var(--pn-font-mono);
  color: var(--pn-text-faint);
}

.desc {
  margin-top: 2px;
  font-size: var(--pn-text-sm);
}

.seats {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(232px, 1fr));
  gap: var(--pn-space-3);
  margin: 0;
  padding: 0;
  list-style: none;
}

.seat {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
  padding: 14px var(--pn-space-4);
}

.seat-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--pn-space-2);
}

.role-title {
  font-weight: 600;
  letter-spacing: -0.01em;
}

.role-id {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.model {
  color: var(--pn-text);
  font-weight: 500;
  overflow-wrap: anywhere;
}

.facts {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px var(--pn-space-3);
  margin-top: auto;
  padding-top: var(--pn-space-2);
  border-top: 1px solid var(--pn-border);
  font-size: 12.5px;
  color: var(--pn-text-faint);
}

.fact {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}

.fact.on {
  color: var(--pn-text);
  font-weight: 550;
}

.others {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
  padding-top: var(--pn-space-3);
  border-top: 1px solid var(--pn-border);
}

.other {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--pn-space-2);
  font-size: var(--pn-text-sm);
}

.err {
  color: var(--pn-danger);
}

.note {
  font-size: var(--pn-text-xs);
}
</style>
