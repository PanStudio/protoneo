<script setup lang="ts">
// One program: its rubric, panel, deliberation and privacy. Custom programs
// are edited in place and validated by the server; built-ins are cloned.
import { computed, onMounted, ref, shallowRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ApiError } from '../../../kernel/api/problem'
import { useSystemStore } from '../../../kernel/stores/system'
import { useToastsStore } from '../../../kernel/stores/toasts'
import PBadge from '../../../kernel/ui/PBadge.vue'
import PButton from '../../../kernel/ui/PButton.vue'
import PEmpty from '../../../kernel/ui/PEmpty.vue'
import PPage from '../../../kernel/ui/PPage.vue'
import POwn from '../../../kernel/ui/POwn.vue'
import PSkeleton from '../../../kernel/ui/PSkeleton.vue'
import type { Casting } from '../api'
import { kindLabel, reportLabel } from '../format'
import CloneDialog from './CloneDialog.vue'
import CriteriaEditor from './CriteriaEditor.vue'
import DraftBanner from './DraftBanner.vue'
import ImportEvidence from './ImportEvidence.vue'
import PanelEditor from './PanelEditor.vue'
import ProtocolEditor from './ProtocolEditor.vue'
import ReviewFormSection from './ReviewFormSection.vue'
import VenueSection from './VenueSection.vue'
import { useProgramsStore, type Program, type ProgramInput } from './store'

const props = defineProps<{ programId: string }>()
const programs = useProgramsStore()
const system = useSystemStore()
const toasts = useToastsStore()
const route = useRoute()
const router = useRouter()

const program = shallowRef<Program | null>(null)
const casting = shallowRef<Casting | null>(null)
const castingError = ref<string | null>(null)
const draft = ref<ProgramInput | null>(null)
const error = ref<string | null>(null)
const saveError = ref<string | null>(null)
const saving = ref(false)
const cloning = ref(false)
const builtIn = computed(() => program.value?.source === 'built_in')
const view = computed(() => draft.value ?? program.value)
const isDraft = computed(() => program.value?.status === 'draft')
const imported = computed(() => (program.value?.origin ? (program.value as Program & { origin: NonNullable<Program['origin']> }) : null))
const missingEvidence = computed(() => (imported.value ? imported.value.criteria.filter((c) => !(imported.value!.origin.evidence[c.criterion_id] ?? []).length).length : 0))
const lineupRoles = computed(() => (system.lineup?.roles ?? []).map((r) => r.role))

async function load(): Promise<void> {
  error.value = null
  try {
    program.value = await programs.get(props.programId)
    await loadCasting()
    if (route.query.edit === '1' && !builtIn.value) startEdit()
  } catch (cause) {
    error.value = cause instanceof ApiError ? cause.message : String(cause)
  }
}

async function loadCasting(): Promise<void> {
  try {
    casting.value = await programs.casting(props.programId)
    castingError.value = null
  } catch (cause) {
    casting.value = null
    castingError.value = cause instanceof ApiError ? cause.detail ?? cause.message : String(cause)
  }
}

function startEdit(): void {
  if (program.value) draft.value = JSON.parse(JSON.stringify(program.value)) as ProgramInput
  saveError.value = null
}

function cancel(): void {
  draft.value = null
  void router.replace({ query: {} })
}

async function save(): Promise<void> {
  if (!draft.value) return
  saving.value = true
  saveError.value = null
  try {
    program.value = await programs.update(draft.value)
    await loadCasting()
    draft.value = null
    toasts.push('Program saved', 'ok')
    void router.replace({ query: {} })
  } catch (cause) {
    saveError.value = cause instanceof ApiError ? (cause.detail ?? cause.message) : String(cause)
  } finally {
    saving.value = false
  }
}

onMounted(() => {
  if (system.status === 'idle') void system.load()
  if (!programs.all.length) void programs.list()
})
watch(() => props.programId, load, { immediate: true })

// The page is a long document; the index names its sections and scrolls to them.
const index = computed(() => {
  const v = view.value
  if (!v) return []
  return [
    v.venue ? { id: 'sec-venue', label: 'Venue' } : null,
    { id: 'sec-criteria', label: 'Criteria' },
    v.review_form ? { id: 'sec-form', label: 'Review form' } : null,
    v.reports.length ? { id: 'sec-reports', label: 'Reports' } : null,
    imported.value ? { id: 'evidence', label: 'Evidence' } : null,
    { id: 'sec-panel', label: 'Panel' },
    { id: 'sec-deliberation', label: 'Deliberation' },
    { id: 'sec-diversity', label: 'Model diversity' },
  ].filter((e): e is { id: string; label: string } => e !== null)
})
function jumpTo(id: string): void {
  document.getElementById(id)?.scrollIntoView({ behavior: 'smooth', block: 'start' })
}
</script>

<template>
  <PPage :crumbs="[{ label: 'Programs', to: '/review/programs' }]" :title="view?.name ?? 'Program'" class="program">
    <template v-if="view" #title>
      <input v-if="draft" v-model="draft.name" class="pn-input name-input" aria-label="Program name" />
      <h1 v-else class="title">{{ view.name }}</h1>
    </template>
    <template v-if="view" #meta>
      <PBadge v-if="view.origin || view.status === 'draft'" :tone="view.status === 'draft' ? 'warn' : 'ok'" mono>{{ view.status === 'draft' ? 'Draft' : 'Confirmed' }}</PBadge>
      <span>{{ kindLabel(view.kind) }}</span>
      <PBadge v-if="builtIn">Built in</PBadge>
      <span class="pn-mono pn-faint">{{ view.program_id }}</span>
    </template>
    <template v-if="program" #actions>
      <template v-if="draft">
        <PButton @click="cancel">Cancel</PButton>
      </template>
      <template v-else>
        <PButton icon="copy" @click="cloning = true">Clone program</PButton>
        <PButton v-if="!builtIn" icon="edit" @click="startEdit">Edit program</PButton>
      </template>
    </template>
    <template v-if="program" #primary>
      <PButton v-if="draft" variant="primary" icon="check" :loading="saving" @click="save">Save program</PButton>
      <PButton v-else-if="!isDraft" variant="primary" icon="plus" :to="{ name: 'review-new', query: { program: program.program_id } }">Add papers</PButton>
    </template>

    <PEmpty v-if="error" title="Could not load this program" tone="bad" icon="alert">{{ error }}</PEmpty>
    <PSkeleton v-else-if="!view" :lines="8" />
    <div v-else class="doc">
    <nav class="index" aria-label="Sections of this program">
      <button v-for="e in index" :key="e.id" type="button" @click="jumpTo(e.id)">{{ e.label }}</button>
    </nav>
    <div class="sections">
      <p v-if="builtIn && !draft" class="note pn-muted">Built-in programs are read-only. Clone this one to change its rubric, panel or deliberation.</p>
      <DraftBanner v-if="isDraft && program" :program="program" :editing="!!draft" :missing="missingEvidence" @confirmed="(p) => { program = p; toasts.push('Program confirmed. Reviews can use it now.', 'ok') }" />
      <PEmpty v-if="saveError" title="The server did not accept these changes" tone="bad" icon="alert">{{ saveError }}</PEmpty>

      <section v-if="view.venue" id="sec-venue">
        <h2>Venue <span class="pn-faint">{{ view.venue.name }}</span></h2>
        <VenueSection :venue="view.venue" />
      </section>

      <section id="sec-criteria">
        <h2>Criteria <span class="pn-faint">{{ view.criteria.length }}</span></h2>
        <POwn :by="isDraft && !draft ? 'panel' : 'you'" :label="draft ? 'Your edits' : isDraft ? 'Panel draft' : 'Program criteria'" class="criteria">
          <CriteriaEditor v-if="draft" v-model="draft.criteria" editing />
          <CriteriaEditor v-else :model-value="view.criteria" :editing="false" />
        </POwn>
      </section>

      <section v-if="imported && isDraft" id="evidence">
        <h2>Evidence from the form <span class="pn-faint">{{ imported.criteria.length - missingEvidence }} of {{ imported.criteria.length }} criteria quoted</span></h2>
        <ImportEvidence :program="imported" />
      </section>

      <section v-if="view.review_form" id="sec-form">
        <h2>Review form <span class="pn-faint">{{ view.review_form.fields.length }} questions</span></h2>
        <ReviewFormSection :fields="view.review_form.fields" :criteria="view.criteria" />
      </section>

      <section v-if="view.reports.length" id="sec-reports">
        <h2>Reports <span class="pn-faint">{{ view.reports.length }}</span></h2>
        <dl class="reports">
          <template v-for="r in view.reports" :key="r"><dt>{{ reportLabel(r).label }}</dt><dd class="pn-muted">{{ reportLabel(r).hint }}</dd></template>
        </dl>
      </section>

      <section v-if="imported && !isDraft" id="evidence">
        <h2>Evidence from the form <span class="pn-faint">{{ imported.criteria.length - missingEvidence }} of {{ imported.criteria.length }} criteria quoted</span></h2>
        <ImportEvidence :program="imported" folded />
      </section>

      <section id="sec-panel">
        <h2>Panel <span class="pn-faint">{{ view.panel.length }} seats</span></h2>
        <p v-if="castingError" class="casting-error" role="alert">Could not load the model routes: {{ castingError }}</p>
        <PanelEditor v-if="draft" v-model="draft.panel" editing :casting="casting" :lineup-roles="lineupRoles" :personas="programs.personas()" />
        <PanelEditor v-else :model-value="view.panel" :editing="false" :casting="casting" :lineup-roles="lineupRoles" :personas="[]" />
      </section>

      <section id="sec-deliberation">
        <h2>Deliberation</h2>
        <ProtocolEditor v-if="draft" v-model="draft.protocol" editing />
        <ProtocolEditor v-else :model-value="view.protocol" :editing="false" />
      </section>

      <section id="sec-diversity">
        <h2>Model diversity</h2>
        <div v-if="draft" class="privacy">
          <label class="f"><span>Different model families required on the panel</span>
            <input v-model.number="draft.min_model_families" class="pn-input" type="number" min="1" max="6" />
          </label>
        </div>
        <p v-else class="pn-muted">
          The panel must span at least {{ view.min_model_families }} model {{ view.min_model_families === 1 ? 'family' : 'families' }}.
        </p>
      </section>
    </div>
    </div>
    <CloneDialog v-if="cloning && program" :from="program" @close="cloning = false" />
  </PPage>
</template>

<style scoped>
/* The head shares the measure of the index plus the sections. */
.program {
  --pn-page-max: 1320px;
}

.doc {
  display: grid;
  grid-template-columns: 168px minmax(0, 1fr);
  gap: var(--pn-space-6);
  align-items: start;
  padding-top: var(--pn-space-3);
}

.index {
  position: sticky;
  top: calc(var(--pn-above, 0px) + var(--pn-space-5));
  display: flex;
  flex-direction: column;
  gap: 1px;
  padding-left: var(--pn-space-3);
  border-left: 1px solid var(--pn-border);
}

.index button {
  padding: 5px 0;
  border: 0;
  background: none;
  color: var(--pn-text-muted);
  font: 400 var(--pn-text-sm) var(--pn-font);
  text-align: left;
  cursor: pointer;
}

.index button:hover {
  color: var(--pn-text);
}

.sections {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-7);
  min-width: 0;
}

section {
  scroll-margin-top: var(--pn-space-5);
}

section h2 {
  font-size: var(--pn-text-lg);
  padding-bottom: var(--pn-space-3);
  border-bottom: 1px solid var(--pn-border-strong);
  display: flex;
  gap: 10px;
  align-items: baseline;
}

@media (max-width: 1000px) {
  .doc {
    grid-template-columns: minmax(0, 1fr);
  }

  .index {
    display: none;
  }
}

section h2 .pn-faint {
  font-size: var(--pn-text-sm);
  font-weight: 400;
}

.title {
  font-size: var(--pn-text-xl);
  letter-spacing: -0.02em;
}

.name-input {
  font-size: var(--pn-text-xl);
  font-weight: 600;
  max-width: 640px;
}

.note {
  font-size: var(--pn-text-sm);
}
.criteria { margin-top: 12px; }
.casting-error { margin-top: 12px; color: var(--pn-danger); font-size: var(--pn-text-sm); }
.pn-mono { font-size: var(--pn-text-xs); }

.reports {
  display: grid;
  grid-template-columns: 180px minmax(0, 1fr);
  gap: 8px 16px;
  margin: 12px 0 0;
  font-size: var(--pn-text-sm);
}

.reports dt {
  font-weight: 600;
}

.reports dd {
  margin: 0;
}

.privacy {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
  padding-top: 12px;
}

.f {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: var(--pn-text-sm);
  font-weight: 500;
  max-width: 260px;
}

@media (max-width: 700px) {
  .reports,
  .privacy {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
