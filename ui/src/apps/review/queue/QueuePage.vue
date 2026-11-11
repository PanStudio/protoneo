<script setup lang="ts">
// The program queue (D-36): one row per paper with its stage and its one next
// action, so a reviewer runs a whole program without a launch form.
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ApiError } from '../../../kernel/api/problem'
import { useToastsStore } from '../../../kernel/stores/toasts'
import PBadge from '../../../kernel/ui/PBadge.vue'
import PButton from '../../../kernel/ui/PButton.vue'
import PEmpty from '../../../kernel/ui/PEmpty.vue'
import PPage from '../../../kernel/ui/PPage.vue'
import PScoreCell from '../../../kernel/ui/PScoreCell.vue'
import PSkeleton from '../../../kernel/ui/PSkeleton.vue'
import PStatus from '../../../kernel/ui/PStatus.vue'
import { useReviewStore } from '../store'
import { contested, headline, spreadText, stageStatus, yourScore, type QueueItem, type QueueOverview, type QueueView, type ScanReport } from './format'
import QueueAction from './QueueAction.vue'
import { useQueueStore } from './store'

const POLL_MS = 3000

const queue = useQueueStore()
const review = useReviewStore()
const toasts = useToastsStore()
const route = useRoute()
const router = useRouter()

const overview = shallowRef<QueueOverview | null>(null)
const view = shallowRef<QueueView | null>(null)
const error = ref<string | null>(null)
const scanning = ref(false)
const starting = ref(false)
const acting = ref<string | null>(null)
const folder = ref<HTMLInputElement | null>(null)
const baseTitle = document.title

const withPackets = computed(() => overview.value?.programs ?? [])
const programId = computed(() => {
  const asked = route.query.program
  return typeof asked === 'string' && asked ? asked : (withPackets.value[0]?.program.program_id ?? '')
})
const items = computed<QueueItem[]>(() => view.value?.items ?? [])
const ready = computed(() => items.value.filter((i) => i.stage === 'ready'))
const needsYou = computed(() => view.value?.counts.needs_you ?? 0)
const choices = computed(() => {
  const known = new Map(review.programs.filter((p) => p.status === 'confirmed').map((p) => [p.programId, p.name]))
  for (const p of withPackets.value) known.set(p.program.program_id, p.program.name)
  return [...known].map(([id, name]) => ({ id, name }))
})
const loading = computed(() => overview.value === null && error.value === null)

function message(cause: unknown): string {
  if (cause instanceof ApiError) return cause.detail ?? cause.message
  throw cause
}

let timer: ReturnType<typeof setInterval> | undefined
let inFlight = false

async function refresh(): Promise<void> {
  if (inFlight) return
  inFlight = true
  try {
    overview.value = await queue.overview()
    view.value = programId.value ? await queue.view(programId.value) : null
    error.value = null
  } catch (cause) {
    error.value = message(cause)
  } finally {
    inFlight = false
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
    await refresh()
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
    await refresh()
  } catch (cause) {
    toasts.push(`Could not upload packets: ${message(cause)}`, 'bad')
  } finally {
    scanning.value = false
  }
}

async function start(ids: string[]): Promise<void> {
  await queue.start(programId.value, ids)
  await refresh()
}

async function startAll(): Promise<void> {
  starting.value = true
  try {
    await start(ready.value.map((i) => i.submission_id))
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
    await refresh()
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

watch(programId, () => {
  view.value = null
  void refresh()
})
watch(needsYou, (n) => {
  document.title = n ? `(${n}) Reviews` : 'Reviews'
})

onMounted(() => {
  document.title = 'Reviews'
  void review.loadPrograms()
  void refresh()
  timer = setInterval(() => void refresh(), POLL_MS)
})
onBeforeUnmount(() => {
  clearInterval(timer)
  document.title = baseTitle
})
</script>

<template>
  <PPage title="Papers">
    <template #meta>
      <span v-if="view">{{ view.program.name }} · {{ items.length }} paper{{ items.length === 1 ? '' : 's' }}<template v-if="needsYou"> · {{ needsYou }} need{{ needsYou === 1 ? 's' : '' }} you</template></span>
      <RouterLink :to="{ name: 'review-list' }">All reviews</RouterLink>
      <RouterLink :to="{ name: 'review-new' }">Review one paper</RouterLink>
    </template>
    <template #actions>
      <select v-if="choices.length > 1 && programId" class="pn-input program" aria-label="Program" :value="programId" @change="pick">
        <option v-for="p in choices" :key="p.id" :value="p.id">{{ p.name }}</option>
      </select>
      <PButton icon="upload" :disabled="!programId || scanning" @click="folder?.click()">Upload folder</PButton>
      <PButton icon="runs" :disabled="!programId" :loading="scanning" @click="scan">Scan packets</PButton>
      <PButton v-if="ready.length" variant="primary" icon="plus" :loading="starting" @click="startAll">Start all ({{ ready.length }})</PButton>
    </template>
    <input ref="folder" class="pn-sr-only" type="file" webkitdirectory multiple tabindex="-1" aria-label="Folder of packets" @change="upload" />

    <PSkeleton v-if="loading" :lines="6" />
    <PEmpty v-else-if="error" title="Could not load the queue" tone="bad" icon="alert">
      {{ error }}
      <template #actions><PButton size="sm" @click="refresh">Retry</PButton></template>
    </PEmpty>
    <PEmpty v-else-if="!items.length" title="No packets in the queue yet" icon="document">
      <p>
        Put one folder per paper in
        <code class="pn-mono">{{ view?.program.packets_dir ?? '$PROTONEO_HOME/inputs/<program id>/packets/' }}</code>,
        each holding <code class="pn-mono">&lt;key&gt;.pdf</code>, <code class="pn-mono">&lt;key&gt;_details.pdf</code> and <code class="pn-mono">&lt;key&gt;_review.txt</code>, then scan.
      </p>
      <select v-if="choices.length > 1" class="pn-input" aria-label="Program" :value="programId" @change="pick">
        <option value="">Choose a program</option>
        <option v-for="p in choices" :key="p.id" :value="p.id">{{ p.name }}</option>
      </select>
      <template #actions>
        <PButton :disabled="!programId" :loading="scanning" @click="scan">Scan packets</PButton>
      </template>
    </PEmpty>
    <div v-else class="pn-scroll-x">
      <table class="pn-table">
        <thead>
          <tr>
            <th scope="col">Packet</th>
            <th scope="col">Paper</th>
            <th scope="col">Track</th>
            <th scope="col">Stage</th>
            <th scope="col">Panel</th>
            <th scope="col">Spread</th>
            <th scope="col">You</th>
            <th scope="col" aria-label="Next action"></th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="item in items" :key="item.submission_id" :class="{ waiting: item.needs_you }">
            <td class="key pn-mono">{{ item.packet_key }}</td>
            <td class="paper">
              <span class="title">{{ item.title || item.packet_key }}</span>
              <span v-if="item.error" class="err">{{ item.error }}</span>
            </td>
            <td><PBadge v-if="item.track" mono>{{ item.track }}</PBadge></td>
            <td><PStatus v-bind="stageStatus(item.stage)" /></td>
            <td>
              <PScoreCell
                :value="headline(item)?.value ?? null"
                :min="headline(item)?.scale_min ?? undefined"
                :max="headline(item)?.scale_max ?? undefined"
                :title="headline(item)?.title ?? undefined"
              />
            </td>
            <td :class="{ contested: contested(headline(item)) }">
              <PScoreCell :value="spreadText(headline(item))" title="Spread of the panel's scores" />
            </td>
            <td>
              <PScoreCell
                :value="yourScore(item)"
                :min="headline(item)?.scale_min ?? undefined"
                :max="headline(item)?.scale_max ?? undefined"
                title="Your score"
              />
            </td>
            <td class="act">
              <QueueAction
                :item="item"
                :busy="acting === item.submission_id"
                @start="act(item, () => start([item.submission_id]))"
                @retry="act(item, () => queue.retry(programId, item.submission_id))"
              />
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </PPage>
</template>

<style scoped>
.program {
  width: 280px;
  max-width: 100%;
}

.key {
  white-space: nowrap;
}

.paper {
  min-width: 260px;
}

.title,
.err {
  display: block;
}

.err {
  margin-top: 4px;
  font-size: var(--pn-text-xs);
  color: var(--pn-danger);
}

.waiting .key {
  font-weight: 600;
}

.contested :deep(.pn-score) {
  color: var(--pn-signal);
}

.act {
  text-align: right;
  white-space: nowrap;
}

code {
  font-size: var(--pn-text-xs);
  overflow-wrap: anywhere;
}
</style>
