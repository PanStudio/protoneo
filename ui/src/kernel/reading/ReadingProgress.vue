<script setup lang="ts">
// Where the reader is in the document and how much of it they have seen: the
// page, then a thin rule with the pages seen filled in and a tick at the place.
// It keeps the reading clock and opens the reading log: time on the paper, each
// section read or skimmed, and what the review leans on that is still unread.
import { computed, defineAsyncComponent, effectScope, inject, ref } from 'vue'
import type { PdfPosition } from '../source/PdfPane.vue'
import PPopover from '../ui/PPopover.vue'
import { progressOf, runsOf } from './progress'
import { RELIED_ON } from './relied'

const ReadingLog = defineAsyncComponent(() => import('./ReadingLog.vue'))

const props = defineProps<{ position: PdfPosition; sourceId: string }>()
const emit = defineEmits<{ heading: [spanId: string] }>()

const progress = computed(() => {
  const p = progressOf(props.sourceId)
  return p && p.pages === props.position.pages ? p : null
})
const runs = computed(() => (progress.value ? runsOf(progress.value.read) : []))
const percent = computed(() => Math.round((progress.value?.share ?? 0) * 100))
const summary = computed(() => {
  const read = progress.value?.read.size ?? 0
  return `${read} of ${props.position.pages} ${props.position.pages === 1 ? 'page' : 'pages'} seen, ${Math.round(props.position.fraction * 100)}% through`
})

const relied = inject(RELIED_ON, null)
const el = ref<HTMLElement | null>(null)
const open = ref(false)
// On a phone the pages may sit behind another tab; time counts only while they show.
const shown = () => !!el.value && (typeof el.value.checkVisibility === 'function' ? el.value.checkVisibility() : el.value.offsetParent !== null)
// The clock follows the pages in: it has nothing to count before them. Its scope ends with this one.
const clock = effectScope()
void import('./clock').then(({ sectionsFor, useReadingClock }) => {
  if (clock.active) clock.run(() => useReadingClock({ sourceId: () => props.sourceId, sections: () => sectionsFor(props.sourceId), seen: () => props.position.seen, shown }))
})

function go(spanId: string): void {
  open.value = false
  emit('heading', spanId)
}
</script>

<template>
  <PPopover v-model:open="open" width="400px" align="start">
    <template #trigger>
      <button ref="el" type="button" class="progress" :title="`${summary}. Your reading, by section`" :aria-label="`${summary}. Your reading, by section`">
        <span class="pn-num line">p. {{ position.page }} of {{ position.pages }}<span v-if="percent" class="read"> · {{ percent }}% seen</span></span>
        <span class="rule" aria-hidden="true">
          <span v-for="[a, b] in runs" :key="a" class="run" :style="{ left: `${((a - 1) / position.pages) * 100}%`, width: `${((b - a + 1) / position.pages) * 100}%` }" />
          <span class="here" :style="{ left: `${position.fraction * 100}%` }" />
        </span>
      </button>
    </template>
    <ReadingLog v-if="open" :source-id="sourceId" :relied="relied" @heading="go" />
  </PPopover>
</template>

<style scoped>
.progress {
  flex: none;
  display: inline-flex;
  flex-direction: column;
  gap: 3px;
  width: var(--pn-place-w);
  margin: 0;
  padding: 0;
  border: 0;
  background: none;
  font: inherit;
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
  text-align: left;
  cursor: pointer;
}

.progress:hover,
.progress[data-state='open'] {
  color: var(--pn-text);
}

.progress:focus-visible {
  outline: var(--pn-focus-ring);
  outline-offset: 3px;
}

.line {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.read {
  color: var(--pn-text-faint);
}

.rule {
  position: relative;
  display: block;
  height: 2px;
  background: var(--pn-border);
}

.run {
  position: absolute;
  top: 0;
  bottom: 0;
  background: var(--pn-text-muted);
}

.here {
  position: absolute;
  top: -2px;
  width: 2px;
  height: 6px;
  margin-left: -1px;
  background: var(--pn-text);
}

/* A narrow column keeps the page and leaves the share read to the tooltip. */
@container doc (max-width: 600px) {
  .read {
    display: none;
  }
}

/* A phone does the same. */
@container surface (max-width: 639px) {
  .progress {
    width: auto;
  }

  .read {
    display: none;
  }
}

@media (prefers-reduced-motion: no-preference) {
  .run {
    transition: width var(--pn-dur-3) var(--pn-ease);
  }
}
</style>
