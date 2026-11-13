<script setup lang="ts">
// Panel seats. Reading: a ruled row a seat, joined with the casting preview so
// each row says which model takes the seat and where it runs. Editing: the
// same rows open into your fields for role, persona, lineup role and duties.
import PButton from '../../../kernel/ui/PButton.vue'
import type { Casting } from '../api'
import { CAPABILITIES, type Capability, type RoleTemplate } from './store'

const props = defineProps<{ editing: boolean; casting: Casting | null; lineupRoles: string[]; personas: string[] }>()
const panel = defineModel<RoleTemplate[]>({ required: true })

function cast(roleId: string) {
  return props.casting?.seats.find((x) => x.roleId === roleId) ?? null
}

function model(route: string): string {
  return route.split('/').slice(1).join('/') || route
}

function duties(seat: RoleTemplate): string {
  return seat.capabilities.map((c) => CAPABILITIES.find((x) => x.id === c)?.label ?? c).join(', ')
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
    <ul v-if="casting?.warnings.length" class="warn" role="status">
      <li v-for="w in casting.warnings" :key="w">{{ w }}</li>
    </ul>

    <table v-if="!editing" class="seats">
      <thead>
        <tr><th scope="col">Seat</th><th scope="col">Model</th><th scope="col">Runs on</th><th scope="col">Where</th></tr>
      </thead>
      <tbody>
        <tr v-for="(seat, i) in panel" :key="i">
          <th scope="row" class="who">
            <span class="stack">
              <b class="pn-who" :style="{ '--who': `var(--pn-series-${(i % 6) + 1})` }">{{ seat.display_role }}</b>
              <span class="duties">{{ duties(seat) }}</span>
            </span>
          </th>
          <template v-if="cast(seat.role_id)">
            <td class="model" data-label="Model">
              <span class="stack">
                <span class="pn-mono name" :title="cast(seat.role_id)!.route">{{ model(cast(seat.role_id)!.route) }}</span>
                <span class="pn-faint">{{ cast(seat.role_id)!.family }}{{ cast(seat.role_id)!.thinking ? ', thinks before answering' : '' }}</span>
              </span>
            </td>
            <td class="node" data-label="Runs on"><span class="pn-mono">{{ cast(seat.role_id)!.node || 'Not named' }}</span></td>
            <td class="where" data-label="Where">{{ cast(seat.role_id)!.locality === 'cloud' ? 'Cloud' : 'Local' }}</td>
          </template>
          <td v-else colspan="3" class="pn-faint uncast">No model cast for this seat yet</td>
        </tr>
      </tbody>
    </table>

    <ol v-else class="edit">
      <li v-for="(seat, i) in panel" :key="i" class="seat">
        <span class="pn-step-n n" aria-hidden="true">{{ i + 1 }}</span>
        <div class="grid">
          <label class="f name"><span>Role name</span><input v-model="seat.display_role" class="pn-input" /></label>
          <label class="f"><span>Id</span><input v-model="seat.role_id" class="pn-input pn-mono" /></label>
          <label class="f"><span>Persona</span>
            <select v-model="seat.persona_file" class="pn-input"><option v-for="p in personas" :key="p" :value="p">{{ p.replace('.md', '') }}</option></select>
          </label>
          <label class="f lineup"><span>Model role in the lineup</span>
            <select v-model="seat.lineup_role" class="pn-input">
              <option v-for="r in lineupRoles.includes(seat.lineup_role) ? lineupRoles : [seat.lineup_role, ...lineupRoles]" :key="r" :value="r">{{ r }}</option>
            </select>
          </label>
          <fieldset class="caps full">
            <legend class="pn-sr-only">What {{ seat.display_role }} does</legend>
            <label v-for="c in CAPABILITIES" :key="c.id" class="pn-check">
              <input type="checkbox" :checked="seat.capabilities.includes(c.id)" @change="toggle(seat, c.id)" />{{ c.label }}
            </label>
            <PButton class="rm" size="sm" variant="ghost" icon="close" :disabled="panel.length <= 1" @click="remove(i)">Remove seat</PButton>
          </fieldset>
        </div>
      </li>
    </ol>
    <PButton v-if="editing" class="add" icon="plus" @click="add">Add seat</PButton>
    <p v-if="casting && !editing" class="foot">
      Cast from the lineup <span class="pn-mono">{{ casting.lineup }}</span>: {{ casting.panelFamilies.length }} model
      {{ casting.panelFamilies.length === 1 ? 'family' : 'families' }} ({{ casting.panelFamilies.join(', ') }}), where the program asks for at least {{ casting.minModelFamilies }}.
    </p>
  </div>
</template>

<style scoped>
.panel {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
}

.seats {
  width: 100%;
  border-collapse: collapse;
  font-size: var(--pn-text-sm);
}

thead th {
  padding: 0 var(--pn-space-3) var(--pn-space-2) 0;
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
  font-weight: 500;
  text-align: left;
}

tbody tr {
  border-top: 1px solid var(--pn-border);
}

tbody tr:last-child {
  border-bottom: 1px solid var(--pn-border);
}

tbody th,
td {
  padding: 12px var(--pn-space-3) 12px 0;
  font-weight: 400;
  text-align: left;
  vertical-align: top;
}

.stack {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.who {
  width: 40%;
}

.node {
  white-space: nowrap;
}

.who b {
  font-weight: 550;
}

.duties {
  padding-left: 14px;
  color: var(--pn-text-faint);
}

.model .name {
  overflow-wrap: anywhere;
}

.where {
  width: 1%;
  white-space: nowrap;
}

.uncast {
  font-style: normal;
}

.edit {
  list-style: none;
  margin: 0;
  padding: 0;
}

.seat {
  position: relative;
  padding: var(--pn-space-4) 0 var(--pn-space-4) 44px;
  border-bottom: 1px solid var(--pn-border);
}

.n {
  top: var(--pn-space-4);
  width: 28px;
  height: 28px;
  font-size: 12px;
}

.grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
}

.f {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: var(--pn-text-sm);
  font-weight: 500;
}

.full {
  grid-column: 1 / -1;
}

.caps {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 16px;
  margin: 0;
  padding: 0;
  border: 0;
}

.rm {
  margin-left: auto;
}

.add {
  align-self: flex-start;
}

.warn {
  margin: 0;
  padding: 10px 12px 10px 28px;
  border-radius: var(--pn-radius);
  background: var(--pn-warn-soft);
  font-size: var(--pn-text-sm);
  line-height: 1.45;
}

.foot {
  color: var(--pn-text-faint);
  font-size: var(--pn-text-sm);
}

.pn-mono {
  font-size: var(--pn-text-xs);
}

@container shell-main (max-width: 700px) {
  thead {
    display: none;
  }

  tbody tr {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    gap: 4px var(--pn-space-3);
    padding: 12px 0;
  }

  tbody th,
  td {
    padding: 0;
  }

  tbody tr:first-child {
    border-top: 0;
  }

  .who {
    grid-column: 1;
    width: auto;
  }

  .where {
    grid-column: 2;
    grid-row: 1;
    color: var(--pn-text-muted);
  }

  .model,
  .node,
  .uncast {
    grid-column: 1 / -1;
    padding-left: 14px;
  }

  .node::before {
    content: 'On ';
    color: var(--pn-text-faint);
    font-size: var(--pn-text-xs);
  }

  .seat {
    padding-left: 0;
  }

  .n {
    position: static;
    margin-bottom: var(--pn-space-2);
  }

  .grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .name,
  .lineup {
    grid-column: 1 / -1;
  }
}
</style>
