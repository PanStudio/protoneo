<script setup lang="ts">
// The panel a program will run on, and whoever writes and audits its report,
// grouped by where each seat runs: its role, model, node and thinking, plus the
// diversity check.
import { computed } from 'vue'
import PSkeleton from '../../../kernel/ui/PSkeleton.vue'
import type { Casting, Seat } from '../api'
import { castSeats, seatPlaces } from './estimate'

const props = defineProps<{ casting: Casting | null; error: string | null; loading: boolean; aiNote?: string | null; signing?: Seat[] }>()

const places = computed(() => seatPlaces(props.casting))
const order = computed(() => new Map(castSeats(props.casting).map((s, i) => [s.roleId, i])))
const after = computed(() => new Set(props.casting?.after ?? []))
const groups = computed(() => [
  { id: 'local', name: 'On your own nodes', seats: places.value.local, note: places.value.nodes.length ? `Served from ${places.value.nodes.join(', ')}.` : null },
  { id: 'cloud', name: 'In the cloud', seats: places.value.cloud, note: 'Each sends the text it reads to its provider.' },
].filter((g) => g.seats.length))
const families = computed(() => props.casting?.panelFamilies ?? [])

function who(seat: Seat): string {
  return `var(--pn-series-${((order.value.get(seat.roleId) ?? 0) % 6) + 1})`
}
/** What a seat does once the panel is done; panel seats need no note. */
function job(seat: Seat): string | null {
  if (!after.value.has(seat)) return null
  return seat.capabilities.includes('audit') ? 'audits your review' : 'writes the report'
}
function model(seat: Seat): string {
  return seat.route.split('/').slice(1).join('/') || seat.route
}
</script>

<template>
  <div class="cast">
    <PSkeleton v-if="loading" :lines="5" />
    <p v-else-if="error" class="bad" role="alert">{{ error }}</p>
    <template v-else-if="casting">
      <section v-for="g in groups" :key="g.id" :class="['group', g.id]" :aria-label="g.name">
        <header class="ghead">
          <h3 class="gname">{{ g.name }} <span class="pn-num pn-faint">{{ g.seats.length }}</span></h3>
          <p v-if="g.note" class="pn-faint">{{ g.note }}</p>
        </header>
        <ul class="seats">
          <li v-for="s in g.seats" :key="s.roleId" class="seat">
            <span class="role pn-who" :style="{ '--who': who(s) }">{{ s.displayRole }}</span>
            <span class="model pn-mono">{{ model(s) }}</span>
            <span class="node pn-faint">{{ g.id === 'local' ? s.node : s.family || s.node }}{{ s.thinking ? ' · thinking' : '' }}<template v-if="job(s)"> · {{ job(s) }}</template><b v-if="signing?.includes(s)" class="sign-in"> · waits on your sign-in</b></span>
          </li>
        </ul>
      </section>
      <p class="foot pn-faint">
        {{ families.length }} model {{ families.length === 1 ? 'family' : 'families' }} ({{ families.join(', ') }}),
        at least {{ casting.minModelFamilies }} wanted · lineup <span class="pn-mono">{{ casting.lineup }}</span>
      </p>
      <p v-for="w in casting.warnings" :key="w" class="warn">{{ w }}</p>
      <p v-if="aiNote" class="ai-note">{{ aiNote }}</p>
    </template>
  </div>
</template>

<style scoped>
.cast {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-4);
}

.ghead {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--pn-space-1) var(--pn-space-4);
  padding-bottom: var(--pn-space-2);
  border-bottom: 1px solid var(--pn-border-strong);
  font-size: var(--pn-text-sm);
}

.gname {
  display: flex;
  align-items: baseline;
  gap: var(--pn-space-2);
  font-size: var(--pn-text-md);
  font-weight: 600;
}

.gname::before {
  content: '';
  align-self: center;
  width: 9px;
  height: 9px;
  border-radius: 50%;
  background: var(--pn-hatch-fine);
  box-shadow: inset 0 0 0 1px var(--pn-graphite);
}

.seats {
  margin: 0;
  padding: 0;
  list-style: none;
}

/* A seat a row: role, model, where. */
.seat {
  display: grid;
  grid-template-columns: minmax(0, 1.2fr) minmax(0, 1.2fr) minmax(0, 0.8fr);
  gap: var(--pn-space-1) var(--pn-space-4);
  align-items: baseline;
  padding: var(--pn-space-2) 0;
  border-bottom: 1px solid var(--pn-border);
  font-size: var(--pn-text-sm);
}

.model,
.node {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.model {
  font-size: var(--pn-text-xs);
}

.foot {
  font-size: var(--pn-text-sm);
}

.foot .pn-mono {
  font-size: var(--pn-text-xs);
}

.ai-note {
  padding: var(--pn-space-2) var(--pn-space-3);
  border-left: 2px solid var(--pn-border-strong);
  font-size: var(--pn-text-xs);
  line-height: 1.5;
  color: var(--pn-text-muted);
  max-width: var(--pn-measure);
}

.sign-in {
  font-weight: 500;
  color: var(--pn-warn);
}

.warn,
.bad {
  padding: var(--pn-space-2) var(--pn-space-3);
  border-radius: var(--pn-radius);
  font-size: var(--pn-text-sm);
  line-height: 1.45;
}

.warn {
  background: var(--pn-warn-soft);
}

.bad {
  background: var(--pn-danger-soft);
  color: var(--pn-danger);
}

@container (max-width: 560px) {
  .seat {
    grid-template-columns: minmax(0, 1fr) auto;
  }

  .model {
    grid-column: 1 / -1;
    grid-row: 2;
  }
}
</style>
