<script setup lang="ts">
// The review app's panel on the kernel home page: the papers across every
// program's queue that are waiting for the human.
import { computed, onMounted, shallowRef } from 'vue'
import { ApiError } from '../../kernel/api/problem'
import PButton from '../../kernel/ui/PButton.vue'
import PEmpty from '../../kernel/ui/PEmpty.vue'
import PSkeleton from '../../kernel/ui/PSkeleton.vue'
import PStatus from '../../kernel/ui/PStatus.vue'
import type { Job } from './api'
import { type QueueOverview } from './queue/format'
import { mergePapers, ownership, paperStatus, stageSummary, withPaperDetails } from './queue/papers'
import QueueAction from './queue/QueueAction.vue'
import StageMeter from './queue/StageMeter.vue'
import PIcon from '../../kernel/ui/PIcon.vue'
import { useQueueStore } from './queue/store'
import { usePaperDetails } from './queue/usePaperDetails'

const queue = useQueueStore()
const overview = shallowRef<QueueOverview | null>(null)
const jobs = shallowRef<Job[]>([])
const error = shallowRef<string | null>(null)
const records = computed(() => mergePapers(overview.value?.needs_you ?? [], jobs.value))
const needingDetails = computed(() => records.value.filter((r) => !r.author && r.stage === 'your_review').slice(0, 4))
const { details } = usePaperDetails(needingDetails)
const papers = computed(() => records.value.map((i) => withPaperDetails(i, details.value[i.job_id ?? ''])))
const needsYou = computed(() => papers.value.filter((p) => p.needs_you).length)
// The paper to pick up first gets the slip; the next few follow as rows.
const next = computed(() => papers.value.find((p) => p.needs_you) ?? null)
const rest = computed(() => papers.value.filter((p) => p !== next.value).slice(0, next.value ? 3 : 4))
const href = (item: { job_id?: string | null; submission_id: string }) => (item.job_id ? `/review/jobs/${item.job_id}` : `/review/submissions/${item.submission_id}`)
const LIVE = ['panel', 'debate', 'drafting', 'preparing']

async function load(): Promise<void> {
  try {
    const [next, records] = await Promise.all([queue.overview(), queue.jobs()])
    overview.value = next
    jobs.value = records
    error.value = null
  } catch (cause) {
    if (!(cause instanceof ApiError)) throw cause
    error.value = cause.detail ?? cause.message
  }
}
onMounted(load)
</script>

<template>
  <section class="panel" aria-labelledby="rev-h">
    <header class="pn-section-head">
      <div>
        <h2 id="rev-h">Papers</h2>
        <p v-if="overview">{{ papers.length }} paper{{ papers.length === 1 ? '' : 's' }}<template v-if="needsYou"> · {{ needsYou }} need{{ needsYou === 1 ? 's' : '' }} you</template></p>
      </div>
      <RouterLink :to="{ name: 'review-queue' }">All papers</RouterLink>
      <PButton v-if="papers.length" icon="plus" :variant="next ? undefined : 'primary'" :to="{ name: 'review-new' }">Add papers</PButton>
    </header>

    <PEmpty v-if="error" title="Could not load papers" tone="bad" icon="alert">{{ error }}<template #actions><PButton @click="load">Reload papers</PButton></template></PEmpty>
    <PSkeleton v-else-if="!overview" :lines="3" />
    <PEmpty v-else-if="!papers.length" title="No papers yet" icon="document">
      Add a paper to read it against a program's criteria.
      <template #actions><PButton variant="primary" :to="{ name: 'review-new' }">Add papers</PButton></template>
    </PEmpty>
    <template v-else>
      <article v-if="next" class="next pn-open-row" aria-labelledby="next-h">
        <p class="kicker"><span>Next up</span><span class="pn-mono">{{ next.program_id }}</span><span v-if="next.track">{{ next.track }}</span></p>
        <RouterLink id="next-h" class="name pn-source-title pn-cover" :to="href(next)">{{ next.title || next.packet_key }}</RouterLink>
        <div class="facts">
          <StageMeter :summary="stageSummary(next)" :yours="next.needs_you" :live="next.runStatus !== 'paused' && LIVE.includes(next.stage)" class="meter" />
          <p v-if="details[next.job_id ?? '']?.worksheet" class="own">
            <b class="pn-num">{{ ownership(details[next.job_id!]!.worksheet!).yours }}</b> of {{ ownership(details[next.job_id!]!.worksheet!).total }} answers are yours
          </p>
          <p v-if="details[next.job_id ?? '']?.state.cruxes.length" class="crux"><span class="diamond" aria-hidden="true" />{{ details[next.job_id!]!.state.cruxes.length }} open cruxes</p>
          <QueueAction class="go" :item="next" :details="details[next.job_id ?? '']" primary />
        </div>
      </article>
      <ul v-if="rest.length" class="rows">
        <li v-for="item in rest" :key="item.submission_id" class="row pn-open-row">
          <div class="title">
            <RouterLink class="name pn-source-title pn-cover" :to="href(item)">{{ item.title || item.packet_key }}</RouterLink>
            <span class="meta"><PStatus v-bind="paperStatus(item)" /><span class="pn-mono pn-faint">{{ item.program_id }}</span></span>
          </div>
          <QueueAction :item="item" :details="details[item.job_id ?? '']" />
          <PIcon class="pn-chev" name="right" :size="16" />
        </li>
      </ul>
      <RouterLink v-if="papers.length > rest.length + (next ? 1 : 0)" class="more" :to="{ name: 'review-queue' }">
        All {{ papers.length }} papers<PIcon name="right" :size="14" />
      </RouterLink>
    </template>
  </section>
</template>

<style scoped>
.panel {
  display: flex;
  flex-direction: column;
}

/* The next paper as a slip lying on the sheet, with your ink down its edge. */
.next {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
  margin-top: var(--pn-space-5);
  padding: var(--pn-space-6) var(--pn-space-6) var(--pn-space-5);
  border-radius: var(--pn-radius-md);
  background: var(--pn-surface);
  box-shadow: inset 3px 0 0 var(--pn-ink), var(--pn-shadow-page);
  transition: box-shadow var(--pn-dur-2) var(--pn-ease), transform var(--pn-dur-2) var(--pn-ease-out);
}
.next::before { display: none; }
.next:hover { box-shadow: inset 3px 0 0 var(--pn-ink), var(--pn-shadow-float); transform: translateY(-1px); }

.kicker {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 4px 12px;
  color: var(--pn-text-faint);
  font-size: var(--pn-text-sm);
}
.kicker > :first-child { color: var(--pn-ink); font-weight: 600; }
.kicker .pn-mono { font-size: 12px; }

.next .name {
  max-width: 34ch;
  color: var(--pn-text);
  font-size: var(--pn-text-xl);
  line-height: 1.16;
}
.next .name:hover { text-decoration: none; }

.facts {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--pn-space-3) var(--pn-space-6);
  margin-top: var(--pn-space-3);
  padding-top: var(--pn-space-4);
  border-top: 1px solid var(--pn-border);
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
}
.facts .meter { min-width: 180px; }
.own b { color: var(--pn-text); font-weight: 600; }
.crux { display: inline-flex; align-items: center; gap: 7px; color: var(--pn-text); font-weight: 550; }
.diamond { width: 7px; height: 7px; background: var(--pn-signal); transform: rotate(45deg); }
.go { margin-left: auto; }

.rows {
  list-style: none;
  margin: var(--pn-space-4) 0 0;
  padding: 0;
}

.row {
  display: flex;
  align-items: center;
  gap: var(--pn-space-4);
  padding: var(--pn-row-y) 0;
  border-bottom: 1px solid var(--pn-border);
}

.title {
  flex: 1;
  min-width: min(100%, 260px);
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.row .name {
  color: var(--pn-text);
  font-size: var(--pn-row-title);
  text-wrap: pretty;
}
.row .name:hover { text-decoration: none; }

.meta {
  display: flex;
  align-items: center;
  gap: var(--pn-space-3);
  font-size: 12.5px;
}

.meta .pn-mono {
  font-size: 12px;
}

.more {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  align-self: flex-start;
  margin-top: var(--pn-space-3);
  font-size: var(--pn-text-sm);
  font-weight: 550;
}
.more :deep(svg) { transition: transform var(--pn-dur-2) var(--pn-ease-out); }
.more:hover :deep(svg) { transform: translateX(3px); }

@container shell-main (max-width: 700px) {
  .next { padding: var(--pn-space-5) var(--pn-space-4); }
  .go { margin-left: 0; }
  .row { flex-wrap: wrap; }
  .row .pn-chev { display: none; }
}
</style>
