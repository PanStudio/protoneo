<script setup lang="ts">
// Fills the venue's offline review file from this review: ratings from the
// panel's ledger decisions, text from the reviewer report, and the questions
// only the reviewer can answer. The result is an advisory draft.
import { computed, ref } from 'vue'
import { useToastsStore } from '../../../kernel/stores/toasts'
import PButton from '../../../kernel/ui/PButton.vue'
import PDialog from '../../../kernel/ui/PDialog.vue'
import type { Job } from '../api'
import FormFieldRow from './FormFieldRow.vue'
import { lastForm, ORIGIN_LABEL } from './model'
import { saveText, useFormExport } from './useFormExport'

const props = defineProps<{ job: Job; programId: string }>()
const emit = defineEmits<{ close: [] }>()
const toasts = useToastsStore()
const open = ref(true)
const saving = ref(false)
const form = useFormExport(props.job.jobId, props.programId)
const previous = lastForm(props.programId)
const preview = computed(() => form.preview.value)
const suggested = computed(() => preview.value?.blocks.find((b) => b.submission === form.submission.value) ?? null)
const picking = ref(false)

async function pickFile(event: Event): Promise<void> {
  const file = (event.target as HTMLInputElement).files?.[0]
  if (file) await form.useFile(file.name, await file.text())
}

async function download(): Promise<void> {
  saving.value = true
  try {
    const filled = await form.fill()
    if (!filled) return
    saveText(filled.filename, filled.text)
    toasts.push(`Saved ${filled.filename}`, 'ok')
  } finally {
    saving.value = false
  }
}

function close(): void {
  open.value = false
  emit('close')
}
</script>

<template>
  <PDialog v-model:open="open" title="Fill the venue's review form" width="880px" @update:open="(v) => !v && close()">
    <div class="body">
      <p class="advisory" role="note">
        The filled file is an advisory draft. You are the reviewer of record: read every answer and change what you disagree with before you upload it to the venue.
      </p>

      <section class="step">
        <span class="pn-label">Offline review file</span>
        <p class="pn-muted">The file the venue lets you download for offline reviewing. It is read in this browser and sent only to this ProtoNeo server.</p>
        <div class="row">
          <label class="file">
            <input type="file" accept=".txt,text/plain" aria-label="Offline review file" @change="pickFile" />
            <span>{{ form.fileName.value ? 'Choose another file' : 'Choose file' }}</span>
          </label>
          <PButton v-if="previous && form.fileName.value !== previous.name" size="sm" icon="refresh" @click="form.useFile(previous.name, previous.text)">
            Use {{ previous.name }} again
          </PButton>
        </div>
        <p v-if="form.fileName.value" class="pn-faint">Using <span class="pn-mono">{{ form.fileName.value }}</span></p>
      </section>

      <p v-if="form.error.value" class="err" role="alert">{{ form.error.value }}</p>

      <template v-if="preview">
        <section class="step">
          <span class="pn-label">Submission this review fills</span>
          <p v-if="suggested && !picking" class="row">
            <span><span class="pn-mono">{{ suggested.submission }}</span> {{ suggested.title }}</span>
            <PButton v-if="preview.blocks.length > 1" size="sm" variant="ghost" @click="picking = true">Change</PButton>
          </p>
          <div v-else class="blocks" role="radiogroup" aria-label="Submission">
            <label v-for="b in preview.blocks" :key="b.submission" class="pn-check">
              <input v-model="form.chosen.value" type="radio" name="block" :value="b.submission" @change="picking = false" />
              <span class="pn-mono">{{ b.submission }}</span>&nbsp;{{ b.title }}
            </label>
          </div>
        </section>

        <section class="step">
          <span class="pn-label">Answers</span>
          <ul class="legend" aria-label="Where answers come from">
            <li class="ledger">{{ ORIGIN_LABEL.ledger }}</li>
            <li class="report">{{ ORIGIN_LABEL.report }}</li>
            <li class="human">{{ ORIGIN_LABEL.human }}</li>
          </ul>
          <ol class="fields">
            <FormFieldRow
              v-for="f in preview.fields"
              :key="f.fieldId"
              :field="f"
              :missing="preview.missing.includes(f.fieldId)"
              :machine="form.machine[f.fieldId] ?? null"
              @answer="(v) => form.answer(f.fieldId, v)"
            />
          </ol>
        </section>
      </template>
    </div>
    <template #footer>
      <p v-if="form.blocked.value.length" class="block" role="status">{{ form.blocked.value.join(' ') }}</p>
      <PButton @click="close">Close</PButton>
      <PButton variant="primary" icon="export" :disabled="form.blocked.value.length > 0 || form.loading.value" :loading="saving" @click="download">Download filled file</PButton>
    </template>
  </PDialog>
</template>

<style scoped>
.body {
  display: flex;
  flex-direction: column;
  gap: 24px;
  /* Keeps the footer and its Download button on screen while fields scroll. */
  max-height: calc(100vh - 260px);
  overflow: auto;
  margin: -4px -8px;
  padding: 4px 8px;
}

.advisory {
  padding: 10px 14px;
  border: 1px solid var(--pn-warn);
  background: var(--pn-warn-soft);
  color: var(--pn-warn);
  font-size: var(--pn-text-sm);
}

.step {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.row {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}

.file {
  position: relative;
  display: inline-flex;
  align-items: center;
  min-height: var(--pn-control-height);
  padding: 0 14px;
  border: 1px solid var(--pn-border-strong);
  background: var(--pn-surface);
  font-size: var(--pn-text-sm);
  font-weight: 500;
  cursor: pointer;
}

.file:hover {
  background: var(--pn-surface-muted);
}

.file:focus-within {
  outline: 2px solid var(--pn-accent);
  outline-offset: 2px;
}

.file input {
  position: absolute;
  inset: 0;
  opacity: 0;
  cursor: pointer;
}

.blocks {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.legend {
  display: flex;
  gap: 18px;
  flex-wrap: wrap;
  list-style: none;
  margin: 0;
  padding: 0;
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
}

.legend li {
  padding-left: 10px;
  border-left: 3px solid;
}

.legend .ledger {
  border-color: var(--pn-accent);
}

.legend .report {
  border-color: var(--pn-border-strong);
}

.legend .human {
  border-color: var(--pn-text);
}

.fields {
  list-style: none;
  margin: 0;
  padding: 0;
}

.err,
.block {
  color: var(--pn-danger);
  font-size: var(--pn-text-sm);
}

.block {
  flex: 1 1 260px;
}

</style>
