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
    <div class="pn-flow">
      <div class="pn-steps">
        <section class="pn-step">
          <h2><span class="pn-step-n">1</span>Decision record</h2>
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
        <section class="pn-step">
          <h2><span class="pn-step-n">2</span>Options</h2>
          <p>List every option the record considers, including the one it chose. Use the record's own names in the labels.</p>
          <OptionsEditor v-model="options" :disabled="launching" />
        </section>
        <section class="pn-step">
          <h2><span class="pn-step-n">3</span>Program</h2>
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
      <POwn by="you" label="Your choices" class="pn-slip">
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
    </div>
  </PPage>
</template>

<style scoped>
.library {
  display: flex;
  flex-direction: column;
  gap: 6px;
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

/* A source's own title is the paper's words. */
.src-t {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-family: var(--pn-font-source);
  font-size: var(--pn-text-md);
}

.src .pn-faint {
  font-size: var(--pn-text-xs);
}

@media (max-width: 600px) {
  .src {
    flex-wrap: wrap;
    gap: 2px 10px;
  }

  .src-t {
    flex-basis: calc(100% - 34px);
    white-space: normal;
    display: -webkit-box;
    -webkit-line-clamp: 2;
    -webkit-box-orient: vertical;
  }

  .src .pn-faint {
    padding-left: 26px;
  }
}

.col {
  display: flex;
  flex-direction: column;
  gap: 2px;
  font-size: var(--pn-text-sm);
}

.col b {
  font-size: var(--pn-text-md);
}

.f {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: var(--pn-text-sm);
  font-weight: 500;
}

.pn-mono {
  font-size: var(--pn-text-xs);
}

.fail {
  color: var(--pn-danger);
  font-size: var(--pn-text-sm);
}

.fail p,
.fail ul {
  margin: 0;
}

.fail ul {
  padding-left: 1.2em;
}
</style>
