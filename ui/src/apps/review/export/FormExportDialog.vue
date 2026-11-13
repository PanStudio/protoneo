<script setup lang="ts">
// Fills the venue's offline review file from this review: ratings from the
// panel's ledger decisions, text from the reviewer report, and the questions
// only the reviewer can answer. The result is an advisory draft.
import { computed, ref } from 'vue'
import { useToastsStore } from '../../../kernel/stores/toasts'
import PButton from '../../../kernel/ui/PButton.vue'
import PDialog from '../../../kernel/ui/PDialog.vue'
import PIcon from '../../../kernel/ui/PIcon.vue'
import type { Job } from '../api'
import FormFieldRow from './FormFieldRow.vue'
import { lastForm } from './model'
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
        <PIcon name="alert" :size="16" />
        <span>The filled file is an advisory draft. You are the reviewer of record: read every answer and change what you disagree with before you upload it to the venue.</span>
      </p>

      <section class="step">
        <h3>Offline review file</h3>
        <p class="hint">The file the venue lets you download for offline reviewing. It is read in this browser and sent only to this ProtoNeo server.</p>
        <div class="row">
          <label class="file">
            <input type="file" accept=".txt,text/plain" aria-label="Offline review file" @change="pickFile" />
            <PIcon name="upload" :size="15" />
            <span>{{ form.fileName.value ? 'Choose another file' : 'Choose file' }}</span>
          </label>
          <PButton v-if="previous && form.fileName.value !== previous.name" icon="refresh" @click="form.useFile(previous.name, previous.text)">
            Use {{ previous.name }} again
          </PButton>
          <span v-if="form.fileName.value" class="using">Using <span class="pn-mono">{{ form.fileName.value }}</span></span>
        </div>
      </section>

      <p v-if="form.error.value" class="err" role="alert">{{ form.error.value }}</p>

      <template v-if="preview">
        <section class="step">
          <h3>Submission this review fills</h3>
          <p v-if="suggested && !picking" class="row">
            <span><span class="pn-mono sub">{{ suggested.submission }}</span> {{ suggested.title }}</span>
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
          <div class="answers-head">
            <h3>Answers</h3>
            <ul class="legend" aria-label="Whose answer it is">
              <li><span class="rule panel" aria-hidden="true" />The panel's, from its decisions and the report</li>
              <li><span class="rule you" aria-hidden="true" />Yours</li>
            </ul>
          </div>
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
      <div class="end">
        <p v-if="form.blocked.value.length" class="block" role="status">{{ form.blocked.value.join(' ') }}</p>
        <span class="btns">
          <PButton @click="close">Close</PButton>
          <PButton variant="primary" icon="export" :disabled="form.blocked.value.length > 0 || form.loading.value" :loading="saving" @click="download">Export the form</PButton>
        </span>
      </div>
    </template>
  </PDialog>
</template>

<style scoped>
.body {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-5);
  /* Keeps the footer and its Export button on screen while fields scroll. */
  max-height: calc(100vh - 260px);
  overflow: auto;
  margin: -4px -8px;
  padding: 4px 8px;
}

.advisory {
  display: flex;
  gap: 10px;
  padding: 10px 14px;
  border-radius: var(--pn-radius);
  background: var(--pn-warn-soft);
  font-size: var(--pn-text-sm);
  line-height: 1.45;
}

.advisory svg {
  flex: none;
  margin-top: 2px;
  color: var(--pn-warn);
}

.step {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

h3 {
  font-size: var(--pn-text-md);
  font-weight: 600;
}

.hint {
  max-width: 76ch;
  font-size: var(--pn-text-sm);
  line-height: 1.45;
  color: var(--pn-text-muted);
}

.row {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}

.using {
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
}

.sub {
  margin-right: 6px;
  color: var(--pn-text-faint);
}

/* The file input drawn as a button. */
.file {
  position: relative;
  display: inline-flex;
  align-items: center;
  gap: 8px;
  min-height: var(--pn-control-height);
  padding: 0 14px;
  border: 1px solid var(--pn-border-control);
  border-radius: var(--pn-radius);
  background: var(--pn-surface);
  box-shadow: var(--pn-shadow-control);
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
  gap: 6px;
}

.answers-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px 24px;
  flex-wrap: wrap;
}

.legend {
  display: flex;
  gap: 18px;
  flex-wrap: wrap;
  list-style: none;
  margin: 0;
  padding: 0;
  font-size: var(--pn-text-xs);
  color: var(--pn-text-muted);
}

.legend li {
  display: inline-flex;
  align-items: center;
  gap: 8px;
}

.rule {
  width: var(--pn-edge);
  height: 14px;
}

.rule.panel {
  background: var(--pn-hatch);
}

.rule.you {
  background: var(--pn-ink);
}

.fields {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
}

.err {
  color: var(--pn-danger);
  font-size: var(--pn-text-sm);
}

/* The footer wraps: on a phone the reason sits above the buttons. */
.end {
  flex: 1;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: flex-end;
  gap: var(--pn-space-2) var(--pn-space-3);
  min-width: 0;
}

.btns {
  display: flex;
  gap: var(--pn-space-2);
}

/* Why the export is off: a reason, not an error. */
.block {
  flex: 1 1 260px;
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
}
</style>
