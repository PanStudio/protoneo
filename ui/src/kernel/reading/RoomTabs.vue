<script setup lang="ts">
// The inspector's header: one row of views, sorted by whose work each shows.
// The paper's own tools first, then the work of the app's machines, then your
// notes, each group under its material's sign. The open group spreads its
// views; the others fold to their name and what waits in them, and open again
// on the view last used there. A view with a key shows it. Where the row cannot
// hold every word, a folded group keeps only its sign and what waits in it.
import { TabsList, TabsRoot, TabsTrigger } from 'reka-ui'
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import PButton from '../ui/PButton.vue'

export interface RoomTab {
  id: string
  /** The view's full name, as a screen reader says it. */
  label: string
  /** The shorter name shown inside its group, where the group says the rest. */
  short?: string
  count?: number | null
  /** The single key that opens the view. */
  keyHint?: string
}

export interface RoomGroup {
  id: string
  label: string
  sign: 'paper' | 'pencil' | 'ink'
  tabs: readonly RoomTab[]
}

const props = defineProps<{
  groups: readonly RoomGroup[]
  /** Where the pane is a sheet, whether it is folded to this row; null where it is not a sheet. */
  folded?: boolean | null
}>()
const emit = defineEmits<{ open: []; toggle: [] }>()
const model = defineModel<string>({ required: true })

/** Picking a view, the one already open included, opens a folded sheet on it. */
function pick(id: string): void {
  model.value = id
  emit('open')
}
const list = ref<{ $el?: HTMLElement } | null>(null)
const head = ref<HTMLElement | null>(null)

const last = reactive(new Map<string, string>())
const openId = computed(() => props.groups.find((g) => g.tabs.some((t) => t.id === model.value))?.id ?? props.groups[0]?.id)
watch([model, openId], ([tab, group]) => group && last.set(group, tab), { immediate: true })

const view = computed(() =>
  props.groups.map((g) => {
    const open = g.id === openId.value || g.tabs.length === 1
    const back = g.tabs.find((t) => t.id === last.get(g.id)) ?? g.tabs[0]!
    const waiting = g.tabs.reduce((n, t) => n + (t.count ?? 0), 0)
    return { ...g, open, back, waiting }
  }),
)

// A folded group gives way to its views as it opens; the keyboard stays on the one chosen.
watch(model, async () => {
  if (!list.value?.$el?.contains(document.activeElement)) return
  await nextTick()
  const el = list.value?.$el?.querySelector<HTMLElement>('[aria-selected="true"]')
  if (el && document.activeElement !== el) el.focus()
})

// Measured, not guessed from a width: the row is tight only while its words overflow it.
// Set on the element itself, so the fold lands in the same frame as the measure.
// The room's reads land a few at a time, so a change measures once, in the next
// frame, instead of forcing a layout of the whole page after every render.
function fit(): void {
  const row = list.value?.$el
  if (!head.value || !row) return
  delete head.value.dataset.tight
  if (row.scrollWidth > row.clientWidth + 1) head.value.dataset.tight = ''
}
let frame = 0
function fitSoon(): void {
  frame ||= requestAnimationFrame(() => {
    frame = 0
    fit()
  })
}
let watcher: ResizeObserver | null = null
onMounted(() => {
  // Asking for fonts.ready lays the page out there and then, so it is asked in the frame too.
  frame = requestAnimationFrame(() => {
    frame = 0
    void document.fonts?.ready.then(fitSoon)
    fit()
  })
  if (typeof ResizeObserver === 'undefined' || !list.value?.$el) return
  watcher = new ResizeObserver(fit)
  watcher.observe(list.value.$el)
})
onBeforeUnmount(() => {
  watcher?.disconnect()
  cancelAnimationFrame(frame)
})
watch(view, fitSoon)
</script>

<template>
  <div ref="head" class="room-head">
    <TabsRoot v-model="model" activation-mode="manual" as-child>
      <TabsList ref="list" class="views" aria-label="Reading views">
        <div v-for="g in view" :key="g.id" role="none" :class="['group', { open: g.open }]" :data-group="g.id">
          <span :class="['pn-sign', `pn-sign--${g.sign}`]" aria-hidden="true" />
          <template v-if="g.open">
            <span v-if="g.tabs.length > 1" class="name" aria-hidden="true">{{ g.label }}</span>
            <TabsTrigger
              v-for="t in g.tabs"
              :key="t.id"
              :value="t.id"
              :class="['tab', { on: model === t.id }]"
              :aria-label="t.short ? t.label : undefined"
              :title="g.tabs.length === 1 ? t.label : undefined"
              :aria-keyshortcuts="t.keyHint"
              @click="pick(t.id)"
            >
              <span class="word">{{ t.short ?? t.label }}</span>
              <span v-if="t.count" class="count pn-num">{{ t.count }}</span>
              <kbd v-if="t.keyHint" class="key" aria-hidden="true">{{ t.keyHint }}</kbd>
            </TabsTrigger>
          </template>
          <TabsTrigger v-else :value="g.back.id" class="tab fold" :aria-label="`${g.label}: ${g.back.label}`" :title="g.label" @click="pick(g.back.id)">
            <span class="word">{{ g.label }}</span>
            <span v-if="g.waiting" class="count pn-num">{{ g.waiting }}</span>
          </TabsTrigger>
        </div>
      </TabsList>
    </TabsRoot>
    <PButton
      v-if="folded != null"
      :class="['sheet', { folded }]"
      variant="ghost"
      size="sm"
      icon="down"
      :aria-expanded="!folded"
      :label="folded ? 'Open the side pane' : 'Fold the side pane away'"
      :title="folded ? 'Open the side pane' : 'Fold the side pane away (Esc)'"
      @click="emit('toggle')"
    />
  </div>
</template>

<style scoped>
.room-head {
  container: room-head / inline-size;
  display: flex;
  align-items: center;
  position: sticky;
  z-index: 5;
  top: 0;
  border-bottom: 1px solid var(--pn-border);
  background: var(--pn-bg);
}

.views {
  flex: 1;
  min-width: 0;
  display: flex;
  align-items: stretch;
  min-height: 44px;
  padding-inline: var(--pn-space-2);
  overflow-x: auto;
  scrollbar-width: none;
}

.group {
  flex: none;
  display: flex;
  align-items: center;
  gap: 10px;
  padding-inline: 6px;
}

/* Groups part on a short hairline, not a box: the row stays one line of words. */
.group + .group {
  background: linear-gradient(var(--pn-border), var(--pn-border)) 0 50% / 1px 16px no-repeat;
  padding-left: var(--pn-space-3);
}

/* Your own work keeps the far end of the row. */
.group:last-child:not(:first-child) {
  margin-left: auto;
}

.group .pn-sign {
  height: 11px;
}

.group .pn-sign--paper {
  width: 7px;
}

.name {
  margin-right: calc(-1 * var(--pn-space-1));
  color: var(--pn-text-faint);
  font: 600 var(--pn-label-size) / 1 var(--pn-font);
  letter-spacing: 0.06em;
  text-transform: uppercase;
}

.tab {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  align-self: stretch;
  padding: 0 1px;
  border: 0;
  background: none;
  color: var(--pn-text-muted);
  font: 500 var(--pn-text-sm) var(--pn-font);
  white-space: nowrap;
  cursor: pointer;
  box-shadow: inset 0 -2px 0 transparent;
  transition:
    color var(--pn-dur-1) var(--pn-ease),
    box-shadow var(--pn-dur-2) var(--pn-ease);
}

.tab:hover {
  color: var(--pn-text);
  box-shadow: inset 0 -2px 0 var(--pn-border-strong);
}

.tab.on {
  color: var(--pn-text);
  box-shadow: inset 0 -2px 0 var(--pn-ink);
}

.tab:focus-visible {
  outline: 2px solid var(--pn-ink);
  outline-offset: -4px;
  border-radius: var(--pn-radius-sm);
}

.fold {
  color: var(--pn-text-faint);
}

.count {
  min-width: 18px;
  padding: 0 5px;
  border-radius: var(--pn-radius-pill);
  background: var(--pn-surface-muted);
  color: var(--pn-text-muted);
  font-size: var(--pn-text-xs);
  line-height: 18px;
  text-align: center;
}

.tab.on .count {
  background: var(--pn-ink-soft);
  color: var(--pn-ink);
}

.key {
  min-width: 16px;
  padding: 0 3px;
  border-bottom-width: 1px;
  color: var(--pn-text-faint);
  font: 500 10px / 15px var(--pn-font-mono);
  opacity: 0.8;
}

.tab:hover .key,
.tab.on .key {
  opacity: 1;
}

@media (prefers-reduced-motion: no-preference) {
  .group.open .tab {
    animation: tab-in var(--pn-dur-2) var(--pn-ease-out) both;
  }
}

@keyframes tab-in {
  from {
    opacity: 0;
    transform: translateX(-4px);
  }
}

/* The sheet's handle: down folds it away, up opens it. */
.sheet {
  flex: none;
  margin-right: var(--pn-space-2);
}

.sheet :deep(svg) {
  transition: transform var(--pn-dur-2) var(--pn-ease);
}

.sheet.folded :deep(svg) {
  transform: rotate(180deg);
}

/* A touch screen has no keys to show, and a narrow pane keeps the names only. */
@media (pointer: coarse) {
  .key {
    display: none;
  }
}

@container surface (max-width: 639px) {
  .key {
    display: none;
  }
}

@container room-head (max-width: 519px) {
  .name {
    display: none;
  }
}

/* Narrower still, the keys stay on the views' own pages and in the key list. */
@container room-head (max-width: 459px) {
  .key {
    display: none;
  }

  /* The first sign keeps the line of the surface's tabs above it. */
  .views {
    padding-inline: var(--pn-space-2) var(--pn-space-1);
  }

  .group {
    gap: 6px;
    padding-inline: 3px;
  }

  .group + .group {
    padding-left: var(--pn-space-2);
  }
}

/* A tight row: the words close up, and a group you are not in keeps its sign and
   what waits in it; its name is still read out. */
.room-head[data-tight] .group {
  gap: 4px;
}

.room-head[data-tight] .group + .group {
  padding-left: var(--pn-space-1);
}

.room-head[data-tight] .group:not(:has(.tab.on)) .tab:has(.count) .word {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip: rect(0 0 0 0);
  white-space: nowrap;
}
</style>
