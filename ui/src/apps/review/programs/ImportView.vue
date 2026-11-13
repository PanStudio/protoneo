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
import PProgress from '../../../kernel/ui/PProgress.vue'
import { formatDuration } from '../../../kernel/ui/status'
import { baseLine, cfpUrlProblem, importProblems, programIdProblem, type ImportProblems } from './importing'
import { useProgramsStore } from './store'

const programs = useProgramsStore()
const router = useRouter()

const programId = ref('')
const name = ref('')
const formText = ref('')
const formFile = ref<string | null>(null)
const cfpText = ref('')
const cfpMode = ref<'text' | 'url'>('text')
const cfpUrl = ref('')
const base = ref('adaptive_venue')
const touched = ref(false)
const fileInput = ref<HTMLInputElement | null>(null)
const busy = ref(false)
const elapsed = ref(0)
const problems = ref<ImportProblems>({ fields: {}, general: null })
let timer: ReturnType<typeof setInterval> | undefined

const bases = computed(() => programs.all.filter((p) => p.source === 'built_in' && p.kind === 'venue'))
const idProblem = computed(() => programIdProblem(programId.value, programs.all.map((p) => p.program_id)))
const urlProblem = computed(() => (cfpMode.value === 'url' ? cfpUrlProblem(cfpUrl.value.trim()) : null))
const canSubmit = computed(() => !idProblem.value && !urlProblem.value && formText.value.trim().length > 0 && !busy.value)

async function readForm(e: Event): Promise<void> {
  const input = e.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  try {
    formText.value = await file.text()
    formFile.value = file.name
    problems.value = { ...problems.value, fields: { ...problems.value.fields, form_text: undefined } }
  } catch (cause) {
    problems.value = { ...problems.value, fields: { ...problems.value.fields, form_text: `Could not read ${file.name}: ${String(cause)}` } }
  }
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
      ...(cfpMode.value === 'text' && cfpText.value.trim() ? { cfp_text: cfpText.value } : {}),
      ...(cfpMode.value === 'url' && cfpUrl.value.trim() ? { cfp_url: cfpUrl.value.trim() } : {}),
      ...(name.value.trim() ? { name: name.value.trim() } : {}),
    })
    await router.push({ name: 'review-program', params: { programId: p.program_id } })
  } catch (cause) {
    problems.value = cause instanceof ApiError ? importProblems(cause) : { fields: {}, general: String(cause) }
    if (cause instanceof ApiError && cause.status >= 500 && cfpMode.value === 'url' && cfpUrl.value.trim() && !problems.value.fields.cfp_url)
      problems.value.fields.cfp_url = 'The server may not have reached this address. Try again, or paste the call\'s text instead.'
    await nextTick()
    document.querySelector('.import [role="alert"]')?.scrollIntoView({ block: 'center', behavior: 'smooth' })
  } finally {
    clearInterval(timer)
    busy.value = false
  }
}

onMounted(async () => {
  try {
    if (!programs.all.length) await programs.list()
  } catch (cause) {
    problems.value = { fields: {}, general: cause instanceof ApiError ? cause.detail ?? cause.message : String(cause) }
  }
})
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
          <textarea :id="id" v-model="formText" class="pn-input source-text" rows="10" spellcheck="false" :disabled="busy" />
        </PField>
      </section>

      <section>
        <h2>Call for papers</h2>
        <p class="pn-muted lead">The import reads the page limit, anonymity and reference rules, topics and what the committee assesses. Paste the call's text, or give its address and the server fetches it and keeps the address as the program's origin.</p>
        <div class="modes" role="radiogroup" aria-label="How to give the call for papers">
          <label :class="['pn-choice', { 'is-selected': cfpMode === 'text' }]"><input v-model="cfpMode" type="radio" value="text" name="cfp" :disabled="busy" /><b>Paste text</b></label>
          <label :class="['pn-choice', { 'is-selected': cfpMode === 'url' }]"><input v-model="cfpMode" type="radio" value="url" name="cfp" :disabled="busy" /><b>From a web address</b></label>
        </div>
        <PField v-if="cfpMode === 'text'" v-slot="{ id }" label="CFP text" optional :error="problems.fields.cfp_text ?? problems.fields.cfp_url">
          <textarea :id="id" v-model="cfpText" class="pn-input source-text" rows="8" :disabled="busy" />
        </PField>
        <PField v-else v-slot="{ id }" label="CFP address" optional hint="The server fetches this page when you import." :error="problems.fields.cfp_url ?? problems.fields.cfp_text ?? urlProblem">
          <input :id="id" v-model="cfpUrl" class="pn-input" type="url" inputmode="url" placeholder="https://" spellcheck="false" autocomplete="off" :disabled="busy" />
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
        <PButton variant="primary" size="lg" type="submit" icon="upload" :loading="busy" :disabled="!canSubmit">Import a draft</PButton>
        <PProgress v-if="busy" class="progress" :label="`${cfpMode === 'url' && cfpUrl.trim() ? 'Fetching the call and reading' : 'Reading'} the form`" :elapsed="formatDuration(elapsed)" current="Keep this page open. You can check the draft next." />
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
  border-bottom: 1px solid var(--pn-border-strong);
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

.source-text {
  font-family: var(--pn-font-source);
  font-size: var(--pn-text-source);
  line-height: var(--pn-source-lead);
}

.modes {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
}

.modes .pn-choice {
  align-items: center;
  flex: 1 1 200px;
  max-width: 320px;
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
  flex: 1 1 280px;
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
