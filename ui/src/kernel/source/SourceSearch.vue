<script setup lang="ts">
// Full-text search over one source's spans. Results open under the field and a
// result is handed to the page to reveal.
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { ApiError } from '../api/problem'
import type { components } from '../api/schema'
import { useSourceNoun } from '../record/verify'
import { useKernelServices } from '../services'

type Hit = components['schemas']['SearchHitOut']

const props = defineProps<{ sourceId: string; activeSpanId: string | null }>()
const emit = defineEmits<{ open: [spanId: string] }>()
const { api } = useKernelServices()

const noun = useSourceNoun()
const root = ref<HTMLElement | null>(null)
const field = ref<HTMLInputElement | null>(null)
const q = ref('')
const hits = ref<Hit[] | null>(null)
const searching = ref(false)
const error = ref<string | null>(null)
const open = ref(false)

async function search(): Promise<void> {
  if (!q.value.trim()) {
    hits.value = null
    open.value = false
    return
  }
  open.value = true
  searching.value = true
  error.value = null
  try {
    const body = await api.get('/api/v1/sources/{id}/search', { path: { id: props.sourceId }, query: { q: q.value.trim(), k: 20 } })
    hits.value = (Array.isArray(body) ? body : ((body as { items?: Hit[] }).items ?? [])) as Hit[]
  } catch (cause) {
    error.value = cause instanceof ApiError ? (cause.detail ?? cause.message) : String(cause)
  } finally {
    searching.value = false
  }
}

function onDoc(event: MouseEvent): void {
  if (root.value && !root.value.contains(event.target as Node)) open.value = false
}
// A field squeezed on a phone asks in one word rather than cutting its sentence.
const narrow = ref(false)
const sizes = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(([e]) => (narrow.value = (e?.contentRect.width ?? Infinity) < 150))
onMounted(() => {
  document.addEventListener('click', onDoc)
  if (root.value) sizes?.observe(root.value)
})
onBeforeUnmount(() => {
  document.removeEventListener('click', onDoc)
  sizes?.disconnect()
})

defineExpose({ focus: () => field.value?.focus() })
</script>

<template>
  <div ref="root" class="search" @keydown.esc="open = false">
    <form @submit.prevent="search">
      <input ref="field" v-model="q" class="pn-input" type="search" :placeholder="narrow ? 'Search' : `Search the ${noun()}`" :aria-label="`Search the ${noun()}`" @focus="open = hits !== null" />
    </form>
    <div v-if="open" class="results">
      <p v-if="searching" class="pn-faint line">Searching.</p>
      <p v-else-if="error" class="err line">{{ error }}</p>
      <p v-else-if="hits && !hits.length" class="pn-faint line">No span matches.</p>
      <button v-for="h in hits ?? []" :key="h.span_id" type="button" :class="['hit', { on: activeSpanId === h.span_id }]" @click="emit('open', h.span_id)">
        <span class="tag pn-faint">s:{{ String(h.seq).padStart(3, '0') }} · {{ h.kind }}</span>
        <span class="txt">{{ h.text }}</span>
      </button>
    </div>
  </div>
</template>

<style scoped>
.search {
  position: relative;
  width: min(260px, 100%);
}

.results {
  position: absolute;
  top: calc(100% + 6px);
  right: 0;
  z-index: 30;
  display: flex;
  flex-direction: column;
  width: 420px;
  max-width: calc(100vw - 2 * var(--pn-space-3));
  max-height: 60vh;
  overflow: auto;
  padding: 6px;
  background: var(--pn-surface-raised);
  border: 0;
  border-radius: var(--pn-radius-md);
  box-shadow: var(--pn-shadow);
}

.line {
  padding: var(--pn-space-2);
  font-size: var(--pn-text-sm);
}

.err {
  color: var(--pn-danger);
}

.hit {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: var(--pn-space-2);
  border: 0;
  border-left: 2px solid var(--pn-border);
  background: none;
  text-align: left;
  font: 400 var(--pn-text-sm) var(--pn-font);
  color: var(--pn-text);
  cursor: pointer;
}

.hit:hover,
.hit.on {
  border-left-color: var(--pn-accent);
  background: var(--pn-surface-muted);
}

.txt {
  display: -webkit-box;
  -webkit-line-clamp: 3;
  line-clamp: 3;
  -webkit-box-orient: vertical;
  overflow: hidden;
  font-family: var(--pn-font-read);
  font-size: var(--pn-text-sm);
  line-height: 1.4;
}

.tag {
  font-family: var(--pn-font-mono);
  font-size: var(--pn-text-xs);
}
</style>
