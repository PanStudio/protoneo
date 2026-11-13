<script setup lang="ts">
// Start a decision: the record (one source), the options it weighs, and the
// program that seats the panel. The run starts at once and opens in its console.
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ApiError } from '../../kernel/api/problem'
import type { SourceInfo } from '../../kernel/source/adapters'
import SourceUpload from '../../kernel/source/SourceUpload.vue'
import { useSourcesStore } from '../../kernel/stores/sources'
import PButton from '../../kernel/ui/PButton.vue'
import POwn from '../../kernel/ui/POwn.vue'
import PPage from '../../kernel/ui/PPage.vue'
import { formatWhen } from '../../kernel/ui/status'
import { checkOptions, type OptionDraft } from './api'
import OptionsEditor from './OptionsEditor.vue'
import { useDecisionStore } from './store'

const store = useDecisionStore()
const sources = useSourcesStore()
const router = useRouter()

const sourceId = ref('')
const filter = ref('')
const programId = ref('')
const options = ref<OptionDraft[]>([
  { optionId: 'A', label: '' },
  { optionId: 'B', label: '' },
])
const title = ref('')
const launching = ref(false)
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

watch(
  () => store.programs,
  (list) => {
    if (!programId.value && list.length) programId.value = list[0]!.programId
  },
)

onMounted(() => {
  void sources.load()
  void store.load()
})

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
  <PPage title="New decision" :crumbs="[{ label: 'Decisions', to: '/decision' }]">
    <div class="launch">
      <div class="steps">
        <section class="step">
          <h2><span class="n">1</span>Decision record</h2>
          <SourceUpload :multiple="false" @ready="uploaded" />
          <div v-if="sources.items.length" class="library">
            <div class="lib-head">
              <span class="pn-label">Already uploaded</span>
              <input v-model="filter" class="pn-input lib-filter" type="search" placeholder="Filter" aria-label="Filter uploaded sources" />
            </div>
            <label v-for="s in library.slice(0, 8)" :key="s.sourceId" :class="['pn-choice', 'src', { 'is-selected': sourceId === s.sourceId }]">
              <input v-model="sourceId" type="radio" name="record" :value="s.sourceId" />
              <span class="src-t">{{ s.title }}</span>
              <span class="pn-faint">{{ s.kind || s.mime }} · {{ formatWhen(s.createdAt) }}</span>
            </label>
          </div>
        </section>
        <section class="step">
          <h2><span class="n">2</span>Options</h2>
          <p class="pn-faint note">List every option the record considers, including the one it chose. Use the record's own names in the labels.</p>
          <OptionsEditor v-model="options" :disabled="launching" />
        </section>
        <section class="step">
          <h2><span class="n">3</span>Program</h2>
          <label v-for="p in store.programs" :key="p.programId" :class="['pn-choice', { 'is-selected': programId === p.programId }]">
            <input v-model="programId" type="radio" name="program" :value="p.programId" />
            <span class="col">
              <b>{{ p.name }}</b>
              <span class="pn-faint">{{ p.description }}</span>
              <span class="pn-faint">{{ p.assessors.map((a) => a.displayRole).join(', ') }}, an advocate per option, {{ p.adjudicator?.displayRole ?? 'a judge' }}</span>
            </span>
          </label>
        </section>
      </div>
      <aside class="summary">
        <POwn by="you" label="Yours · decision setup" class="card">
          <label class="f">
            <span>Title</span>
            <input v-model="title" class="pn-input" :placeholder="chosen?.title ?? 'The record title'" />
          </label>
          <dl>
            <dt>Record</dt>
            <dd>{{ chosen?.title ?? 'None chosen' }}</dd>
            <dt>Options</dt>
            <dd class="pn-mono">{{ options.filter((o) => o.optionId.trim()).map((o) => o.optionId.trim()).join(', ') || 'None' }}</dd>
            <dt>Panel</dt>
            <dd v-if="program" class="pn-num">{{ seats }} seats: {{ program.assessors.length }} assessors, {{ options.length }} advocates, 1 judge</dd>
            <dd v-else class="pn-faint">Choose a program</dd>
          </dl>
          <div v-if="failure" class="fail" role="alert">
            <p>{{ failure.message }}</p>
            <ul v-if="failure.details.length">
              <li v-for="(d, i) in failure.details" :key="i">{{ d }}</li>
            </ul>
          </div>
          <PButton variant="primary" size="lg" icon="play" :disabled="!canLaunch" :loading="launching" @click="start">
            Start decision
          </PButton>
        </POwn>
      </aside>
    </div>
  </PPage>
</template>

<style scoped>
.launch {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 340px;
  gap: 40px;
  align-items: start;
}

.steps {
  display: flex;
  flex-direction: column;
  gap: 36px;
  min-width: 0;
}

.step {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

h2 {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: var(--pn-text-lg);
  padding-bottom: 8px;
  border-bottom: 1px solid var(--pn-border-strong);
}

.n {
  display: grid;
  place-items: center;
  width: 28px;
  height: 28px;
  background: var(--pn-text);
  color: var(--pn-on-strong);
  font: 600 var(--pn-text-xs) var(--pn-font-mono);
}

.library {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.lib-head {
  display: flex;
  align-items: center;
  gap: 10px;
  margin: 6px 0 2px;
}

.lib-filter {
  width: 180px;
  margin-left: auto;
}

.src {
  display: flex;
  gap: 10px;
  align-items: baseline;
}

.src-t {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.col {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.note {
  font-size: 13px;
  margin: 0;
}

.summary {
  position: sticky;
  top: 16px;
}

.card {
  padding: var(--pn-space-4) var(--pn-space-4) var(--pn-space-4) calc(var(--pn-rule-own) + var(--pn-space-3));
  border: 1px solid var(--pn-border);
  background: var(--pn-surface);
}

.card :deep(.body) {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.f {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: 13px;
}

dl {
  display: grid;
  grid-template-columns: max-content minmax(0, 1fr);
  gap: 6px 12px;
  margin: 0;
  font-size: 13px;
}

dt {
  color: var(--pn-text-muted);
}

dd {
  margin: 0;
  overflow-wrap: anywhere;
}

.pn-mono {
  font-size: var(--pn-text-xs);
}

.fail {
  color: var(--pn-danger);
  font-size: 13px;
}

.fail p,
.fail ul {
  margin: 0;
}

.fail ul {
  padding-left: 1.2em;
}

@media (max-width: 1000px) {
  .launch {
    grid-template-columns: minmax(0, 1fr);
  }

  .summary {
    position: static;
  }
}
</style>
