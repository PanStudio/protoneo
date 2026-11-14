<script setup lang="ts">
// The paper beside your review or the report: the paper, any supplementary
// files, and the notes you made while reading it, each a tab away. A note's
// passage opens in the paper, and a citation always brings its source back.
// On a narrow screen the side covers the page until you go back.
import { computed, defineAsyncComponent, nextTick, ref, watch } from 'vue'
import { useNotesStore } from '../../../kernel/reading/notes'
import { spanPlace } from '../../../kernel/reading/room'
import RoomTabs, { type RoomGroup } from '../../../kernel/reading/RoomTabs.vue'
import type { Anchor } from '../../../kernel/source/adapters'
import SourceViewer from '../../../kernel/source/SourceViewer.vue'
import { useSourceStore } from '../../../kernel/stores/source'

const NOTES = 'notes'

const props = withDefaults(defineProps<{ sourceIds: readonly string[]; open: boolean; runId?: string | null; anchors?: readonly Anchor[]; back?: string }>(), {
  runId: null,
  anchors: () => [],
  back: 'Back to the form',
})
const emit = defineEmits<{ close: []; note: [] }>()
const focus = defineModel<string | null>('focus', { required: true })
// The notes arrive on first use, so the page's own load stays as it was.
const NotesPanel = defineAsyncComponent(() => import('../../../kernel/reading/NotesPanel.vue'))

// The tab on show is a source's id or the notes; the viewer keeps the last source.
const paper = computed(() => props.sourceIds[0] ?? '')
const side = ref(paper.value)
const shown = ref(paper.value)
const active = ref<string | null>(null)
const composing = ref(false)
const body = ref<HTMLElement | null>(null)
// Notes are made in the reading room, on the paper itself.
const notes = computed(() => useNotesStore(paper.value))
const source = computed(() => useSourceStore(paper.value))
const order = computed(() => new Map(source.value.spans.map((s, i) => [s.spanId, i])))
const spanById = computed(() => new Map(source.value.spans.map((s) => [s.spanId, s])))
const placeOf = (id: string) => spanPlace(spanById.value.get(id))

const groups = computed<RoomGroup[]>(() => [
  {
    id: 'source',
    label: 'Paper',
    sign: 'paper',
    tabs: props.sourceIds.map((id, i) => ({ id, label: i === 0 ? 'Paper' : props.sourceIds.length > 2 ? `Supplement ${i}` : 'Supplement' })),
  },
  { id: 'yours', label: 'Notes', sign: 'ink', tabs: [{ id: NOTES, label: 'Your notes', count: notes.value.notes.length || null }] },
])

// Span ids are "<source_id>:<seq>"; the prefix names the source.
function sourceOf(spanId: string): string {
  const prefix = spanId.includes(':') ? spanId.slice(0, spanId.lastIndexOf(':')) : ''
  return props.sourceIds.includes(prefix) ? prefix : paper.value
}
const shownAnchors = computed(() => props.anchors.filter((a) => sourceOf(a.span_id) === shown.value))

// Each tab keeps its own place: back on the paper you are where you left it.
const kept = new Map<string, number>()
async function show(next: string): Promise<void> {
  if (next === side.value) return
  const pane = body.value
  if (pane) kept.set(side.value, pane.scrollTop)
  side.value = next
  if (next !== NOTES) shown.value = next
  await nextTick()
  if (pane) pane.scrollTop = kept.get(next) ?? 0
}

function toPassage(spanId: string): void {
  emit('note')
  focus.value = spanId
}

const viewer = ref<InstanceType<typeof SourceViewer> | null>(null)
/** Brings a span's source forward on it, the span already in focus included. */
async function cite(spanId: string): Promise<void> {
  if (focus.value !== spanId) return void (focus.value = spanId)
  await show(sourceOf(spanId))
  await viewer.value?.reveal(spanId)
}
defineExpose({ cite })

watch(focus, (id) => id && void show(sourceOf(id)))
// A hidden side has nowhere to scroll: once it covers the page and the paper has
// refitted its width, find the focus again.
watch(
  () => props.open,
  async (open) => {
    if (!open || !focus.value || side.value === NOTES) return
    await new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)))
    await viewer.value?.reveal(focus.value)
  },
)
watch(
  paper,
  (id) => {
    side.value = shown.value = id
    kept.clear()
    if (id) void notes.value.load()
  },
  { immediate: true },
)
</script>

<template>
  <div :class="['side-paper', { open }]">
    <header class="head">
      <button type="button" class="back" @click="emit('close')">{{ back }}</button>
      <RoomTabs :model-value="side" :groups="groups" @update:model-value="show($event)" />
    </header>
    <div ref="body" class="body">
      <SourceViewer v-show="side !== NOTES" ref="viewer" :source-id="shown" :anchors="shownAnchors" :focus-span-id="focus" :rail="false" @span-click="focus = $event" />
      <NotesPanel
        v-if="side === NOTES"
        class="notes"
        v-model:composing="composing"
        v-model:active="active"
        :store="notes"
        :passage="null"
        :order="order"
        :place-of="placeOf"
        :run-id="runId"
        @span="toPassage"
      />
    </div>
  </div>
</template>

<style scoped>
.side-paper {
  --viewer-bg: var(--pn-well);
  display: flex;
  flex-direction: column;
  height: 100%;
  background: var(--pn-well);
}

/* The tabs stay put and the side scrolls under them, so the paper's own bar
   can stick right below. */
.head {
  flex: none;
}

.body {
  flex: 1;
  min-height: 0;
  overflow: auto;
  overscroll-behavior: contain;
  padding: 0 var(--pn-space-4) var(--pn-space-5);
}

.notes {
  margin-top: var(--pn-space-3);
}

.back {
  display: none;
  width: 100%;
  min-height: 44px;
  padding: 0 var(--pn-space-4);
  border: 0;
  border-bottom: 1px solid var(--pn-border);
  background: var(--pn-surface);
  color: var(--pn-accent);
  font: 500 var(--pn-text-sm) var(--pn-font);
  text-align: left;
  cursor: pointer;
}

@media (max-width: 960px) {
  .side-paper:not(.open) {
    display: none;
  }

  .side-paper.open {
    position: fixed;
    inset: 0;
    z-index: 30;
    height: auto;
  }

  .open .back {
    display: block;
  }
}
</style>
