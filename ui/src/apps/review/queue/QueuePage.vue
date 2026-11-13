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
import PTally, { type TallyItem } from '../../../kernel/ui/PTally.vue'
import type { Job } from '../api'
import { useReviewStore } from '../store'
import FirstPaper from './FirstPaper.vue'
import { type QueueItem, type QueueOverview, type ScanReport } from './format'
import { mergePapers, paperGroup, withPaperDetails, type PaperGroup } from './papers'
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
// The list is split by who the paper is with, yours first. A count in the
// tally narrows the list to its group; choosing it again shows them all.
const GROUPS: { id: PaperGroup; title: string; tone: TallyItem['tone'] }[] = [
  { id: 'yours', title: 'Waiting for you', tone: 'you' },
  { id: 'panel', title: 'With the panel', tone: 'live' },
  { id: 'stopped', title: 'Stopped', tone: 'bad' },
  { id: 'done', title: 'Done', tone: 'ok' },
]
const show = computed<PaperGroup | null>(() => {
  const asked = route.query.show
  if (route.query.needs === '1') return 'yours'
  return GROUPS.some((g) => g.id === asked) ? (asked as PaperGroup) : null
})
const groups = computed(() => GROUPS.map((g) => ({ ...g, items: papers.value.filter((p) => paperGroup(p) === g.id) })))
const shown = computed(() => groups.value.filter((g) => g.items.length && (!show.value || g.id === show.value)))
const tally = computed<TallyItem[]>(() =>
  groups.value.map((g) => ({
    id: g.id, value: g.items.length, label: g.title, tone: g.tone, active: show.value === g.id,
    to: { query: { ...route.query, needs: undefined, show: show.value === g.id ? undefined : g.id } },
  })),
)
const showAll = () => void router.replace({ query: { ...route.query, needs: undefined, show: undefined } })
const ready = computed(() => papers.value.filter((i) => i.stage === 'ready' && i.packet))
const needsYou = computed(() => papers.value.filter((i) => i.needs_you).length)
const choices = computed(() => {
  const known = new Map(review.programs.filter((p) => p.status === 'confirmed').map((p) => [p.programId, p.name]))
  for (const p of withPackets.value) known.set(p.program.program_id, p.program.name)
  for (const j of jobs.value) if (!known.has(j.programId)) known.set(j.programId, j.programId)
  return [...known].map(([id, name]) => ({ id, name }))
})
const names = computed(() => new Map([...review.programs.map((p) => [p.programId, p.name] as const), ...choices.value.map((c) => [c.id, c.name] as const)]))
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
      <span v-else-if="loading">Counting papers</span>
      <template v-if="loading || papers.length || programId">
        <RouterLink :to="{ name: 'review-list' }">All reviews</RouterLink>
        <RouterLink :to="{ name: 'review-compare' }">Compare papers</RouterLink>
      </template>
    </template>
    <template #actions>
      <select v-if="loading || choices.length" class="pn-input program" aria-label="Program" :value="programId" :disabled="!choices.length" @change="pick">
        <option value="">All programs</option>
        <option v-for="p in choices" :key="p.id" :value="p.id">{{ p.name }}</option>
      </select>
    </template>
    <template v-if="loading || papers.length" #primary><PButton variant="primary" icon="plus" :to="{ name: 'review-new', query: { program: programId || undefined } }">Add papers</PButton></template>
    <input ref="folder" class="pn-sr-only" type="file" webkitdirectory multiple tabindex="-1" aria-label="Folder of packets" @change="upload" />

    <PSkeleton v-if="loading" :lines="6" />
    <PEmpty v-else-if="error" title="Could not load papers" tone="bad" icon="alert">
      {{ error }}
      <template #actions><PButton size="sm" @click="refresh(true)">Retry</PButton></template>
    </PEmpty>
    <FirstPaper v-else-if="!papers.length && !programId" :program-id="programId" />
    <PEmpty v-else-if="!papers.length" title="No papers in this program yet" icon="document">
      Add one to read it against this program's criteria, or show every program's papers.
      <template #actions><PButton variant="primary" icon="plus" :to="{ name: 'review-new', query: { program: programId } }">Add papers</PButton></template>
      <template #secondary><RouterLink :to="{ query: { ...route.query, program: undefined } }">All programs</RouterLink></template>
    </PEmpty>
    <div v-else class="queue-body">
      <PTally :items="tally" label="Papers by who they are with" class="tally" />
      <div v-if="ready.length" class="ready">
        <span>{{ ready.length }} paper{{ ready.length === 1 ? ' is' : 's are' }} ready for the panel.</span>
        <PButton size="sm" icon="play" :loading="starting" @click="startAll">Start {{ ready.length }} panel{{ ready.length === 1 ? '' : 's' }}</PButton>
      </div>
      <section v-for="g in shown" :key="g.id" class="group" :aria-labelledby="`group-${g.id}`">
        <h2 :id="`group-${g.id}`" class="pn-eyebrow">{{ g.title }} <span class="pn-num">{{ g.items.length }}</span></h2>
        <PapersTable :items="g.items" :names="names" :details="details" :errors="detailErrors" :acting="acting" @start="(item) => act(item, () => queue.start(item.program_id, [item.submission_id]))" @retry="(item) => act(item, () => queue.retry(item.program_id, item.submission_id))" />
      </section>
      <PEmpty v-if="!shown.length" :title="`No papers are ${show === 'yours' ? 'waiting for you' : show === 'panel' ? 'with the panel' : show === 'stopped' ? 'stopped' : 'done'}`" icon="check">
        The others are still in the full list.<template #actions><PButton @click="showAll">Show all papers</PButton></template>
      </PEmpty>
    </div>
    <details v-if="!loading" class="folder-tools">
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

.filters { display: flex; flex-wrap: wrap; align-items: center; gap: 12px; }
.queue-body { display: flex; flex-direction: column; gap: var(--pn-rhythm); }
.queue-body > .tally { margin-bottom: calc(var(--pn-rhythm) * -0.4); }
.ready { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 16px; padding: 12px 16px; border-radius: var(--pn-radius); background: var(--pn-surface-muted); font-size: var(--pn-text-sm); }
/* A section of the ledger: its name and its column heads stay together under
   the drive bar while its entries scroll past, and give way to the next section's. */
.group { --ledger-head: calc(48px * var(--pn-scale)); }
.group .pn-eyebrow {
  position: sticky;
  top: var(--pn-above, 0px);
  z-index: 2;
  align-items: baseline;
  height: var(--ledger-head);
  margin: 0 calc(-1 * var(--pn-space-3));
  padding-inline: var(--pn-space-3);
  padding-top: calc(var(--ledger-head) - 1.2 * var(--pn-text-lg) - 8px);
  background: var(--pn-grain) var(--pn-bg);
  color: var(--pn-text);
  font: 560 var(--pn-text-lg) / 1.2 var(--pn-font-display);
  letter-spacing: -0.014em;
}
.group .pn-eyebrow::after { align-self: center; }
.group .pn-eyebrow .pn-num { margin-left: -4px; color: var(--pn-text-faint); font: 400 12px / 1 var(--pn-font-mono); letter-spacing: 0; }
.group :deep(.papers thead th) { top: calc(var(--pn-above, 0px) + var(--ledger-head)); }
.group :deep(.pn-virtual-scroller .papers thead th) { top: 0; }
.folder-tools { margin-top: var(--pn-rhythm); padding-top: var(--pn-space-4); border-top: 1px solid var(--pn-border); font-size: var(--pn-text-sm); color: var(--pn-text-muted); }
.folder-tools summary { cursor: pointer; width: fit-content; }
.folder-tools summary:hover { color: var(--pn-text); }
.folder-tools p { margin: 12px 0; }
</style>
