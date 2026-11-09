<script setup lang="ts">
// Panel seats. Read mode joins each seat with the casting preview (model,
// node, thinking, locality); edit mode changes roles, personas, lineup roles
// and capabilities.
import PBadge from '../../../kernel/ui/PBadge.vue'
import PButton from '../../../kernel/ui/PButton.vue'
import type { Casting } from '../api'
import { CAPABILITIES, type Capability, type RoleTemplate } from './store'

const props = defineProps<{ editing: boolean; casting: Casting | null; lineupRoles: string[]; personas: string[] }>()
const panel = defineModel<RoleTemplate[]>({ required: true })

function cast(roleId: string) {
  return props.casting?.seats.find((x) => x.roleId === roleId) ?? null
}

function toggle(seat: RoleTemplate, cap: Capability): void {
  seat.capabilities = seat.capabilities.includes(cap)
    ? seat.capabilities.filter((c) => c !== cap)
    : [...seat.capabilities, cap]
}

function add(): void {
  const n = panel.value.length + 1
  panel.value = [
    ...panel.value,
    { role_id: `seat_${n}`, display_role: `Reviewer ${n}`, persona_file: 'technical.md', capabilities: ['assess', 'respond'], lineup_role: 'panel.technical', tools: [], criteria: [] },
  ]
}

function remove(i: number): void {
  panel.value = panel.value.filter((_, j) => j !== i)
}
</script>

<template>
  <div class="panel">
    <p v-if="casting?.warnings.length" class="warn">
      <span v-for="w in casting.warnings" :key="w">{{ w }}</span>
    </p>
    <div v-for="(seat, i) in panel" :key="i" :class="['seat', { edit: editing }]">
      <template v-if="!editing">
        <span class="swatch" :style="{ background: `var(--pn-series-${(i % 6) + 1})` }" />
        <div class="who">
          <b>{{ seat.display_role }}</b>
          <span class="pn-faint">{{ seat.capabilities.map((c) => CAPABILITIES.find((x) => x.id === c)?.label ?? c).join(', ') }}</span>
        </div>
        <template v-if="cast(seat.role_id)">
          <div class="model">
            <span class="pn-mono">{{ cast(seat.role_id)!.route.split('/').slice(1).join('/') || cast(seat.role_id)!.route }}</span>
            <span class="pn-faint">{{ cast(seat.role_id)!.node }} · {{ cast(seat.role_id)!.family }}{{ cast(seat.role_id)!.thinking ? ' · thinking' : '' }}</span>
          </div>
          <PBadge :tone="cast(seat.role_id)!.locality === 'cloud' ? 'warn' : 'neutral'">{{ cast(seat.role_id)!.locality === 'cloud' ? 'Cloud' : 'Local' }}</PBadge>
        </template>
        <template v-else>
          <span />
          <span class="pn-faint">Not cast</span>
        </template>
      </template>
      <template v-else>
        <div class="grid">
          <label class="f"><span>Role name</span><input v-model="seat.display_role" class="pn-input" /></label>
          <label class="f"><span>Id</span><input v-model="seat.role_id" class="pn-input pn-mono" /></label>
          <label class="f"><span>Persona</span>
            <select v-model="seat.persona_file" class="pn-input"><option v-for="p in personas" :key="p" :value="p">{{ p.replace('.md', '') }}</option></select>
          </label>
          <label class="f"><span>Model role in the lineup</span>
            <select v-model="seat.lineup_role" class="pn-input">
              <option v-for="r in lineupRoles.includes(seat.lineup_role) ? lineupRoles : [seat.lineup_role, ...lineupRoles]" :key="r" :value="r">{{ r }}</option>
            </select>
          </label>
          <div class="caps full">
            <label v-for="c in CAPABILITIES" :key="c.id" class="pn-check">
              <input type="checkbox" :checked="seat.capabilities.includes(c.id)" @change="toggle(seat, c.id)" />{{ c.label }}
            </label>
          </div>
        </div>
        <PButton size="sm" variant="ghost" icon="close" :disabled="panel.length <= 1" @click="remove(i)">Remove seat</PButton>
      </template>
    </div>
    <PButton v-if="editing" icon="plus" size="sm" @click="add">Add seat</PButton>
    <p v-if="casting && !editing" class="pn-faint foot">
      Cast from lineup <span class="pn-mono">{{ casting.lineup }}</span>. {{ casting.panelFamilies.length }} model
      {{ casting.panelFamilies.length === 1 ? 'family' : 'families' }} ({{ casting.panelFamilies.join(', ') }}); the program asks for at least {{ casting.minModelFamilies }}.
    </p>
  </div>
</template>

<style scoped>
.panel {
  display: flex;
  flex-direction: column;
}

.seat {
  display: grid;
  grid-template-columns: 10px minmax(0, 1.2fr) minmax(0, 1fr) auto;
  gap: 12px;
  align-items: center;
  padding: 12px 0;
  border-bottom: 1px solid var(--pn-border);
  font-size: var(--pn-text-sm);
}

.seat.edit {
  display: flex;
  flex-direction: column;
  align-items: stretch;
}

.swatch {
  width: 10px;
  height: 10px;
}

.who,
.model {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.who b {
  font-size: var(--pn-text-md);
  font-weight: 600;
}

.model .pn-mono {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 10px;
}

.f {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-weight: 500;
}

.full {
  grid-column: 1 / -1;
}

.caps {
  display: flex;
  flex-wrap: wrap;
  gap: 14px;
}

.warn {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 10px 12px;
  margin-bottom: 8px;
  border: 1px solid var(--pn-warn);
  background: var(--pn-warn-soft);
  color: var(--pn-warn);
  font-size: var(--pn-text-sm);
}

.foot {
  margin-top: 10px;
  font-size: var(--pn-text-sm);
}

@media (max-width: 700px) {
  .seat {
    grid-template-columns: 10px minmax(0, 1fr) auto;
  }

  .model {
    grid-column: 2 / -1;
    grid-row: 2;
  }

  .grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>
