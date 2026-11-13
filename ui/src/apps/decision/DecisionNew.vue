<script setup lang="ts">
// Start a decision: the record (one source) that states the question, the
// options it weighs, and the program that seats the panel. The panel starts at
// once and its run opens; the choice it ends on stays yours.
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ApiError } from '../../kernel/api/problem'
import { seriesColor } from '../../kernel/run/display'
import type { SourceInfo } from '../../kernel/source/adapters'
import SourceUpload from '../../kernel/source/SourceUpload.vue'
import { useSourcesStore } from '../../kernel/stores/sources'
import PButton from '../../kernel/ui/PButton.vue'
import PDecision from '../../kernel/ui/PDecision.vue'
import PPage from '../../kernel/ui/PPage.vue'
import PStepHead from '../../kernel/ui/PStepHead.vue'
import { formatWhen } from '../../kernel/ui/status'
import { checkOptions, type OptionDraft } from './api'
import OptionsEditor from './OptionsEditor.vue'
import { useDecisionStore } from './store'

const store = useDecisionStore()
const sources = useSourcesStore()
const router = useRouter()
const route = useRoute()

const sourceId = ref('')
const filter = ref('')
const programId = ref('')
const options = ref<OptionDraft[]>([
  { optionId: 'A', label: '' },
  { optionId: 'B', label: '' },
])
const title = ref('')
const launching = ref(false)
const again = ref<string | null>(null)
const failure = ref<{ message: string; details: string[] } | null>(null)

const library = computed(() =>
  sources.items.filter((s) => s.status === 'ready' && (!filter.value || s.title.toLowerCase().includes(filter.value.toLowerCase()))),
)
const chosen = computed(() => sources.items.find((s) => s.sourceId === sourceId.value) ?? null)
const program = computed(() => store.programs.find((p) => p.programId === programId.value) ?? null)
const check = computed(() => checkOptions(options.value))
const optionsOk = computed(() => !check.value.overall && check.value.rows.every((r) => r === null))
const canLaunch = computed(() => !!sourceId.value && !!program.value && optionsOk.value && !launching.value)
const seats = computed(() => (program.value ? program.value.assessors.length + options.value.length + 1 : 0))
const ids = computed(() => options.value.filter((o) => o.optionId.trim()).map((o) => o.optionId.trim()))
const missing = computed(() => {
  const list: string[] = []
  if (!sourceId.value) list.push('a decision record')
  if (!optionsOk.value) list.push('valid options')
  if (!program.value) list.push('a program')
  return list
})

watch(
  () => store.programs,
  (list) => {
    if (!programId.value && list.length) programId.value = list[0]!.programId
  },
)

onMounted(() => {
  void sources.load()
  void store.load()
  if (typeof route.query.again === 'string') void startFrom(route.query.again)
})

// Start a stopped decision again: its record, options and program, filled in.
async function startFrom(runId: string): Promise<void> {
  try {
    const d = await store.draft(runId)
    if (d.sourceId) sourceId.value = d.sourceId
    if (d.programId) programId.value = d.programId
    if (d.options.length >= 2) options.value = d.options
    title.value = d.title
    again.value = d.title || runId
  } catch (cause) {
    if (!(cause instanceof ApiError)) throw cause
  }
}

function uploaded(source: SourceInfo): void {
  sourceId.value = source.sourceId
  void sources.load()
}

async function start(): Promise<void> {
  if (!canLaunch.value) return
  launching.value = true
  failure.value = null
  try {
    const runId = await store.launch({ programId: programId.value, sourceId: sourceId.value, options: options.value, title: title.value, seed: 0 })
    await router.push(`/decision/runs/${runId}`)
  } catch (cause) {
    if (!(cause instanceof ApiError)) throw cause
    const errors = Array.isArray(cause.problem.errors) ? cause.problem.errors.map(String) : []
    failure.value = { message: cause.detail ?? cause.message, details: errors }
  } finally {
    launching.value = false
  }
}
</script>

<template>
  <PPage title="Start a decision" :crumbs="[{ label: 'Decisions', to: '/decision' }]">
    <template #lede>
      <template v-if="again">Filled in from <b>{{ again }}</b>, which stopped before it decided. Change anything, then start it again.</template>
      <template v-else>Choose the record, list its options and seat the panel. The panel proposes the option its evidence favors; the decision stays yours.</template>
    </template>
    <div class="new">
      <ol class="guide">
        <li class="step">
          <PStepHead title="Choose the decision record" :step="1" :of="3" :status="chosen ? 'Chosen' : null">
            The record states the question and the choice made, an ADR or a decision memo. The panel reads only this source.
          </PStepHead>
          <div class="body">
            <SourceUpload :multiple="false" @ready="uploaded" />
            <div v-if="sources.items.length" class="library">
              <div class="lib-head">
                <span class="pn-label">Or one already uploaded</span>
                <input v-model="filter" class="pn-input lib-filter" type="search" placeholder="Filter" aria-label="Filter uploaded sources" />
              </div>
              <div class="srcs" role="radiogroup" aria-label="Uploaded sources">
                <label v-for="s in library.slice(0, 8)" :key="s.sourceId" :class="['src', { on: sourceId === s.sourceId }]">
                  <input v-model="sourceId" type="radio" name="record" :value="s.sourceId" />
                  <span class="src-t">{{ s.title }}</span>
                  <span class="pn-faint meta">{{ s.kind || s.mime }} · {{ formatWhen(s.createdAt) }}</span>
                </label>
              </div>
            </div>
            <label class="f">
              <span>Title <span class="pn-faint">optional</span></span>
              <input v-model="title" class="pn-input" :placeholder="chosen?.title ?? 'The record title'" />
            </label>
          </div>
        </li>
        <li class="step">
          <PStepHead title="List the options it weighs" :step="2" :of="3" :status="optionsOk ? `${ids.length} options` : null">
            Every option the record considers, including the one it chose. Use the record's own names so the panel can find them.
          </PStepHead>
          <div class="body">
            <OptionsEditor v-model="options" :disabled="launching" />
          </div>
        </li>
        <li class="step">
          <PStepHead title="Seat the panel" :step="3" :of="3" :status="program ? `${seats} seats` : null">
            Assessors read the record, one advocate argues for each option, and a judge weighs the arguments.
          </PStepHead>
          <div class="body programs" role="radiogroup" aria-label="Decision program">
            <label v-for="p in store.programs" :key="p.programId" :class="['pn-choice', { 'is-selected': programId === p.programId }]">
              <input v-model="programId" type="radio" name="program" :value="p.programId" />
              <span class="col">
                <b>{{ p.name }}</b>
                <span class="pn-muted">{{ p.description }}</span>
                <span class="who">
                  <span v-for="(a, i) in p.assessors" :key="a.roleId" class="pn-who" :style="{ '--who': seriesColor(i) }">{{ a.displayRole }}</span>
                </span>
                <span class="pn-faint">An advocate per option, then {{ p.adjudicator?.displayRole ?? 'a judge' }} after {{ p.rounds }} {{ p.rounds === 1 ? 'round' : 'rounds' }} of argument.</span>
              </span>
            </label>
          </div>
        </li>
      </ol>

      <div v-if="failure" class="fail" role="alert">
        <p><b>The panel did not start.</b> {{ failure.message }}</p>
        <ul v-if="failure.details.length">
          <li v-for="(d, i) in failure.details" :key="i">{{ d }}</li>
        </ul>
      </div>

      <PDecision
        :state="launching ? 'working' : 'waiting'"
        :title="chosen ? `Put ${title.trim() || chosen.title} to the panel` : 'Put the record to the panel'"
        :eyebrow="launching ? 'Seating the panel' : missing.length ? `Still needed: ${missing.join(', ')}` : undefined"
      >
        <dl class="sum">
          <dt>Record</dt>
          <dd>{{ chosen?.title ?? 'None chosen' }}</dd>
          <dt>Options</dt>
          <dd class="pn-mono">{{ ids.join(', ') || 'None' }}</dd>
          <dt>Panel</dt>
          <dd v-if="program" class="pn-num">{{ seats }} seats: {{ program.assessors.length }} assessors, {{ options.length }} advocates, 1 judge</dd>
          <dd v-else>Choose a program</dd>
        </dl>
        <template #primary>
          <PButton variant="primary" size="lg" icon="play" :disabled="!canLaunch" :loading="launching" @click="start">Start the panel</PButton>
        </template>
      </PDecision>
    </div>
  </PPage>
</template>

<style scoped>
/* Three steps of yours under strong rules, then the one decision that starts the panel. */
.new {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-6);
  max-width: 920px;
  container: decision-new / inline-size;
}

.guide {
  margin: 0;
  padding: 0;
  list-style: none;
}

.step {
  padding: var(--pn-space-5) 0 var(--pn-space-6);
  border-top: 1px solid var(--pn-border-strong);
}

.body {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
  margin-top: var(--pn-space-4);
}

.library {
  display: flex;
  flex-direction: column;
}

.lib-head {
  display: flex;
  align-items: center;
  gap: var(--pn-space-3);
  padding-bottom: var(--pn-space-2);
  border-bottom: 1px solid var(--pn-border-strong);
}

.lib-filter {
  width: 180px;
  margin-left: auto;
}

/* Uploaded sources as ruled rows; the chosen one carries your ink edge. */
.src {
  display: flex;
  align-items: baseline;
  gap: var(--pn-space-3);
  padding: var(--pn-space-2) var(--pn-space-2);
  border-bottom: 1px solid var(--pn-border);
  cursor: pointer;
}

.src:hover {
  background: var(--pn-surface);
}

.src.on {
  background: var(--pn-ink-ground);
  box-shadow: inset 2px 0 0 var(--pn-ink);
}

.src input {
  accent-color: var(--pn-ink);
}

/* A source's own title is the record's words. */
.src-t {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-family: var(--pn-font-source);
  font-size: var(--pn-text-md);
}

.meta {
  font-size: var(--pn-text-xs);
}

.f {
  display: flex;
  flex-direction: column;
  gap: 4px;
  max-width: 520px;
  font-size: var(--pn-text-sm);
  font-weight: 500;
}

.f .pn-faint {
  font-weight: 400;
}

.programs {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(min(100%, 320px), 1fr));
}

.col {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: var(--pn-text-sm);
}

.col b {
  font-size: var(--pn-text-md);
}

.who {
  display: flex;
  flex-wrap: wrap;
  gap: 2px 14px;
}

.fail {
  padding: var(--pn-space-3) var(--pn-space-4);
  border-left: 2px solid var(--pn-danger);
  background: var(--pn-danger-soft);
  font-size: var(--pn-text-sm);
}

.fail p,
.fail ul {
  margin: 0;
}

.fail ul {
  padding-left: 1.2em;
}

.sum {
  display: grid;
  grid-template-columns: 72px minmax(0, 1fr);
  gap: 2px var(--pn-space-3);
  margin: var(--pn-space-1) 0 0;
}

.sum dt {
  color: var(--pn-text-faint);
}

.sum dd {
  margin: 0;
  overflow-wrap: anywhere;
}

.sum .pn-mono {
  font-size: var(--pn-text-xs);
}

@container decision-new (max-width: 560px) {
  .src {
    flex-wrap: wrap;
    gap: 2px var(--pn-space-3);
  }

  .src-t {
    flex-basis: calc(100% - 34px);
    white-space: normal;
  }

  .meta {
    padding-left: 26px;
  }

  .lib-filter {
    width: 120px;
  }
}
</style>
