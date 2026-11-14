<script setup lang="ts">
// The files of one submission, uploaded under the chosen program and checked
// for compliance before any panel reads them. The first file is the main
// document. The files stay in memory so a change of program can recheck them.
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { ApiError } from '../../../kernel/api/problem'
import { ACCEPTED_EXTENSIONS, isAccepted } from '../../../kernel/stores/sources'
import PButton from '../../../kernel/ui/PButton.vue'
import PIcon from '../../../kernel/ui/PIcon.vue'
import PProgress from '../../../kernel/ui/PProgress.vue'
import PStatus from '../../../kernel/ui/PStatus.vue'
import type { PaperAnalysis } from '../api'
import CompliancePanel from './CompliancePanel.vue'
import IntakeProgress from './IntakeProgress.vue'
import { intakeState, useIntakeStore, type SubmissionView } from './submissions'

const props = defineProps<{ programId: string; programName: string; restoreId?: string | null }>()
const view = defineModel<SubmissionView | null>({ required: true })
const analysis = defineModel<PaperAnalysis | null>('analysis', { required: true })
const intake = useIntakeStore()

const files = ref<File[]>([])
const rejected = ref<string | null>(null)
const failure = ref<string | null>(null)
const busy = ref(false)
const over = ref(false)
let generation = 0

const state = computed(() => (view.value ? intakeState(view.value) : null))
const stale = computed(() => !!view.value && view.value.submission.program_id !== props.programId)

function take(list: FileList | null | undefined): void {
  const all = Array.from(list ?? [])
  const bad = all.filter((f) => !isAccepted(f.name))
  rejected.value = bad.length ? `${bad.map((f) => f.name).join(', ')}: not a supported file. Use ${ACCEPTED_EXTENSIONS.join(', ')}.` : null
  files.value = [...files.value, ...all.filter((f) => isAccepted(f.name))]
  reset()
}

function makeMain(i: number): void {
  files.value = [files.value[i]!, ...files.value.filter((_, j) => j !== i)]
  reset()
}

function remove(i: number): void {
  files.value = files.value.filter((_, j) => j !== i)
  reset()
}

function reset(): void {
  generation++
  busy.value = false
  view.value = null
  analysis.value = null
  failure.value = null
}

async function check(): Promise<void> {
  if (!files.value.length || !props.programId) return
  const mine = ++generation
  busy.value = true
  failure.value = null
  view.value = null
  try {
    const first = await intake.upload(props.programId, files.value)
    if (mine !== generation) return
    view.value = first
    await intake.follow(first, (v) => mine === generation && (view.value = v), () => mine !== generation)
  } catch (cause) {
    if (mine === generation) failure.value = cause instanceof ApiError ? (cause.detail ?? cause.message) : String(cause)
  } finally {
    if (mine === generation) busy.value = false
  }
}

/** Reopens a submission from the URL, so leaving to read a finding loses nothing. */
async function restore(id: string): Promise<void> {
  const mine = ++generation
  try {
    const v = await intake.get(id)
    if (mine !== generation) return
    view.value = v
    await intake.follow(v, (x) => mine === generation && (view.value = x), () => mine !== generation)
  } catch (cause) {
    if (mine === generation) failure.value = cause instanceof ApiError ? (cause.detail ?? cause.message) : String(cause)
  }
}

watch(() => props.programId, () => (failure.value = null))
onMounted(() => props.restoreId && !view.value && void restore(props.restoreId))
onBeforeUnmount(() => generation++)
</script>

<template>
  <div class="intake">
    <label :class="['zone', { over }]" @dragover.prevent="over = true" @dragleave="over = false" @drop.prevent="over = false; take($event.dataTransfer?.files)">
      <input type="file" multiple :accept="ACCEPTED_EXTENSIONS.join(',')" class="pn-sr-only" @change="take(($event.target as HTMLInputElement).files); ($event.target as HTMLInputElement).value = ''" />
      <PIcon name="upload" :size="20" />
      <span class="big">Drop the submission files here, or <span class="link">choose files</span></span>
      <span class="pn-faint">The main document first, then any supplementary files. PDF, Markdown, text, LaTeX .tex or a project .zip.</span>
    </label>
    <p v-if="rejected" class="bad" role="alert">{{ rejected }}</p>

    <ol v-if="files.length" class="files">
      <li v-for="(f, i) in files" :key="`${f.name}-${i}`" class="file">
        <span class="name">{{ f.name }}</span>
        <span v-if="i === 0" class="pn-label main">Main document</span>
        <PButton v-else size="sm" variant="ghost" @click="makeMain(i)">Make main</PButton>
        <PButton size="sm" variant="ghost" icon="close" :label="`Remove ${f.name}`" @click="remove(i)" />
      </li>
    </ol>

    <div v-if="files.length" class="go">
      <PButton icon="check" :loading="busy" :disabled="!programId" @click="check">
        {{ !programId ? 'Choose a program first' : view && stale ? `Check again for ${programName}` : view ? 'Check again' : 'Upload and check' }}
      </PButton>
    </div>

    <p v-if="failure" class="bad" role="alert">{{ failure }}</p>
    <p v-if="view && !files.length" class="pn-muted restored">Submission <b>{{ view.submission.title }}</b>, {{ view.sources.length }} {{ view.sources.length === 1 ? 'file' : 'files' }}, uploaded earlier. Add files above to replace it.</p>
    <p v-if="view && stale" class="warn">These files were checked against another program. {{ files.length ? `Check them again for ${programName}` : 'Upload them again for this program' }} before you start.</p>

    <IntakeProgress v-if="view" v-model:analysis="analysis" :view="view" />
    <RouterLink v-if="view && state?.kind !== 'failed'" class="open-paper" :to="{ name: 'review-submission', params: { submissionId: view.submission.submission_id } }">Open the paper</RouterLink>

    <template v-if="view && state">
      <!-- The rail above tells one file's reading; the list is for several. -->
      <div v-if="state.kind === 'parsing' && state.total > 1" class="progress">
        <PProgress label="Files ready" :done="state.done" :total="state.total" />
        <ul class="srcs">
          <li v-for="s in view.sources" :key="s.source_id"><PStatus :status="s.status" /> <span>{{ s.title || s.source_id }}</span></li>
        </ul>
      </div>
      <p v-else-if="state.kind === 'failed'" class="bad" role="alert">
        <template v-for="f in state.files" :key="f.title">Could not read {{ f.title }}. {{ f.why }} </template>
        Remove or replace {{ state.files.length === 1 ? 'the file' : 'those files' }} and check again.
      </p>
      <CompliancePanel v-else-if="view.compliance" :result="view.compliance" :sources="view.sources" />
    </template>
  </div>
</template>

<style scoped>
.open-paper {
  align-self: flex-start;
  font-size: var(--pn-text-sm);
}

.intake {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

/* The drop zone is a blank page waiting on the desk. */
.zone {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  padding: 34px 20px;
  border: 1.5px dashed var(--pn-border-control);
  border-radius: var(--pn-radius-md);
  background: var(--pn-surface);
  text-align: center;
  cursor: pointer;
  font-size: var(--pn-text-sm);
  transition:
    border-color var(--pn-dur-1) var(--pn-ease),
    background var(--pn-dur-1) var(--pn-ease);
}

/* The files are yours to give: the page takes an ink edge as they arrive. */
.zone.over,
.zone:hover {
  border-color: var(--pn-ink);
  background: var(--pn-ink-ground);
}

.zone.over {
  border-style: solid;
}

.zone:focus-within {
  outline: 2px solid var(--pn-ink);
  outline-offset: 2px;
}

.big {
  font-size: var(--pn-text-md);
  font-weight: 500;
}

.link {
  color: var(--pn-ink);
  text-decoration: underline;
}

.files {
  list-style: none;
  margin: 0;
  padding: 0;
}

.files {
  border: 1px solid var(--pn-border);
  border-radius: var(--pn-radius-md);
  background: var(--pn-surface);
}

.file {
  display: flex;
  align-items: center;
  gap: 10px;
  min-height: 44px;
  padding-inline: var(--pn-space-3) var(--pn-space-2);
  font-size: var(--pn-text-sm);
}

.file + .file {
  border-top: 1px solid var(--pn-border);
}

.name {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-weight: 500;
}

.main {
  color: var(--pn-text-muted);
}

.go {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: flex-end;
  gap: 12px;
}

.restored {
  font-size: var(--pn-text-sm);
}

.progress {
  display: flex;
  flex-direction: column;
  gap: 6px;
  font-size: var(--pn-text-sm);
}

.srcs {
  list-style: none;
  margin: 0;
  padding: 0 0 0 4px;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.srcs li {
  display: flex;
  gap: 8px;
}

.warn,
.bad {
  padding: 8px 12px;
  border-radius: var(--pn-radius);
  font-size: var(--pn-text-sm);
  line-height: 1.45;
}

.warn {
  background: var(--pn-warn-soft);
}

.bad {
  background: var(--pn-danger-soft);
  color: var(--pn-danger);
}
</style>
