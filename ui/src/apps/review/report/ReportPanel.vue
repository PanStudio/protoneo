<script setup lang="ts">
// The Report tab: the switcher over every report the program offers, the
// progress of a build, and the chosen report beside its source.
import { computed } from 'vue'
import type { RunStore } from '../../../kernel/stores/run'
import PButton from '../../../kernel/ui/PButton.vue'
import PEmpty from '../../../kernel/ui/PEmpty.vue'
import type { Job } from '../api'
import ReportProgress from './ReportProgress.vue'
import ReportSwitcher from './ReportSwitcher.vue'
import ReportWorkspace from './ReportWorkspace.vue'
import { orderReports, reportView } from './states'

const props = defineProps<{ job: Job; run: RunStore; active: string | null; starting: string | null }>()
const emit = defineEmits<{ pick: [templateId: string]; build: [templateId: string]; watch: []; status: [] }>()

const runDone = computed(() => props.job.runStatus === 'completed')
const busy = computed(() => props.job.status === 'reporting' || props.job.reports.some((r) => r.status === 'building'))
const views = computed(() => orderReports(props.job.reports).map((r) => reportView(r, busy.value, runDone.value)))
const current = computed(() => views.value.find((v) => v.state.templateId === props.active) ?? views.value[0] ?? null)
// Reload the shown report each time another section lands.
const landed = computed(() => current.value?.state.sections.filter((s) => s.status === 'done' || s.status === 'edited').length ?? 0)
</script>

<template>
  <div class="panel">
    <ReportSwitcher v-if="views.length > 1" :views="views" :active="current?.state.templateId ?? ''" :starting="starting" @pick="emit('pick', $event)" @build="emit('build', $event)" />
    <div v-if="!current" class="pad">
      <PEmpty v-if="!runDone" title="The panel is still deliberating" icon="runs">
        The report is written when the deliberation ends. Follow it live under Panel.
        <template #actions><PButton @click="emit('watch')">Watch the deliberation</PButton></template>
      </PEmpty>
      <PEmpty v-else title="This program lists no report" icon="document">The deliberation record is complete; read it under Record.</PEmpty>
    </div>
    <template v-else>
      <ReportProgress
        v-if="['building', 'partial', 'failed'].includes(current.state.status)"
        :view="current"
        :starting="starting === current.state.templateId"
        @rebuild="emit('build', current.state.templateId)"
      />
      <ReportWorkspace
        v-if="current.state.reportId"
        :key="current.state.reportId"
        :run="run"
        :report-id="current.state.reportId"
        :revision="current.state.revision"
        :version="landed"
        :source-ids="job.sourceIds"
        @saved="emit('status')"
      />
      <div v-else-if="current.state.status !== 'building'" class="pad">
        <PEmpty v-if="!runDone" title="The panel is still deliberating" icon="runs">
          {{ current.state.title }} is written when the deliberation ends. Follow it live under Panel.
          <template #actions><PButton @click="emit('watch')">Watch the deliberation</PButton></template>
        </PEmpty>
        <PEmpty v-else-if="current.state.status === 'not_built'" :title="`${current.state.title} is not built`" icon="document">
          {{ current.note }}
          <template v-if="current.action" #actions>
            <PButton variant="primary" icon="play" :loading="starting === current.state.templateId" @click="emit('build', current.state.templateId)">
              Build {{ current.state.title.toLowerCase() }}
            </PButton>
          </template>
        </PEmpty>
      </div>
    </template>
  </div>
</template>

<style scoped>
/* The report fills the page under the header and scrolls inside its two panes. */
.panel {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
}

.pad {
  margin: 32px 40px;
}

@media (max-width: 700px) {
  .pad {
    margin: 24px 20px;
  }
}
</style>
