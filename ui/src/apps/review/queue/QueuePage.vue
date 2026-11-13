<script setup lang="ts">
// The program queue (D-36): one row per paper with its stage and its one next
// action, so a reviewer runs a whole program without a launch form.
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ApiError } from '../../../kernel/api/problem'
import { useToastsStore } from '../../../kernel/stores/toasts'
import PButton from '../../../kernel/ui/PButton.vue'
import PEmpty from '../../../kernel/ui/PEmpty.vue'
import PPage from '../../../kernel/ui/PPage.vue'
import PSkeleton from '../../../kernel/ui/PSkeleton.vue'
import type { Job } from '../api'
import { useReviewStore } from '../store'
import { type QueueItem, type QueueOverview, type ScanReport } from './format'
import { mergePapers, withPaperDetails } from './papers'
import PapersTable from './PapersTable.vue'
import { useQueueStore } from './store'
import { usePaperDetails } from './usePaperDetails'

const POLL_ACTIVE_MS = 3000
const POLL_IDLE_MS = 15000
const LIVE_STAGES = new Set(['preparing', 'queued', 'panel', 'debate', 'drafting'])

const queue = useQueueStore()
const review = useReviewStore()
const toasts = useToastsStore()
const route = useRoute()
const router = useRouter()

const overview = shallowRef<QueueOverview | null>(null)
const packets = shallowRef<QueueItem[]>([])
const jobs = shallowRef<Job[]>([])
const onlyNeedsYou = ref(route.query.needs === '1')
const error = ref<string | null>(null)
const scanning = ref(false)
const starting = ref(false)
const acting = ref<string | null>(null)
const folder = ref<HTMLInputElement | null>(null)
const baseTitle = document.title

const withPackets = computed(() => overview.value?.programs ?? [])
const programId = computed(() => {
  const asked = route.query.program
  return typeof asked === 'string' ? asked : ''
})
const records = computed(() => mergePapers(packets.value, jobs.value.filter((j) => !programId.value || j.programId === programId.value)))
const { details, detailErrors } = usePaperDetails(records)
const papers = computed(() => records.value.map((i) => withPaperDetails(i, details.value[i.job_id ?? ''])).sort((a, b) => Number(b.needs_you) - Number(a.needs_you)))
const items = computed(() => papers.value.filter((i) => !onlyNeedsYou.value || i.needs_you))
const ready = computed(() => papers.value.filter((i) => i.stage === 'ready' && i.packet))
const needsYou = computed(() => papers.value.filter((i) => i.needs_you).length)
const choices = computed(() => {
  const known = new Map(review.programs.filter((p) => p.status === 'confirmed').map((p) => [p.programId, p.name]))
  for (const p of withPackets.value) known.set(p.program.program_id, p.program.name)
  for (const j of jobs.value) if (!known.has(j.programId)) known.set(j.programId, j.programId)
  return [...known].map(([id, name]) => ({ id, name }))
})
const loading = computed(() => overview.value === null && error.value === null)

function message(cause: unknown): string {
  if (cause instanceof ApiError) return cause.detail ?? cause.message
  throw cause
}

let timer: ReturnType<typeof setTimeout> | undefined
let inFlight = false
let unmounted = false

function scheduleNext(): void {
  if (timer) clearTimeout(timer)
  if (unmounted) return
  const active = papers.value.some((p) => LIVE_STAGES.has(p.stage))
  timer = setTimeout(() => {
    if (document.visibilityState === 'hidden') scheduleNext()
    else void refresh()
  }, active ? POLL_ACTIVE_MS : POLL_IDLE_MS)
}

function onVisibilityChange(): void {
  if (document.visibilityState === 'visible') void refresh()
}

async function refresh(forceOverview = false): Promise<void> {
  if (inFlight) return
  inFlight = true
  const selected = programId.value
  try {
    const [next, records] = await Promise.all([queue.overview(forceOverview), queue.jobs()])
    const ids = next.programs.map((p) => p.program.program_id).filter((id) => !selected || id === selected)
    const views = await Promise.all(ids.map((id) => queue.view(id)))
    if (selected !== programId.value) return
    overview.value = next
    jobs.value = records
    packets.value = views.flatMap((v) => v.items)
    error.value = null
  } catch (cause) {
    error.value = message(cause)
  } finally {
    inFlight = false
    if (selected !== programId.value) void refresh(true)
    else scheduleNext()
  }
}

function report(result: ScanReport): void {
  const skipped = result.skipped.map((s) => `${s.packet_key} (${s.reason})`).join('; ')
  const added = `${result.added.length} packet${result.added.length === 1 ? '' : 's'} added`
  if (skipped) toasts.push(`${added}. Skipped: ${skipped}`, 'bad')
  else toasts.push(`${added}, ${result.existing.length} already in the queue.`, 'ok')
}

async function scan(): Promise<void> {
  scanning.value = true
  try {
    report(await queue.scan(programId.value))
    await refresh(true)
  } catch (cause) {
    toasts.push(`Could not scan packets: ${message(cause)}`, 'bad')
  } finally {
    scanning.value = false
  }
}

async function upload(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement
  const files = [...(input.files ?? [])].map((file) => ({ file, path: file.webkitRelativePath || file.name }))
  input.value = ''
  if (!files.length) return
  scanning.value = true
  try {
    report(await queue.upload(programId.value, files))
    await refresh(true)
  } catch (cause) {
    toasts.push(`Could not upload packets: ${message(cause)}`, 'bad')
  } finally {
    scanning.value = false
  }
}

async function startAll(): Promise<void> {
  starting.value = true
  try {
    const groups = new Map<string, string[]>()
    for (const item of ready.value) groups.set(item.program_id, [...(groups.get(item.program_id) ?? []), item.submission_id])
    for (const [id, ids] of groups) await queue.start(id, ids)
    await refresh(true)
  } catch (cause) {
    toasts.push(`Could not start the panels: ${message(cause)}`, 'bad')
  } finally {
    starting.value = false
  }
}

async function act(item: QueueItem, work: () => Promise<unknown>): Promise<void> {
  acting.value = item.submission_id
  try {
    await work()
    await refresh(true)
  } catch (cause) {
    toasts.push(`Could not act on ${item.packet_key}: ${message(cause)}`, 'bad')
  } finally {
    acting.value = null
  }
}

function pick(event: Event): void {
  const id = (event.target as HTMLSelectElement).value
  void router.replace({ query: { ...route.query, program: id || undefined } })
}

watch(programId, () => void refresh())
watch(needsYou, (n) => {
  document.title = n ? `(${n}) Papers` : 'Papers'
})

onMounted(() => {
  document.title = 'Papers'
  document.addEventListener('visibilitychange', onVisibilityChange)
  void review.loadPrograms()
  void refresh()
})
onBeforeUnmount(() => {
  unmounted = true
  if (timer) clearTimeout(timer)
  document.removeEventListener('visibilitychange', onVisibilityChange)
  document.title = baseTitle
})
</script>

<template>
  <PPage title="Papers">
    <template #meta>
      <span v-if="overview">{{ papers.length }} paper{{ papers.length === 1 ? '' : 's' }}<template v-if="needsYou"> · {{ needsYou }} need{{ needsYou === 1 ? 's' : '' }} you</template></span>
      <RouterLink :to="{ name: 'review-list' }">All reviews</RouterLink>
      <RouterLink :to="{ name: 'review-compare' }">Compare papers</RouterLink>
    </template>
    <template #actions>
      <select v-if="choices.length" class="pn-input program" aria-label="Program" :value="programId" @change="pick">
        <option value="">All programs</option>
        <option v-for="p in choices" :key="p.id" :value="p.id">{{ p.name }}</option>
      </select>
    </template>
    <template v-if="papers.length" #primary><PButton variant="primary" icon="plus" :to="{ name: 'review-new', query: { program: programId || undefined } }">Add papers</PButton></template>
    <input ref="folder" class="pn-sr-only" type="file" webkitdirectory multiple tabindex="-1" aria-label="Folder of packets" @change="upload" />

    <PSkeleton v-if="loading" :lines="6" />
    <PEmpty v-else-if="error" title="Could not load papers" tone="bad" icon="alert">
      {{ error }}
      <template #actions><PButton size="sm" @click="refresh(true)">Retry</PButton></template>
    </PEmpty>
    <PEmpty v-else-if="!papers.length" title="No papers yet" icon="document">
      Add a paper to read it against a program's criteria.
      <template #actions><PButton variant="primary" icon="plus" :to="{ name: 'review-new', query: { program: programId || undefined } }">Add papers</PButton></template>
    </PEmpty>
    <template v-else>
      <div class="filters">
        <div class="seg" role="group" aria-label="Filter papers">
          <button type="button" class="filter" :aria-pressed="!onlyNeedsYou" @click="onlyNeedsYou = false">All papers <span class="pn-num">{{ papers.length }}</span></button>
          <button type="button" class="filter" :aria-pressed="onlyNeedsYou" @click="onlyNeedsYou = true">Needs you <span class="pn-num">{{ needsYou }}</span></button>
        </div>
        <PButton v-if="ready.length" size="sm" :loading="starting" @click="startAll">Start {{ ready.length }} panel{{ ready.length === 1 ? '' : 's' }}</PButton>
      </div>
      <PapersTable v-if="items.length" :items="items" :details="details" :errors="detailErrors" :acting="acting" @start="(item) => act(item, () => queue.start(item.program_id, [item.submission_id]))" @retry="(item) => act(item, () => queue.retry(item.program_id, item.submission_id))" />
      <PEmpty v-else title="No papers need you" icon="check">The other papers are still available in All papers.<template #actions><PButton @click="onlyNeedsYou = false">Show all papers</PButton></template></PEmpty>
    </template>
    <details class="folder-tools">
      <summary>Folder tools</summary>
      <p class="pn-muted">Choose a program above to import a folder of packets or scan its existing packet directory.</p>
      <div class="filters">
        <PButton icon="upload" :disabled="!programId || scanning" @click="folder?.click()">Upload folder</PButton>
        <PButton icon="runs" :disabled="!programId" :loading="scanning" @click="scan">Scan packets</PButton>
      </div>
    </details>
  </PPage>
</template>

<style scoped>
.program {
  width: 240px;
  max-width: 100%;
  font-size: var(--pn-text-sm);
}

.filters { display: flex; flex-wrap: wrap; align-items: center; gap: 12px; margin-bottom: var(--pn-space-4); }
.seg { display: inline-flex; padding: 3px; border-radius: calc(var(--pn-radius) + 3px); background: var(--pn-surface-muted); }
.filter {
  display: inline-flex; align-items: center; gap: 8px; height: 28px; padding: 0 12px;
  border: 0; border-radius: var(--pn-radius); background: none;
  font: 500 var(--pn-text-sm) var(--pn-font); color: var(--pn-text-muted); cursor: pointer;
  transition: color var(--pn-dur-1) var(--pn-ease), background var(--pn-dur-1) var(--pn-ease);
}
.filter:hover { color: var(--pn-text); }
.filter[aria-pressed='true'] { background: var(--pn-surface-raised); color: var(--pn-text); box-shadow: var(--pn-shadow-control), 0 0 0 1px var(--pn-shade-edge); }
.filter span { font-family: var(--pn-font-mono); font-size: 12px; color: var(--pn-text-faint); }
.folder-tools { margin-top: var(--pn-space-6); padding-top: var(--pn-space-4); border-top: 1px solid var(--pn-border); font-size: var(--pn-text-sm); color: var(--pn-text-muted); }
.folder-tools summary { cursor: pointer; width: fit-content; }
.folder-tools summary:hover { color: var(--pn-text); }
.folder-tools p { margin: 12px 0; }
</style>
