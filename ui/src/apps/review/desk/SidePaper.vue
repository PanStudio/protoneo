<script setup lang="ts">
// The paper beside your review, and the notes you made while reading it a tab
// away. A note's passage opens in the paper, and a citation always brings the
// paper back. On a narrow screen the side covers the form until you go back.
import { computed, defineAsyncComponent, nextTick, ref, watch } from 'vue'
import { useNotesStore } from '../../../kernel/reading/notes'
import { spanPlace } from '../../../kernel/reading/room'
import RoomTabs, { type RoomGroup } from '../../../kernel/reading/RoomTabs.vue'
import SourceViewer from '../../../kernel/source/SourceViewer.vue'
import { useSourceStore } from '../../../kernel/stores/source'

type Side = 'paper' | 'notes'

const props = defineProps<{ sourceId: string; open: boolean; runId?: string | null }>()
const emit = defineEmits<{ close: []; note: [] }>()
const focus = defineModel<string | null>('focus', { required: true })
// The notes arrive on first use, so the form's own load stays as it was.
const NotesPanel = defineAsyncComponent(() => import('../../../kernel/reading/NotesPanel.vue'))

const side = ref<Side>('paper')
const active = ref<string | null>(null)
const composing = ref(false)
const body = ref<HTMLElement | null>(null)
const notes = computed(() => useNotesStore(props.sourceId))
const source = computed(() => useSourceStore(props.sourceId))
const order = computed(() => new Map(source.value.spans.map((s, i) => [s.spanId, i])))
const spanById = computed(() => new Map(source.value.spans.map((s) => [s.spanId, s])))
const placeOf = (id: string) => spanPlace(spanById.value.get(id))

const groups = computed<RoomGroup[]>(() => [
  { id: 'source', label: 'Paper', sign: 'paper', tabs: [{ id: 'paper', label: 'Paper' }] },
  { id: 'yours', label: 'Notes', sign: 'ink', tabs: [{ id: 'notes', label: 'Your notes', count: notes.value.notes.length || null }] },
])

// Each side keeps its own place: back on the paper you are where you left it.
const kept: Record<Side, number> = { paper: 0, notes: 0 }
async function show(next: Side): Promise<void> {
  if (next === side.value) return
  const pane = body.value
  if (pane) kept[side.value] = pane.scrollTop
  side.value = next
  await nextTick()
  if (pane) pane.scrollTop = kept[next]
}

function toPassage(spanId: string): void {
  emit('note')
  focus.value = spanId
}

const viewer = ref<InstanceType<typeof SourceViewer> | null>(null)
/** Brings the paper forward on a span, the one it already shows included. */
async function cite(spanId: string): Promise<void> {
  if (focus.value !== spanId) return void (focus.value = spanId)
  await show('paper')
  await viewer.value?.reveal(spanId)
}
defineExpose({ cite })

watch(focus, (id) => id && void show('paper'))
watch(() => props.sourceId, (id) => id && void notes.value.load(), { immediate: true })
</script>

<template>
  <div :class="['side-paper', { open }]">
    <header class="head">
      <button type="button" class="back" @click="emit('close')">Back to the form</button>
      <RoomTabs :model-value="side" :groups="groups" @update:model-value="show($event as Side)" />
    </header>
    <div ref="body" class="body">
      <SourceViewer v-show="side === 'paper'" ref="viewer" :source-id="sourceId" :focus-span-id="focus" :rail="false" @span-click="focus = $event" />
      <NotesPanel
        v-if="side === 'notes'"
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
