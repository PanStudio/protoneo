<script setup lang="ts">
// An event id in prose, as a link. Clicking opens a card with the event and
// its quotes; each quote opens its span in the source pane.
import { computed, nextTick, onBeforeUnmount, ref } from 'vue'
import { useRecord } from './context'
import EventCard from './EventCard.vue'

const props = defineProps<{ ids: readonly string[]; label: string }>()
const record = useRecord()
const open = ref(false)
const root = ref<HTMLElement | null>(null)
const pop = ref<HTMLElement | null>(null)
const pos = ref<{ left: number; top?: number; bottom?: number }>({ left: 0 })

const entries = computed(() => props.ids.map((id) => record?.event(id) ?? null).filter((e) => e !== null))
const known = computed(() => entries.value.length > 0)

function onDoc(e: MouseEvent): void {
  const t = e.target as Node
  if (root.value?.contains(t) || pop.value?.contains(t)) return
  close()
}

function onKey(e: KeyboardEvent): void {
  if (e.key === 'Escape') close()
}

function onScroll(e: Event): void {
  if (pop.value?.contains(e.target as Node)) return
  close()
}

function close(): void {
  open.value = false
  document.removeEventListener('mousedown', onDoc)
  document.removeEventListener('keydown', onKey)
  window.removeEventListener('scroll', onScroll, true)
}

async function toggle(): Promise<void> {
  if (open.value) return close()
  open.value = true
  document.addEventListener('mousedown', onDoc)
  document.addEventListener('keydown', onKey)
  window.addEventListener('scroll', onScroll, true)
  const r = root.value?.getBoundingClientRect()
  if (r) {
    const left = Math.max(8, Math.min(r.left, window.innerWidth - 436))
    pos.value = r.bottom > window.innerHeight * 0.6 ? { left, bottom: window.innerHeight - r.top + 6 } : { left, top: r.bottom + 6 }
  }
  await nextTick()
}

onBeforeUnmount(close)
</script>

<template>
  <span ref="root" class="ref">
    <button
      type="button"
      :class="['link', { unknown: !known }]"
      :aria-expanded="open"
      :title="known ? `Ledger event${ids.length > 1 ? 's' : ''} ${label}` : `Event ${label} is not in the loaded ledger`"
      @click="toggle"
    >{{ label }}</button>
    <Teleport to="body">
    <div
      v-if="open"
      ref="pop"
      class="pn-event-pop"
      role="dialog"
      :aria-label="`Ledger events ${label}`"
      :style="{ left: `${pos.left}px`, top: pos.top !== undefined ? `${pos.top}px` : undefined, bottom: pos.bottom !== undefined ? `${pos.bottom}px` : undefined }"
    >
      <p v-if="!known" class="pn-faint">These events are not in the loaded ledger.</p>
      <EventCard v-for="e in entries" :key="e.eventId" :entry="e" compact />
      <button v-if="record?.openEvent && entries[0]" type="button" class="more" @click="record.openEvent(entries[0].eventId); close()">
        Open in the record
      </button>
    </div>
    </Teleport>
  </span>
</template>

<style scoped>
.ref {
  position: relative;
  display: inline;
}

/* Event ids in prose read as chips, so references never look like body text. */
.link {
  display: inline-block;
  margin: 0 1px;
  padding: 0 4px;
  border: 0;
  background: var(--pn-accent-soft);
  color: var(--pn-accent);
  font: 500 max(13px, 0.8em) / 1.35 var(--pn-font-mono);
  font-style: normal;
  vertical-align: 0.05em;
  white-space: nowrap;
  cursor: pointer;
}

.link:hover,
.link[aria-expanded='true'] {
  box-shadow: inset 0 0 0 1px var(--pn-accent);
}

.link.unknown {
  background: var(--pn-surface-muted);
  color: var(--pn-text-faint);
}

.pn-event-pop {
  position: fixed;
  z-index: 60;
  width: min(420px, 80vw);
  max-height: 360px;
  overflow: auto;
  display: flex;
  flex-direction: column;
  gap: 14px;
  padding: 14px;
  background: var(--pn-surface-raised);
  border: 0;
  border-radius: var(--pn-radius-md);
  box-shadow: var(--pn-shadow-float);
  font-family: var(--pn-font);
  font-size: var(--pn-text-sm);
  font-style: normal;
  line-height: 1.45;
  white-space: normal;
}

.more {
  align-self: flex-start;
  border: 0;
  padding: 0;
  background: none;
  color: var(--pn-accent);
  font: inherit;
  cursor: pointer;
}
</style>
