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
          <PBadge v-if="v.state.roleReport" tone="strong">This job's report</PBadge>
        </span>
        <PStatus :status="v.status" :label="v.label" />
        <span class="note">{{ v.note }}</span>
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
.switch {
  display: flex;
  flex-wrap: wrap;
  border-bottom: 1px solid var(--pn-border);
}

.rep {
  flex: 1 1 320px;
  max-width: 560px;
  display: flex;
  align-items: flex-start;
  gap: 12px;
  padding: 16px 40px 14px;
  border-bottom: 2px solid transparent;
  margin-bottom: -1px;
}

.rep + .rep {
  border-left: 1px solid var(--pn-border);
}

.rep.on {
  border-bottom-color: var(--pn-text);
  background: var(--pn-surface);
}

.pick {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 4px;
  border: 0;
  padding: 0;
  background: none;
  color: var(--pn-text);
  text-align: left;
  cursor: pointer;
  font: inherit;
  min-height: 40px;
}

.name {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  font-size: var(--pn-text-md);
  font-weight: 600;
}

.note {
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
}

.pick:focus-visible {
  outline: 2px solid var(--pn-accent);
  outline-offset: 4px;
}

@media (max-width: 700px) {
  .rep {
    padding: 14px 20px 12px;
    flex-wrap: wrap;
  }

  .rep + .rep {
    border-left: 0;
    border-top: 1px solid var(--pn-border);
  }
}
</style>
