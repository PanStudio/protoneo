<script setup lang="ts">
// The program a review is judged against: shown as chosen once picked, with a
// way back to the list. A draft program cannot launch until it is confirmed.
import { computed } from 'vue'
import PBadge from '../../../kernel/ui/PBadge.vue'
import PButton from '../../../kernel/ui/PButton.vue'
import type { ProgramSummary } from '../api'
import { kindLabel } from '../format'

const props = defineProps<{ programs: ProgramSummary[] }>()
const programId = defineModel<string>({ required: true })
const choosing = defineModel<boolean>('choosing', { required: true })
const program = computed(() => props.programs.find((p) => p.programId === programId.value) ?? null)
</script>

<template>
  <div class="program">
    <div v-if="program && !choosing" class="chosen">
      <span class="col">
        <b>{{ program.name }} <PBadge v-if="program.status === 'draft'" tone="warn" mono>Draft</PBadge></b>
        <span class="pn-faint">{{ kindLabel(program.kind) }} · {{ program.criteria }} {{ program.criteria === 1 ? 'criterion' : 'criteria' }} · {{ program.panelists }} {{ program.panelists === 1 ? 'panelist' : 'panelists' }}</span>
      </span>
      <PButton size="sm" variant="ghost" @click="choosing = true">Change program</PButton>
    </div>
    <div v-else class="list" role="radiogroup" aria-label="Program">
      <label v-for="p in programs" :key="p.programId" :class="['pn-choice', { 'is-selected': programId === p.programId }]">
        <input v-model="programId" type="radio" :value="p.programId" name="program" @change="choosing = false" />
        <span class="col">
          <b>{{ p.name }} <PBadge v-if="p.status === 'draft'" tone="warn" mono>Draft</PBadge></b>
          <span class="pn-faint">{{ kindLabel(p.kind) }} · {{ p.criteria }} {{ p.criteria === 1 ? 'criterion' : 'criteria' }} · {{ p.panelists }} {{ p.panelists === 1 ? 'panelist' : 'panelists' }}</span>
        </span>
      </label>
    </div>
    <p v-if="program?.status === 'draft'" class="warn">
      {{ program.name }} is a draft import. Read its criteria and evidence, then confirm it
      <RouterLink :to="{ name: 'review-program', params: { programId } }">on its page</RouterLink>.
    </p>
  </div>
</template>

<style scoped>
.program {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
}

.list {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(240px, 1fr));
  gap: var(--pn-space-3);
}

.chosen {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--pn-space-3);
  padding: var(--pn-space-3) 0;
  border-block: 1px solid var(--pn-border);
}

.col {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
  font-size: var(--pn-text-sm);
}

.col b {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--pn-space-2);
  font-size: var(--pn-text-md);
}

.warn {
  padding: var(--pn-space-2) var(--pn-space-3);
  border-radius: var(--pn-radius);
  background: var(--pn-warn-soft);
  color: var(--pn-warn);
  font-size: var(--pn-text-sm);
}
</style>
