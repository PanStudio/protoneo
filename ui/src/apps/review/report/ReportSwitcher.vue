<script setup lang="ts">
// Every report the program offers for this job. The role's report comes
// first and is marked as the one this job builds; another one is built on
// request. Picking a report shows it below.
import PBadge from '../../../kernel/ui/PBadge.vue'
import PButton from '../../../kernel/ui/PButton.vue'
import PStatus from '../../../kernel/ui/PStatus.vue'
import type { ReportView } from './states'

defineProps<{ views: readonly ReportView[]; active: string; starting: string | null }>()
const emit = defineEmits<{ pick: [templateId: string]; build: [templateId: string] }>()
</script>

<template>
  <div class="switch" role="tablist" aria-label="Reports">
    <div v-for="v in views" :key="v.state.templateId" :class="['rep', { on: v.state.templateId === active }]">
      <button
        type="button"
        role="tab"
        class="pick"
        :aria-selected="v.state.templateId === active"
        :title="v.title || undefined"
        @click="emit('pick', v.state.templateId)"
      >
        <span class="name">
          {{ v.state.title }}
          <PBadge v-if="v.state.roleReport">For your role</PBadge>
        </span>
        <span class="line"><PStatus :status="v.status" :label="v.label" /><span class="note">{{ v.note }}</span></span>
      </button>
      <PButton
        v-if="v.action"
        size="sm"
        :variant="v.action === 'rebuild' ? 'primary' : 'secondary'"
        :icon="v.action === 'rebuild' ? 'refresh' : 'play'"
        :loading="starting === v.state.templateId"
        @click="emit('build', v.state.templateId)"
      >
        {{ v.action === 'rebuild' ? 'Rebuild failed sections' : 'Build' }}
      </PButton>
    </div>
  </div>
</template>

<style scoped>
/* The reports as cards on a strip: the one in view is lifted with an ink border. */
.switch {
  display: flex;
  flex-wrap: wrap;
  gap: var(--pn-space-3);
  padding: var(--pn-space-3) 40px;
  border-bottom: 1px solid var(--pn-border);
}

.rep {
  flex: 0 1 380px;
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 10px 14px;
  border: 1px solid var(--pn-border);
  border-radius: var(--pn-radius-md);
  background: var(--pn-surface);
}

.rep:hover {
  border-color: var(--pn-border-control);
}

.rep.on {
  border-color: var(--pn-text);
  box-shadow: var(--pn-shadow-sheet);
}

.pick {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 3px;
  border: 0;
  padding: 0;
  background: none;
  color: var(--pn-text);
  text-align: left;
  cursor: pointer;
  font: inherit;
  font-size: var(--pn-text-sm);
}

.name {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  font-weight: 550;
}

.line {
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 2px 10px;
}

.note {
  font-size: var(--pn-text-xs);
  color: var(--pn-text-faint);
}

.pick:focus-visible {
  outline: 2px solid var(--pn-accent);
  outline-offset: 6px;
  border-radius: var(--pn-radius-sm);
}

@media (max-width: 700px) {
  .switch {
    padding-inline: 20px;
  }

  .rep {
    flex-basis: 100%;
    flex-wrap: wrap;
  }
}
</style>
