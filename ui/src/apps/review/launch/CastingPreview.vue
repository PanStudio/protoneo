<script setup lang="ts">
// The panel a program will run on: each seat with its model, node, thinking
// and locality, plus the diversity and confidentiality checks.
import { computed } from 'vue'
import PBadge from '../../../kernel/ui/PBadge.vue'
import PSkeleton from '../../../kernel/ui/PSkeleton.vue'
import type { Casting } from '../api'

const props = defineProps<{ casting: Casting | null; error: string | null; loading: boolean }>()

const cloudSeats = computed(() => props.casting?.seats.filter((s) => s.locality === 'cloud') ?? [])
const blocked = computed(() => props.casting?.confidentiality === 'confidential' && cloudSeats.value.length > 0)
const nodes = computed(() => [...new Set(props.casting?.seats.map((s) => s.node).filter(Boolean) ?? [])])
</script>

<template>
  <div class="cast">
    <PSkeleton v-if="loading" :lines="5" />
    <p v-else-if="error" class="bad" role="alert">{{ error }}</p>
    <template v-else-if="casting">
      <div v-for="(s, i) in casting.seats" :key="s.roleId" class="seat">
        <span class="swatch" :style="{ background: `var(--pn-series-${(i % 6) + 1})` }" />
        <span class="role">{{ s.displayRole }}</span>
        <span class="model pn-mono">{{ s.route.split('/').slice(1).join('/') || s.route }}</span>
        <span class="pn-faint node">{{ s.node }}{{ s.thinking ? ' · thinking' : '' }}</span>
        <PBadge :tone="s.locality === 'cloud' ? 'warn' : 'neutral'">{{ s.locality === 'cloud' ? 'Cloud' : 'Local' }}</PBadge>
      </div>
      <p class="pn-faint foot">
        {{ casting.seats.length }} seats on {{ nodes.length }} {{ nodes.length === 1 ? 'node' : 'nodes' }} ·
        {{ casting.panelFamilies.length }} model {{ casting.panelFamilies.length === 1 ? 'family' : 'families' }} ({{ casting.panelFamilies.join(', ') }}) ·
        lineup <span class="pn-mono">{{ casting.lineup }}</span>
      </p>
      <p v-for="w in casting.warnings" :key="w" class="warn">{{ w }}</p>
      <p v-if="blocked" class="bad" role="alert">
        This program is confidential, and {{ cloudSeats.length }} seat{{ cloudSeats.length === 1 ? ' is' : 's are' }} cast on a cloud model. The engine will refuse to launch. Use a lineup with local models, or a non-confidential program.
      </p>
    </template>
  </div>
</template>

<style scoped>
.cast {
  display: flex;
  flex-direction: column;
}

.seat {
  display: grid;
  grid-template-columns: 10px minmax(0, 1.2fr) minmax(0, 1.4fr) minmax(0, 0.8fr) auto;
  gap: 12px;
  align-items: center;
  padding: 9px 0;
  border-bottom: 1px solid var(--pn-border);
  font-size: var(--pn-text-sm);
}

.swatch {
  width: 10px;
  height: 10px;
}

.role {
  font-weight: 500;
}

.model,
.node {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.foot {
  font-size: var(--pn-text-sm);
  padding-top: 8px;
}

.warn,
.bad {
  margin-top: 8px;
  padding: 8px 12px;
  font-size: var(--pn-text-sm);
}

.warn {
  border: 1px solid var(--pn-warn);
  background: var(--pn-warn-soft);
  color: var(--pn-warn);
}

.bad {
  border: 1px solid var(--pn-danger);
  background: var(--pn-danger-soft);
  color: var(--pn-danger);
}

@media (max-width: 700px) {
  .seat {
    grid-template-columns: 10px minmax(0, 1fr) auto;
  }

  .seat > :last-child {
    grid-column: 3;
    grid-row: 1;
  }

  .model,
  .node {
    grid-column: 2 / -1;
  }
}
</style>
