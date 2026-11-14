<script setup lang="ts">
// One program, read as a document: an index beside it, and sections that each
// say in a sentence what they decide. Custom programs are edited in place and
// validated by the server; built-ins are cloned. A draft import waits on you.
import { computed, onMounted, ref, shallowRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ApiError } from '../../../kernel/api/problem'
import { useSystemStore } from '../../../kernel/stores/system'
import { useToastsStore } from '../../../kernel/stores/toasts'
import PBadge from '../../../kernel/ui/PBadge.vue'
import PButton from '../../../kernel/ui/PButton.vue'
import PEmpty from '../../../kernel/ui/PEmpty.vue'
import GoneState from '../GoneState.vue'
import PPage from '../../../kernel/ui/PPage.vue'
import PSkeleton from '../../../kernel/ui/PSkeleton.vue'
import type { Casting } from '../api'
import { kindLabel, reportLabel } from '../format'
import CloneDialog from './CloneDialog.vue'
import CriteriaEditor from './CriteriaEditor.vue'
import DraftBanner from './DraftBanner.vue'
import ImportEvidence from './ImportEvidence.vue'
import PanelEditor from './PanelEditor.vue'
import ProgramIndex, { type IndexEntry } from './ProgramIndex.vue'
import ProgramSection from './ProgramSection.vue'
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
const missing = ref(false)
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
    missing.value = !program.value && cause instanceof ApiError && cause.status === 404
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

// The page is a long document; the index names its sections, counts them and
// marks the one in view.
const quoted = computed(() => (imported.value ? `${imported.value.criteria.length - missingEvidence.value} of ${imported.value.criteria.length}` : null))
const phaseCount = computed(() => {
  const list = view.value?.protocol.name === 'sequence' ? view.value.protocol.params?.phases : null
  return Array.isArray(list) ? list.length : null
})
const index = computed<IndexEntry[]>(() => {
  const v = view.value
  if (!v) return []
  const entries: (IndexEntry | null)[] = [
    v.venue ? { id: 'sec-venue', label: 'Venue' } : null,
    { id: 'sec-criteria', label: 'Criteria', count: String(v.criteria.length) },
    imported.value && isDraft.value ? { id: 'evidence', label: 'Evidence', count: quoted.value, flag: true } : null,
    v.review_form ? { id: 'sec-form', label: 'Review form', count: String(v.review_form.fields.length) } : null,
    v.reports.length ? { id: 'sec-reports', label: 'Reports', count: String(v.reports.length) } : null,
    imported.value && !isDraft.value ? { id: 'evidence', label: 'Evidence', count: quoted.value } : null,
    { id: 'sec-panel', label: 'Panel', count: String(v.panel.length) },
    { id: 'sec-deliberation', label: 'Deliberation', count: phaseCount.value ? String(phaseCount.value) : null },
    { id: 'sec-diversity', label: 'Model diversity' },
  ]
  return entries.filter((e): e is IndexEntry => e !== null)
})
const lede = computed(() => {
  if (builtIn.value) return 'A built-in program, read only. Clone it to change its rubric, panel or deliberation.'
  if (isDraft.value) return 'Imported from a venue\'s form. A model drafted it; reviews can use it once you confirm it.'
  if (draft.value) return 'You are editing this program. The server checks every change when you save.'
  return 'Your program. Edit it in place; the server checks every change when you save.'
})
</script>

<template>
  <PPage :crumbs="[{ label: 'Programs', to: '/review/programs' }]" :title="view?.name ?? 'Program'" :hold="!view && !error" class="program">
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

    <template v-if="view" #lede>{{ lede }}</template>

    <GoneState v-if="missing" what="program" :list="{ label: 'All programs', to: { name: 'review-programs' } }" class="flat" />
    <PEmpty v-else-if="error" title="Could not load this program" tone="bad" icon="alert">{{ error }}</PEmpty>
    <PSkeleton v-else-if="!view" :lines="8" />
    <div v-else class="doc">
      <ProgramIndex :entries="index" />
      <div class="sections">
        <DraftBanner v-if="isDraft && program" :program="program" :editing="!!draft" :missing="missingEvidence" @confirmed="(p) => { program = p; toasts.push('Program confirmed. Reviews can use it now.', 'ok') }" />
        <PEmpty v-if="saveError" title="The server did not accept these changes" tone="bad" icon="alert">{{ saveError }}</PEmpty>

        <ProgramSection v-if="view.venue" id="sec-venue" title="Venue" :count="view.venue.name" lede="The venue this program reviews for, and the rules its call for papers sets.">
          <VenueSection :venue="view.venue" />
        </ProgramSection>

        <ProgramSection id="sec-criteria" title="Criteria" :count="String(view.criteria.length)" :lede="isDraft && !draft ? 'What the panel will score each paper on. A model drafted these from the form; check them against the evidence below.' : 'What the panel scores each paper on, on which scale, and how the panel\'s scores become one.'">
          <div :class="['criteria', { 'pn-pencil': isDraft && !draft, 'pn-yours': !!draft }]">
            <p v-if="isDraft && !draft" class="whose"><span class="pn-sign pn-sign--pencil" aria-hidden="true" /> Drafted by the form reader, not yet confirmed</p>
            <CriteriaEditor v-if="draft" v-model="draft.criteria" editing />
            <CriteriaEditor v-else :model-value="view.criteria" :editing="false" />
          </div>
        </ProgramSection>

        <ProgramSection v-if="imported && isDraft" id="evidence" title="Evidence from the form" :count="`${quoted} ${imported.criteria.length === 1 ? 'criterion' : 'criteria'} quoted`" lede="The model's reading of the form for each criterion, with the quotes it stands on. Open a quote to see it in the form.">
          <ImportEvidence :program="imported" />
        </ProgramSection>

        <ProgramSection v-if="view.review_form" id="sec-form" title="Review form" :count="`${view.review_form.fields.length} questions`" lede="The venue's own questions in form order, and who answers each: the panel decides, the panel drafts, or you answer.">
          <ReviewFormSection :fields="view.review_form.fields" :criteria="view.criteria" />
        </ProgramSection>

        <ProgramSection v-if="view.reports.length" id="sec-reports" title="Reports" :count="String(view.reports.length)" lede="What the panel writes when a review finishes.">
          <dl class="reports">
            <div v-for="r in view.reports" :key="r"><dt>{{ reportLabel(r).label }}</dt><dd class="pn-muted">{{ reportLabel(r).hint }}</dd></div>
          </dl>
        </ProgramSection>

        <ProgramSection v-if="imported && !isDraft" id="evidence" title="Evidence from the form" :count="`${quoted} ${imported.criteria.length === 1 ? 'criterion' : 'criteria'} quoted`" lede="The readings you confirmed, folded to a line each. Open one to see its quotes.">
          <ImportEvidence :program="imported" folded />
        </ProgramSection>

        <ProgramSection id="sec-panel" title="Panel" :count="`${view.panel.length} seats`" lede="The seats that read each paper, which model takes each seat, and where it runs.">
          <p v-if="castingError" class="casting-error" role="alert">Could not load the model routes: {{ castingError }}</p>
          <PanelEditor v-if="draft" v-model="draft.panel" editing :casting="casting" :lineup-roles="lineupRoles" :personas="programs.personas()" />
          <PanelEditor v-else :model-value="view.panel" :editing="false" :casting="casting" :lineup-roles="lineupRoles" :personas="[]" />
        </ProgramSection>

        <ProgramSection id="sec-deliberation" title="Deliberation" lede="How the panel works through a paper, phase by phase, before the scores are final.">
          <ProtocolEditor v-if="draft" v-model="draft.protocol" editing />
          <ProtocolEditor v-else :model-value="view.protocol" :editing="false" />
        </ProgramSection>

        <ProgramSection id="sec-diversity" title="Model diversity" lede="How many model families the panel must span, so one family's blind spots do not decide a paper.">
          <label v-if="draft" class="f pn-yours"><span>Different model families required on the panel</span>
            <input v-model.number="draft.min_model_families" class="pn-input" type="number" min="1" max="6" />
          </label>
          <p v-else class="families">
            At least <b class="pn-num">{{ view.min_model_families }}</b> model {{ view.min_model_families === 1 ? 'family' : 'families' }} on the panel.
          </p>
        </ProgramSection>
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
  grid-template-columns: 176px minmax(0, 1fr);
  gap: var(--pn-space-7);
  align-items: start;
  padding-top: var(--pn-space-3);
}

.sections {
  display: flex;
  flex-direction: column;
  gap: calc(var(--pn-space-7) + var(--pn-space-3));
  min-width: 0;
}

.title {
  font-size: var(--pn-text-xl);
  letter-spacing: -0.02em;
}

.name-input {
  font-family: var(--pn-font-display);
  font-size: var(--pn-text-xl);
  font-weight: 560;
  max-width: 640px;
}

.criteria.pn-pencil,
.criteria.pn-yours {
  padding-block: var(--pn-space-2);
  padding-right: var(--pn-space-4);
}

.criteria.pn-yours {
  padding-left: var(--pn-space-4);
}

.whose {
  display: flex;
  align-items: center;
  gap: var(--pn-space-2);
  padding-top: var(--pn-space-2);
  color: var(--pn-text-muted);
  font-size: var(--pn-text-xs);
}

.casting-error {
  margin-bottom: 12px;
  color: var(--pn-danger);
  font-size: var(--pn-text-sm);
}

.pn-mono {
  font-size: var(--pn-text-xs);
}

.reports {
  margin: 0;
  font-size: var(--pn-text-sm);
}

.reports > div {
  display: grid;
  grid-template-columns: minmax(0, 240px) minmax(0, 1fr);
  gap: 4px var(--pn-space-6);
  padding: var(--pn-space-3) 0;
  border-bottom: 1px solid var(--pn-border);
}

.reports dt {
  font-weight: 550;
}

.reports dd {
  margin: 0;
}

.families {
  padding: var(--pn-space-3) 0;
  border-bottom: 1px solid var(--pn-border);
  font-size: var(--pn-text-sm);
}

.f {
  display: flex;
  flex-direction: column;
  gap: 6px;
  max-width: 360px;
  padding: var(--pn-space-4);
  font-size: var(--pn-text-sm);
  font-weight: 500;
}

@container shell-main (max-width: 900px) {
  .doc {
    grid-template-columns: minmax(0, 1fr);
    gap: var(--pn-space-5);
    padding-top: 0;
  }

  .reports > div {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
