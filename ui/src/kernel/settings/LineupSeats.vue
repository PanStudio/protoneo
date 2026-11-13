<script setup lang="ts">
// The lineup seen from the seats: every seat, the model in it and where that
// model runs, grouped by what the seats do.
import { computed } from 'vue'
import { groupLineupRoles, modelName, roleLabel, whereOfRole, WHERE_LABEL, type LineupRole } from './adapters'

const props = defineProps<{ roles: readonly LineupRole[] }>()
const groups = computed(() => groupLineupRoles(props.roles))

function context(r: LineupRole): string {
  return r.contextWindow ? `${Math.round(r.contextWindow / 1024)}K context` : 'Context not stated'
}
</script>

<template>
  <div class="seat-groups">
    <section v-for="g in groups" :key="g.id" class="sg" :aria-labelledby="`sg-${g.id}`">
      <p :id="`sg-${g.id}`" class="pn-eyebrow">{{ g.label }} · {{ g.roles.length }}</p>
      <p class="sg-lede">{{ g.description }}</p>
      <ul class="pn-rows seats">
        <li v-for="r in g.roles" :key="r.role" class="seat">
          <span class="who">
            <b>{{ roleLabel(r.role) }}</b>
            <span class="pn-mono pn-faint id">{{ r.role }}</span>
          </span>
          <span class="pn-mono model">{{ modelName(r.route) || r.modelKey }}</span>
          <span :class="['where', `w-${whereOfRole(r)}`]">{{ WHERE_LABEL[whereOfRole(r)] }}</span>
          <span class="facts pn-faint">
            <span class="pn-num">{{ context(r) }}</span>
            <span>{{ r.thinking ? 'Thinks first' : 'Answers directly' }}</span>
          </span>
        </li>
      </ul>
    </section>
  </div>
</template>

<style scoped>
.seat-groups {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-5);
}

.sg .pn-eyebrow {
  margin-bottom: var(--pn-space-1);
}

.sg-lede {
  color: var(--pn-text-faint);
  font-size: var(--pn-text-sm);
}

.seat {
  display: grid;
  grid-template-columns: minmax(150px, 1.1fr) minmax(0, 1.4fr) 112px minmax(0, 1fr);
  gap: var(--pn-space-2) var(--pn-space-4);
  align-items: baseline;
  padding: var(--pn-space-3) 0;
}

.who {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.who b {
  font-weight: 600;
}

.id {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.model {
  min-width: 0;
  overflow-wrap: anywhere;
}

.where {
  color: var(--pn-text-muted);
  font-size: var(--pn-text-xs);
}

.w-cloud {
  color: var(--pn-text);
}

.facts {
  display: flex;
  flex-wrap: wrap;
  gap: 0 var(--pn-space-3);
  font-size: var(--pn-text-xs);
}

@container shell-main (max-width: 700px) {
  .seat {
    grid-template-columns: minmax(0, 1fr) auto;
  }

  .model {
    grid-column: 1;
  }

  .where {
    grid-row: 1;
    grid-column: 2;
    text-align: right;
  }

  .facts {
    grid-column: 1 / -1;
  }
}
</style>
