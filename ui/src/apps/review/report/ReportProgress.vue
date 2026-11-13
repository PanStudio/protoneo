<script setup lang="ts">
// A report's sections while it is written, or after a build that failed or
// was cut off: which are done, which is being written, which did not make it.
import PButton from '../../../kernel/ui/PButton.vue'
import PStatus from '../../../kernel/ui/PStatus.vue'
import type { ReportView } from './states'

defineProps<{ view: ReportView; starting: boolean }>()
const emit = defineEmits<{ rebuild: [] }>()

const LABEL: Record<string, string> = { pending: 'Waiting', writing: 'Writing', done: 'Written', edited: 'Edited by a person', failed: 'Failed' }
const TONE: Record<string, string> = { pending: 'pending', writing: 'running', done: 'done', edited: 'done', failed: 'failed' }
</script>

<template>
  <section class="prog" :class="view.state.status" aria-label="Report progress">
    <p v-if="view.state.status === 'building'" class="lead">Writing {{ view.state.title.toLowerCase() }}. Finished sections appear below as they land.</p>
    <template v-else>
      <p class="lead bad" role="alert">
        {{ view.state.status === 'partial' ? 'This report is incomplete.' : 'This report could not be written.' }}
        {{ view.state.error === 'interrupted' ? 'The server stopped during the build.' : view.state.error }}
      </p>
      <p class="hint">Finished sections stay readable. Rebuilding keeps them and writes only the failed or cut-off sections again.</p>
    </template>
    <ol class="secs">
      <li v-for="s in view.state.sections" :key="s.sectionId">
        <span class="t">{{ s.title }}</span>
        <PStatus :status="TONE[s.status] ?? s.status" :label="LABEL[s.status] ?? s.status" />
      </li>
    </ol>
    <PButton v-if="view.action === 'rebuild'" variant="primary" icon="refresh" :loading="starting" @click="emit('rebuild')">Rebuild failed sections</PButton>
  </section>
</template>

<style scoped>
.prog {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 10px;
  margin: 24px 40px 0;
  padding: 16px 20px;
  border: 1px solid var(--pn-border);
  border-radius: var(--pn-radius-md);
  background: var(--pn-surface);
  max-width: 860px;
}

.prog.failed,
.prog.partial {
  border-color: var(--pn-danger);
}

.lead {
  font-weight: 550;
}

.lead.bad {
  color: var(--pn-danger);
}

.hint {
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
}

.secs {
  list-style: none;
  margin: 0;
  padding: 0;
  width: 100%;
  display: flex;
  flex-direction: column;
}

.secs li {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 8px 0;
  border-top: 1px solid var(--pn-border);
  font-size: var(--pn-text-sm);
}

@media (max-width: 700px) {
  .prog {
    margin: 16px 20px 0;
  }
}
</style>
