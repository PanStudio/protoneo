<script setup lang="ts">
// The program's index: its sections in order with their counts, the one in
// view marked in ink. Beside the document on a wide sheet; on a narrow one a
// strip under the drive bar that scrolls sideways.
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'

export interface IndexEntry {
  id: string
  label: string
  count?: string | null
  /** Something here waits on you. */
  flag?: boolean
}

const props = defineProps<{ entries: IndexEntry[] }>()
const active = ref<string | null>(null)
const strip = ref<HTMLElement | null>(null)
let frame = 0

function measure(): void {
  frame = 0
  let current = props.entries[0]?.id ?? null
  for (const e of props.entries) {
    const el = document.getElementById(e.id)
    if (el && el.getBoundingClientRect().top <= 180) current = e.id
  }
  const root = document.documentElement
  if (window.scrollY > 0 && window.innerHeight + window.scrollY >= root.scrollHeight - 4) current = props.entries.at(-1)?.id ?? current
  active.value = current
}

function onScroll(): void {
  if (!frame) frame = requestAnimationFrame(measure)
}

function jump(id: string): void {
  document.getElementById(id)?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  active.value = id
}

// On the strip, keep the marked section in sight without moving the page.
watch(active, async (id) => {
  await nextTick()
  const box = strip.value
  const link = box?.querySelector<HTMLElement>(`[data-id="${id}"]`)
  if (!box || !link || box.scrollWidth <= box.clientWidth) return
  box.scrollTo({ left: Math.max(0, link.offsetLeft - 24), behavior: 'smooth' })
})

onMounted(() => {
  window.addEventListener('scroll', onScroll, { passive: true })
  measure()
})
onBeforeUnmount(() => {
  window.removeEventListener('scroll', onScroll)
  if (frame) cancelAnimationFrame(frame)
})
watch(() => props.entries.map((e) => e.id).join(), () => void nextTick(measure))
</script>

<template>
  <nav class="index" aria-label="Sections of this program">
    <ol ref="strip">
      <li v-for="e in entries" :key="e.id">
        <a
          :href="`#${e.id}`"
          :data-id="e.id"
          :class="{ on: active === e.id }"
          :aria-current="active === e.id ? 'location' : undefined"
          @click.prevent="jump(e.id)"
        >
          <span class="label">{{ e.label }}</span>
          <span v-if="e.flag" class="pn-sign pn-sign--ink" aria-hidden="true" />
          <span v-if="e.count" class="n">{{ e.count }}</span>
        </a>
      </li>
    </ol>
  </nav>
</template>

<style scoped>
.index {
  position: sticky;
  top: calc(var(--pn-above, 0px) + var(--pn-space-5));
  z-index: 2;
}

ol {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  border-left: 1px solid var(--pn-border);
}

a {
  display: flex;
  align-items: center;
  gap: var(--pn-space-2);
  min-height: 34px;
  margin-left: -1px;
  padding: 4px 0 4px var(--pn-space-3);
  border-left: 2px solid transparent;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
  text-decoration: none;
  transition: color var(--pn-dur-1) var(--pn-ease), border-color var(--pn-dur-2) var(--pn-ease);
}

a:hover {
  color: var(--pn-text);
  text-decoration: none;
}

a.on {
  border-left-color: var(--pn-ink);
  color: var(--pn-text);
  font-weight: 550;
}

a > * {
  white-space: nowrap;
}

.n {
  margin-left: auto;
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
  font-weight: 400;
  font-variant-numeric: tabular-nums;
}

/* A narrow sheet: one strip under the drive bar, scrolled sideways. */
@container shell-main (max-width: 900px) {
  .index {
    top: var(--pn-above, 0px);
    margin-inline: calc(-1 * var(--pn-page-pad));
    padding-inline: var(--pn-page-pad);
    background: var(--pn-bg);
    border-bottom: 1px solid var(--pn-border);
  }

  ol {
    flex-direction: row;
    gap: var(--pn-space-4);
    overflow-x: auto;
    border-left: 0;
    scrollbar-width: none;
  }

  a {
    min-height: 44px;
    margin: 0 0 -1px;
    padding: 0;
    border-left: 0;
    border-bottom: 2px solid transparent;
  }

  a.on {
    border-bottom-color: var(--pn-ink);
  }

  .n {
    margin-left: 0;
  }
}
</style>
