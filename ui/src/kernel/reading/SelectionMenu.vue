<script setup lang="ts">
// What to do with selected words: note on them, ask about them, look the term
// up in the source's own notation and terms, or copy them with their page. It
// floats by the selection and goes away on Escape, a click elsewhere or a scroll.
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import PCite from '../record/PCite.vue'
import { useSourceNoun } from '../record/verify'
import type { DefinitionAid } from './types'

const props = defineProps<{
  rect: { left: number; top: number; bottom: number; width: number }
  quote: string | null
  page: number | null
  /** Set once Define was chosen: what the source's lists say about the words. */
  definitions: readonly DefinitionAid[] | null
}>()
const emit = defineEmits<{ note: []; ask: []; define: []; 'ask-meaning': []; span: [spanId: string]; close: [] }>()

const noun = useSourceNoun()
const root = ref<HTMLElement | null>(null)
const copied = ref(false)
const pos = ref({ left: 0, top: 0 })

const term = computed(() => props.quote?.trim() ?? '')
// A term is a few words; longer selections are passages to note or ask about.
const definable = computed(() => term.value.length > 0 && term.value.length <= 60 && term.value.split(/\s+/).length <= 6)

async function place(): Promise<void> {
  await nextTick()
  const el = root.value
  if (!el) return
  const w = el.offsetWidth
  const h = el.offsetHeight
  const left = Math.min(window.innerWidth - w - 8, Math.max(8, props.rect.left + props.rect.width / 2 - w / 2))
  const below = props.rect.bottom + 8
  pos.value = { left, top: below + h > window.innerHeight - 8 ? Math.max(8, props.rect.top - h - 8) : below }
}

async function copy(): Promise<void> {
  if (!props.quote) return
  const where = props.page === null ? '' : ` (p. ${props.page})`
  try {
    await navigator.clipboard.writeText(`“${props.quote}”${where}`)
    copied.value = true
    setTimeout(() => emit('close'), 700)
  } catch {
    copied.value = false
  }
}

function onDown(event: PointerEvent): void {
  if (root.value && !root.value.contains(event.target as Node)) emit('close')
}

watch(() => [props.rect, props.definitions], () => void place(), { deep: true })
onMounted(() => {
  void place()
  // The pointer-up that made the selection must not close the menu it opened.
  setTimeout(() => document.addEventListener('pointerdown', onDown, true), 0)
})
onBeforeUnmount(() => document.removeEventListener('pointerdown', onDown, true))
</script>

<template>
  <div ref="root" class="menu" role="menu" aria-label="Selection" :style="{ left: `${pos.left}px`, top: `${pos.top}px` }" @keydown.esc="emit('close')">
    <div class="acts">
      <button type="button" role="menuitem" class="act" @click="emit('note')">Note <kbd>N</kbd></button>
      <button type="button" role="menuitem" class="act" @click="emit('ask')">Ask the {{ noun() }} <kbd>A</kbd></button>
      <button v-if="definable" type="button" role="menuitem" class="act" :aria-pressed="!!definitions" @click="emit('define')">Define <kbd>D</kbd></button>
      <button v-if="quote" type="button" role="menuitem" class="act" @click="copy">{{ copied ? 'Copied' : 'Quote' }}</button>
    </div>
    <div v-if="definitions" class="defs pn-pencil" aria-live="polite">
      <p class="from"><span class="pn-sign pn-sign--pencil" aria-hidden="true" />From the {{ noun() }}’s notation and terms, matched by pattern</p>
      <template v-if="definitions.length">
        <div v-for="(d, i) in definitions.slice(0, 4)" :key="i" class="def">
          <p class="line"><span class="term">{{ d.term }}</span> <span class="meaning">{{ d.meaning }}</span></p>
          <PCite :quote="d.citation.quote" :status="d.citation.status" :page="d.citation.page ?? null" :lines="2" @open="emit('span', d.citation.span_id)" />
        </div>
      </template>
      <p v-else class="none">Not in the notation or terms found in this text. Those lists are pattern matches and can miss a definition.</p>
      <button type="button" class="act wide" @click="emit('ask-meaning')">Ask what “{{ term }}” means here</button>
    </div>
  </div>
</template>

<style scoped>
/* Your tools for the words you picked: raised, edged in ink along the top. */
.menu {
  position: fixed;
  z-index: 70;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  max-width: min(400px, calc(100vw - 16px));
  background: var(--pn-surface-raised);
  border: 0;
  border-top: 2px solid var(--pn-ink);
  border-radius: var(--pn-radius-md);
  box-shadow:
    inset 0 0 0 1px var(--pn-border),
    var(--pn-shadow-float);
}

.acts {
  display: flex;
}

.act {
  display: inline-flex;
  align-items: center;
  gap: var(--pn-space-2);
  min-height: 40px;
  padding: 0 var(--pn-space-3);
  border: 0;
  background: none;
  color: var(--pn-text);
  font: 500 var(--pn-text-sm) var(--pn-font);
  cursor: pointer;
}

.act + .act {
  border-left: 1px solid var(--pn-border);
}

.act:hover,
.act:focus-visible,
.act[aria-pressed='true'] {
  background: var(--pn-ink-ground);
  color: var(--pn-ink);
}

kbd {
  font: 400 var(--pn-text-xs) var(--pn-font-mono);
  color: var(--pn-text-faint);
}

@media (pointer: coarse) {
  kbd {
    display: none;
  }
}

/* What the lists say is a machine's match: pencil, and signed as one. */
.defs {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
  padding: var(--pn-space-3) var(--pn-space-3) var(--pn-space-3) calc(var(--pn-edge) + var(--pn-space-3));
  border-radius: 0;
}

.defs::before {
  border-radius: 0;
}

.from {
  display: flex;
  align-items: center;
  gap: 6px;
  margin: 0;
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
}

.def {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-1);
}

.line {
  margin: 0;
  font-family: var(--pn-font-source);
  font-size: var(--pn-text-md);
}

.term {
  font-style: italic;
  font-weight: 600;
}

.none {
  margin: 0;
  color: var(--pn-pencil-text);
  font-size: var(--pn-text-sm);
}

.wide {
  justify-content: flex-start;
  padding: 0;
  color: var(--pn-ink);
}

.wide:hover,
.wide:focus-visible {
  background: none;
  text-decoration: underline;
  text-underline-offset: 2px;
}
</style>
