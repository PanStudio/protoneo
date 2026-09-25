<script setup lang="ts">
// The lineup maps roles to model routes (D-24). The active one comes from
// PROTONEO_LINEUP; every lineup file is listed with its validity.
import { computed } from 'vue'
import { useSettingsStore } from '../stores/settings'
import { useSystemStore } from '../stores/system'
import PBadge from '../ui/PBadge.vue'
import PEmpty from '../ui/PEmpty.vue'
import { modelName } from './adapters'

const settings = useSettingsStore()
const system = useSystemStore()
const active = computed(() => system.lineup)
const others = computed(() => settings.lineups.filter((l) => !l.active))
const gateway = computed(() => system.health?.gateway ?? null)
</script>

<template>
  <div class="lineups">
    <p v-if="gateway && gateway.state !== 'ok' && gateway.state !== 'unknown'" class="bad" role="alert">
      The model gateway is {{ gateway.state }}. {{ gateway.detail }} Runs that need it will fail until it answers.
    </p>
    <PEmpty v-if="!active" title="No lineup is active" icon="server">
      Set PROTONEO_LINEUP to the name of a file in $PROTONEO_HOME/lineups and restart the server.
    </PEmpty>
    <template v-else>
      <div class="head">
        <h3>{{ active.name }}</h3>
        <PBadge tone="ok">Active</PBadge>
        <span class="pn-faint">{{ active.roles.length }} roles</span>
      </div>
      <div class="pn-scroll-x" tabindex="0" aria-label="Lineup roles, scroll horizontally for more columns">
        <table class="pn-table">
          <thead><tr><th>Role</th><th>Model</th><th>Node</th><th>Family</th><th class="r">Context</th><th>Thinking</th><th>Where</th></tr></thead>
          <tbody>
            <tr v-for="r in active.roles" :key="r.role">
              <td class="pn-mono">{{ r.role }}</td>
              <td class="pn-mono">{{ modelName(r.route) }}</td>
              <td>{{ r.node }}</td>
              <td>{{ r.family }}</td>
              <td class="r pn-mono">{{ r.contextWindow ? `${Math.round(r.contextWindow / 1024)}K` : '' }}</td>
              <td>{{ r.thinking ? 'On' : 'Off' }}</td>
              <td><PBadge :tone="r.locality === 'cloud' ? 'warn' : 'neutral'">{{ r.locality === 'cloud' ? 'Cloud' : 'Local' }}</PBadge></td>
            </tr>
          </tbody>
        </table>
      </div>
    </template>
    <div v-if="others.length" class="others">
      <span class="pn-label">Other lineups</span>
      <div v-for="l in others" :key="l.name" class="other">
        <b class="pn-mono">{{ l.name }}</b>
        <PBadge :tone="l.valid ? 'neutral' : 'bad'">{{ l.valid ? `${l.roles.length} roles` : 'Invalid' }}</PBadge>
        <span v-if="l.error" class="err">{{ l.error }}</span>
      </div>
      <p class="pn-faint note">Switch by setting PROTONEO_LINEUP and restarting. Lineup files live outside the repository because they name private infrastructure.</p>
    </div>
  </div>
</template>

<style scoped>
.lineups {
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.pn-table {
  min-width: 900px;
}

.pn-table td:nth-child(2) {
  white-space: nowrap;
}

.head {
  display: flex;
  align-items: center;
  gap: 10px;
}

h3 {
  font-family: var(--pn-font-mono);
  font-size: var(--pn-text-md);
}

.r {
  text-align: right;
}

.others {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding-top: 8px;
}

.other {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: var(--pn-text-sm);
}

.err {
  color: var(--pn-danger);
}

.note {
  font-size: var(--pn-text-xs);
}

.bad {
  padding: 8px 12px;
  border: 1px solid var(--pn-danger);
  background: var(--pn-danger-soft);
  color: var(--pn-danger);
  font-size: var(--pn-text-sm);
}
</style>
