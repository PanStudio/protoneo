<script setup lang="ts">
// The panel a program will run on: each seat with its model, node, thinking
// and locality, plus the diversity check.
import { computed } from 'vue'
import PBadge from '../../../kernel/ui/PBadge.vue'
import PSkeleton from '../../../kernel/ui/PSkeleton.vue'
import type { Casting } from '../api'

const props = defineProps<{ casting: Casting | null; error: string | null; loading: boolean; aiNote?: string | null }>()

const nodes = computed(() => [...new Set(props.casting?.seats.map((s) => s.node).filter(Boolean) ?? [])])
</script>

<template>
  <div class="cast">
    <PSkeleton v-if="loading" :lines="5" />
    <p v-else-if="error" class="bad" role="alert">{{ error }}</p>
    <template v-else-if="casting">
      <ul class="seats pn-card">
        <li v-for="(s, i) in casting.seats" :key="s.roleId" class="seat">
          <span class="role pn-who" :style="{ '--who': `var(--pn-series-${(i % 6) + 1})` }">{{ s.displayRole }}</span>
          <span class="model pn-mono">{{ s.route.split('/').slice(1).join('/') || s.route }}</span>
          <span class="pn-faint node">{{ s.node }}{{ s.thinking ? ' · thinking' : '' }}</span>
          <PBadge>{{ s.locality === 'cloud' ? 'Cloud' : 'Local' }}</PBadge>
        </li>
      </ul>
      <p class="pn-faint foot">
        {{ casting.seats.length }} seats on {{ nodes.length }} {{ nodes.length === 1 ? 'node' : 'nodes' }} ·
        {{ casting.panelFamilies.length }} model {{ casting.panelFamilies.length === 1 ? 'family' : 'families' }} ({{ casting.panelFamilies.join(', ') }}) ·
        lineup <span class="pn-mono">{{ casting.lineup }}</span>
      </p>
      <p v-for="w in casting.warnings" :key="w" class="warn">{{ w }}</p>
      <p v-if="aiNote" class="ai-note">{{ aiNote }}</p>
    </template>
  </div>
</template>

<style scoped>
.ai-note {
  font-size: var(--pn-text-xs);
  line-height: 1.5;
  padding: 8px 12px;
  border-left: 2px solid var(--pn-border-strong);
  color: var(--pn-text-muted);
}

.cast {
  display: flex;
  flex-direction: column;
}

/* The seats as one card: a row a seat. */
.seats {
  list-style: none;
  margin: 0;
  padding: 0;
}

.seat {
  display: grid;
  grid-template-columns: minmax(0, 1.3fr) minmax(0, 1.3fr) minmax(0, 0.8fr) auto;
  gap: 4px 12px;
  align-items: center;
  padding: 10px var(--pn-space-4);
  font-size: var(--pn-text-sm);
}

.seat + .seat {
  border-top: 1px solid var(--pn-border);
}

.role {
  white-space: normal;
}

.model,
.node {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.pn-mono {
  font-size: var(--pn-text-xs);
}

.foot {
  font-size: var(--pn-text-sm);
  padding-top: 10px;
}

.warn,
.bad {
  margin-top: 8px;
  padding: 8px 12px;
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

@media (max-width: 700px) {
  .seat {
    grid-template-columns: minmax(0, 1fr) auto;
  }

  .seat > :last-child {
    grid-column: 2;
    grid-row: 1;
  }

  .model,
  .node {
    grid-column: 1 / -1;
  }
}
</style>
