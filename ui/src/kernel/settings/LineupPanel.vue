<script setup lang="ts">
// Settings › Models: active lineup grouped into Panel seats, Writers and
// Reading, with model in mono, role id secondary, and a diversity notice when
// panel seats share one model.
import { computed } from 'vue'
import { useSettingsStore } from '../stores/settings'
import { useSystemStore } from '../stores/system'
import PBadge from '../ui/PBadge.vue'
import PEmpty from '../ui/PEmpty.vue'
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
      <div class="head pn-section-rule">
        <div class="title-line">
          <h2>Models</h2>
          <span class="pn-mono name">{{ active.name }}</span>
          <PBadge tone="ok">Active</PBadge>
        </div>
        <span class="pn-faint pn-num">{{ active.roles.length }} roles bound</span>
      </div>

      <POwn v-if="diversity" by="panel" label="Seat model diversity" class="diversity">
        <p class="pn-muted">{{ diversity }}</p>
      </POwn>

      <section v-for="g in groups" :key="g.id" class="group" :aria-labelledby="`grp-${g.id}`">
        <div class="group-head">
          <h3 :id="`grp-${g.id}`">{{ g.label }}</h3>
          <p class="pn-muted desc">{{ g.description }}</p>
        </div>
        <table class="pn-table pn-table--stack">
          <thead>
            <tr>
              <th scope="col">Role</th>
              <th scope="col">Model</th>
              <th scope="col" class="r">Context</th>
              <th scope="col">Mode</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in g.roles" :key="r.role">
              <td data-label="Role">
                <b class="role-title">{{ roleLabel(r.role) }}</b>
                <span class="pn-mono pn-faint role-id">{{ r.role }}</span>
              </td>
              <td data-label="Model">
                <span class="pn-mono model">{{ modelName(r.route) }}</span>
                <span v-if="r.node || r.family" class="pn-faint meta">
                  {{ [r.node, r.family].filter(Boolean).join(' · ') }}
                </span>
              </td>
              <td data-label="Context" class="r pn-mono pn-num">
                {{ r.contextWindow ? `${Math.round(r.contextWindow / 1024)}K` : '–' }}
              </td>
              <td data-label="Mode">
                <span class="posture">
                  <span>{{ r.thinking ? 'Thinking on' : 'Thinking off' }}</span>
                  <PBadge :tone="r.locality === 'cloud' ? 'warn' : 'neutral'">
                    {{ r.locality === 'cloud' ? 'Cloud' : 'Local' }}
                  </PBadge>
                </span>
              </td>
            </tr>
          </tbody>
        </table>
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

.head {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--pn-space-3);
}

.title-line {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--pn-space-2);
}

h2 {
  font-size: var(--pn-text-lg);
}

.name {
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
}

.diversity {
  padding-block: var(--pn-space-2);
}

.diversity p {
  font-size: var(--pn-text-sm);
}

.group {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
}

.group-head h3 {
  font-size: var(--pn-text-md);
}

.desc {
  margin-top: 2px;
  font-size: var(--pn-text-sm);
}

.role-title,
.model {
  display: block;
}

.model {
  font-weight: 500;
  overflow-wrap: anywhere;
}

.role-id,
.meta {
  display: block;
  margin-top: 2px;
  font-size: var(--pn-text-xs);
}

.posture {
  display: inline-flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--pn-space-2);
}

.r {
  text-align: right;
  white-space: nowrap;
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

@media (max-width: 600px) {
  .r {
    text-align: left;
  }
}
</style>
