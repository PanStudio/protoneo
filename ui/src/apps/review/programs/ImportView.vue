<script setup lang="ts">
// Import a venue's program from its review form and call for papers. The
// server reads the form with a model and returns a draft that someone must
// check against its evidence and confirm before any review can use it.
import { computed, nextTick, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ApiError } from '../../../kernel/api/problem'
import PButton from '../../../kernel/ui/PButton.vue'
import PDecision from '../../../kernel/ui/PDecision.vue'
import PField from '../../../kernel/ui/PField.vue'
import PPage from '../../../kernel/ui/PPage.vue'
import PStepHead from '../../../kernel/ui/PStepHead.vue'
import PWorking from '../../../kernel/ui/PWorking.vue'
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
const since = ref<string | null>(null)
const problems = ref<ImportProblems>({ fields: {}, general: null })

const bases = computed(() => programs.all.filter((p) => p.source === 'built_in' && p.kind === 'venue'))
const baseName = computed(() => bases.value.find((b) => b.program_id === base.value)?.name ?? base.value)
const idProblem = computed(() => programIdProblem(programId.value, programs.all.map((p) => p.program_id)))
const urlProblem = computed(() => (cfpMode.value === 'url' ? cfpUrlProblem(cfpUrl.value.trim()) : null))
const canSubmit = computed(() => !idProblem.value && !urlProblem.value && formText.value.trim().length > 0 && !busy.value)
const fetching = computed(() => cfpMode.value === 'url' && !!cfpUrl.value.trim())
const cfpGiven = computed(() => (cfpMode.value === 'url' ? cfpUrl.value.trim() : cfpText.value.trim()).length > 0)
const missing = computed(() => {
  const list: string[] = []
  if (idProblem.value) list.push('a program id')
  if (!formText.value.trim()) list.push('the review form')
  if (urlProblem.value) list.push('a valid call for papers address')
  return list
})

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
  since.value = new Date().toISOString()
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
</script>

<template>
  <PPage title="Import a program" :crumbs="[{ label: 'Programs', to: '/review/programs' }]">
    <template #meta>Turn a venue's review form and call for papers into a program. A model drafts it; you check the draft against the form before anyone can use it.</template>
    <form class="import" novalidate @submit.prevent="submit">
      <p v-if="problems.general" class="general" role="alert"><b>The import did not finish.</b> {{ problems.general }}</p>

      <ol class="guide">
        <li class="step">
          <PStepHead title="Name the program" :step="1" :of="4">The id is how reviews and links refer to it; it cannot change later.</PStepHead>
          <div class="body pair">
            <PField v-slot="{ id }" label="Program id" hint="Lowercase letters, digits and underscores, for example venuex27." :error="problems.fields.program_id ?? (touched || programId ? idProblem : null)">
              <input :id="id" v-model.trim="programId" class="pn-input pn-mono" autocomplete="off" spellcheck="false" :disabled="busy" />
            </PField>
            <PField v-slot="{ id }" label="Name" optional hint="Defaults to the venue name the form or call states." :error="problems.fields.name">
              <input :id="id" v-model="name" class="pn-input" maxlength="120" :disabled="busy" />
            </PField>
          </div>
        </li>

        <li class="step">
          <PStepHead title="Give the venue's review form" :step="2" :of="4">
            The offline form the venue gives its reviewers, as text. Each question becomes a criterion the panel decides, a report section, or a field you answer yourself.
          </PStepHead>
          <div class="body">
            <div class="file">
              <input ref="fileInput" type="file" accept=".txt,text/plain" class="pn-sr-only" tabindex="-1" aria-hidden="true" @change="readForm" />
              <PButton icon="upload" :disabled="busy" @click="fileInput?.click()">Choose a text file</PButton>
              <span class="pn-faint">{{ formFile ? `Loaded ${formFile}` : 'or paste the form below' }}<template v-if="formText"> · <span class="pn-num">{{ formText.length.toLocaleString() }}</span> characters</template></span>
            </div>
            <PField v-slot="{ id }" label="Form text" :error="problems.fields.form_text ?? (touched && !formText.trim() ? 'Add the review form.' : null)">
              <textarea :id="id" v-model="formText" class="pn-input source-text" rows="10" spellcheck="false" :disabled="busy" />
            </PField>
          </div>
        </li>

        <li class="step">
          <PStepHead title="Add the call for papers" :step="3" :of="4" status="Optional">
            The import reads its page limit, anonymity and reference rules, topics and what the committee assesses. Give an address and the server fetches it and keeps it as the program's origin.
          </PStepHead>
          <div class="body">
            <div class="modes" role="radiogroup" aria-label="How to give the call for papers">
              <label :class="['pn-choice', { 'is-selected': cfpMode === 'text' }]"><input v-model="cfpMode" type="radio" value="text" name="cfp" :disabled="busy" /><b>Paste text</b></label>
              <label :class="['pn-choice', { 'is-selected': cfpMode === 'url' }]"><input v-model="cfpMode" type="radio" value="url" name="cfp" :disabled="busy" /><b>From a web address</b></label>
            </div>
            <PField v-if="cfpMode === 'text'" v-slot="{ id }" label="Call for papers text" optional :error="problems.fields.cfp_text ?? problems.fields.cfp_url">
              <textarea :id="id" v-model="cfpText" class="pn-input source-text" rows="8" :disabled="busy" />
            </PField>
            <PField v-else v-slot="{ id }" label="Call for papers address" optional hint="The server fetches this page when you import." :error="problems.fields.cfp_url ?? problems.fields.cfp_text ?? urlProblem">
              <input :id="id" v-model="cfpUrl" class="pn-input" type="url" inputmode="url" placeholder="https://" spellcheck="false" autocomplete="off" :disabled="busy" />
            </PField>
          </div>
        </li>

        <li class="step">
          <PStepHead title="Choose the panel and how it deliberates" :step="4" :of="4">
            The import keeps the venue's criteria and takes its seats and protocol from a built-in program. You can change both on the draft.
          </PStepHead>
          <div class="body">
            <p v-if="problems.fields.base" class="bad" role="alert">{{ problems.fields.base }}</p>
            <div class="bases" role="radiogroup" aria-label="Built-in program to take the panel from">
              <label v-for="b in bases" :key="b.program_id" :class="['pn-choice', { 'is-selected': base === b.program_id }]">
                <input v-model="base" type="radio" :value="b.program_id" name="base" :disabled="busy" />
                <span class="col"><b>{{ b.name }}</b><span class="pn-muted">{{ baseLine(b) }}</span></span>
              </label>
            </div>
          </div>
        </li>
      </ol>

      <PDecision
        :state="busy ? 'working' : 'waiting'"
        :title="busy ? 'The form reader is drafting the program' : `Import a draft of ${name.trim() || programId || 'the program'}`"
        :eyebrow="busy ? undefined : missing.length ? `Still needed: ${missing.join(', ')}` : undefined"
      >
        <PWorking
          v-if="busy" :label="fetching ? 'Fetching the call and reading the form' : 'Reading the form'" :since="since"
          phase="Keep this page open"
        />
        <template v-else>
          A model reads the form{{ cfpGiven ? ' and the call' : '' }} and drafts the criteria with the quotes it stands on, on the {{ baseName }} panel.
          Nothing is used until you check the draft and confirm it.
        </template>
        <template #primary>
          <PButton variant="primary" size="lg" type="submit" icon="upload" :loading="busy" :disabled="!canSubmit">Import a draft</PButton>
        </template>
      </PDecision>
    </form>
  </PPage>
</template>

<style scoped>
/* Four steps of yours, each under a strong rule, then the one decision that
   hands the form to the reader. */
.import {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-6);
  max-width: 920px;
  container: import / inline-size;
}

.general {
  margin: 0;
  padding: var(--pn-space-3) var(--pn-space-4);
  border-left: 2px solid var(--pn-danger);
  background: var(--pn-danger-soft);
  color: var(--pn-text);
  font-size: var(--pn-text-sm);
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

.pair {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: var(--pn-space-4);
}

.file {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--pn-space-3);
  font-size: var(--pn-text-sm);
}

/* The venue's own words, in the source face. */
.source-text {
  font-family: var(--pn-font-source);
  font-size: var(--pn-text-source);
  line-height: var(--pn-source-lead);
}

.modes {
  display: flex;
  flex-wrap: wrap;
  gap: var(--pn-space-3);
}

.modes .pn-choice {
  align-items: center;
  flex: 1 1 200px;
  max-width: 320px;
}

.bases {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
  gap: var(--pn-space-3);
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

.bad {
  margin: 0;
  padding: var(--pn-space-2) var(--pn-space-3);
  border-left: 2px solid var(--pn-danger);
  background: var(--pn-danger-soft);
  font-size: var(--pn-text-sm);
}

@container import (max-width: 640px) {
  .pair {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
