<script setup lang="ts">
// Import a venue's program from its review form and call for papers. The
// server reads the form with a model and returns a draft that someone must
// check against its evidence and confirm before any review can use it.
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ApiError } from '../../../kernel/api/problem'
import PButton from '../../../kernel/ui/PButton.vue'
import PEmpty from '../../../kernel/ui/PEmpty.vue'
import PField from '../../../kernel/ui/PField.vue'
import PPage from '../../../kernel/ui/PPage.vue'
import PStatus from '../../../kernel/ui/PStatus.vue'
import { formatDuration } from '../../../kernel/ui/status'
import { baseLine, importProblems, programIdProblem, type ImportProblems } from './importing'
import { useProgramsStore } from './store'

const programs = useProgramsStore()
const router = useRouter()

const programId = ref('')
const name = ref('')
const formText = ref('')
const formFile = ref<string | null>(null)
const cfpText = ref('')
const base = ref('adaptive_venue')
const touched = ref(false)
const fileInput = ref<HTMLInputElement | null>(null)
const busy = ref(false)
const elapsed = ref(0)
const problems = ref<ImportProblems>({ fields: {}, general: null })
let timer: ReturnType<typeof setInterval> | undefined

const bases = computed(() => programs.all.filter((p) => p.source === 'built_in' && p.kind === 'venue'))
const idProblem = computed(() => programIdProblem(programId.value, programs.all.map((p) => p.program_id)))
const canSubmit = computed(() => !idProblem.value && formText.value.trim().length > 0 && !busy.value)

async function readForm(e: Event): Promise<void> {
  const input = e.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  formText.value = await file.text()
  formFile.value = file.name
  problems.value = { ...problems.value, fields: { ...problems.value.fields, form_text: undefined } }
  input.value = ''
}

async function submit(): Promise<void> {
  touched.value = true
  if (!canSubmit.value) return
  busy.value = true
  problems.value = { fields: {}, general: null }
  elapsed.value = 0
  timer = setInterval(() => elapsed.value++, 1000)
  try {
    const p = await programs.importProgram({
      program_id: programId.value,
      form_text: formText.value,
      base: base.value,
      ...(cfpText.value.trim() ? { cfp_text: cfpText.value } : {}),
      ...(name.value.trim() ? { name: name.value.trim() } : {}),
    })
    await router.push({ name: 'review-program', params: { programId: p.program_id } })
  } catch (cause) {
    problems.value = cause instanceof ApiError ? importProblems(cause) : { fields: {}, general: String(cause) }
    await nextTick()
    document.querySelector('.import [role="alert"]')?.scrollIntoView({ block: 'center', behavior: 'smooth' })
  } finally {
    clearInterval(timer)
    busy.value = false
  }
}

onMounted(() => void (programs.all.length ? null : programs.list()))
onBeforeUnmount(() => clearInterval(timer))
</script>

<template>
  <PPage title="Import a program" :crumbs="[{ label: 'Programs', to: '/review/programs' }]">
    <template #meta>Turn a venue's review form and call for papers into a program. You check the draft against the form before anyone can use it.</template>
    <form class="import" novalidate @submit.prevent="submit">
      <PEmpty v-if="problems.general" title="The import did not finish" tone="bad" icon="alert">{{ problems.general }}</PEmpty>

      <section>
        <h2>Program</h2>
        <div class="row">
          <PField v-slot="{ id }" label="Program id" hint="Lowercase letters, digits and underscores, for example venuex27." :error="problems.fields.program_id ?? (touched || programId ? idProblem : null)">
            <input :id="id" v-model.trim="programId" class="pn-input pn-mono" autocomplete="off" spellcheck="false" :disabled="busy" />
          </PField>
          <PField v-slot="{ id }" label="Name" optional hint="Defaults to the venue name the form or CFP states." :error="problems.fields.name">
            <input :id="id" v-model="name" class="pn-input" maxlength="120" :disabled="busy" />
          </PField>
        </div>
      </section>

      <section>
        <h2>Review form</h2>
        <p class="pn-muted lead">The offline review form the venue gives its reviewers, as text. Each question becomes a criterion the panel decides, a report section, or a field left to the human reviewer.</p>
        <div class="file">
          <input ref="fileInput" type="file" accept=".txt,text/plain" class="pn-sr-only" tabindex="-1" aria-hidden="true" @change="readForm" />
          <PButton icon="upload" :disabled="busy" @click="fileInput?.click()">Choose a text file</PButton>
          <span class="pn-faint">{{ formFile ? `Loaded ${formFile}` : 'or paste the form below' }}<template v-if="formText"> · {{ formText.length.toLocaleString() }} characters</template></span>
        </div>
        <PField v-slot="{ id }" label="Form text" :error="problems.fields.form_text ?? (touched && !formText.trim() ? 'Add the review form.' : null)">
          <textarea :id="id" v-model="formText" class="pn-input mono-area" rows="10" spellcheck="false" :disabled="busy" />
        </PField>
      </section>

      <section>
        <h2>Call for papers</h2>
        <p class="pn-muted lead">Paste the call's text. The import reads the page limit, anonymity and reference rules, topics and what the committee assesses. Fetching a CFP by URL is available from the command line only.</p>
        <PField v-slot="{ id }" label="CFP text" optional :error="problems.fields.cfp_text">
          <textarea :id="id" v-model="cfpText" class="pn-input" rows="8" :disabled="busy" />
        </PField>
      </section>

      <section>
        <h2>Panel and deliberation</h2>
        <p class="pn-muted lead">The import keeps the venue's criteria and takes the panel and protocol from a built-in program.</p>
        <p v-if="problems.fields.base" class="bad" role="alert">{{ problems.fields.base }}</p>
        <div class="bases">
          <label v-for="b in bases" :key="b.program_id" :class="['pn-choice', { 'is-selected': base === b.program_id }]">
            <input v-model="base" type="radio" :value="b.program_id" name="base" :disabled="busy" />
            <span class="col"><b>{{ b.name }}</b><span class="pn-muted">{{ baseLine(b) }}</span></span>
          </label>
        </div>
      </section>

      <div class="go">
        <PButton variant="primary" size="lg" type="submit" icon="upload" :loading="busy" :disabled="busy">Import as draft</PButton>
        <p v-if="busy" class="progress" role="status">
          <PStatus status="running" :label="`Reading the form with a model, ${formatDuration(elapsed)}`" />
          <span class="pn-faint">This usually takes under a minute. Keep this page open.</span>
        </p>
      </div>
    </form>
  </PPage>
</template>

<style scoped>
.import {
  display: flex;
  flex-direction: column;
  gap: 32px;
  max-width: 1000px;
}

section {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

h2 {
  font-size: var(--pn-text-lg);
  padding-bottom: 8px;
  border-bottom: 2px solid var(--pn-text);
}

.lead {
  font-size: var(--pn-text-sm);
  max-width: var(--pn-reading-measure);
}

.row {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
}

.file {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
  font-size: var(--pn-text-sm);
}

.mono-area {
  font-family: var(--pn-font-mono);
  font-size: var(--pn-text-sm);
}

.bases {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(300px, 1fr));
  gap: 12px;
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

.go {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 16px;
}

.progress {
  display: flex;
  flex-direction: column;
  gap: 2px;
  font-size: var(--pn-text-sm);
}

.bad {
  padding: 8px 12px;
  font-size: var(--pn-text-sm);
  border: 1px solid var(--pn-danger);
  background: var(--pn-danger-soft);
  color: var(--pn-danger);
}

@media (max-width: 700px) {
  .row {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
