<script setup lang="ts">
// One source on its own: the rendered document with span highlights and a
// full-text search over its spans. A result opens its span in place.
import { ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import type { components } from '../api/schema'
import { ApiError } from '../api/problem'
import { useKernelServices } from '../services'
import { useSourceStore } from '../stores/source'
import PPage from '../ui/PPage.vue'
import SourceViewer from './SourceViewer.vue'

type Hit = components['schemas']['SearchHitOut']

const props = defineProps<{ sourceId: string; focusSpanId: string | null }>()
const { api } = useKernelServices()
const router = useRouter()
const store = useSourceStore(props.sourceId)
const q = ref('')
const hits = ref<Hit[] | null>(null)
const searching = ref(false)
const error = ref<string | null>(null)
const focus = ref<string | null>(props.focusSpanId)

async function search(): Promise<void> {
  if (!q.value.trim()) {
    hits.value = null
    return
  }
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

function open(h: Hit): void {
  focus.value = h.span_id
  void router.replace({ query: { span: h.span_id } })
}

watch(() => props.focusSpanId, (s) => (focus.value = s))
</script>

<template>
  <PPage :crumbs="[{ label: 'Sources', to: '/sources' }]" :title="store.source?.title ?? 'Source'" wide>
    <template #meta>
      <span v-if="store.source">{{ store.spans.length }} spans</span>
      <span class="pn-mono pn-faint">{{ sourceId }}</span>
    </template>
    <div class="layout">
      <aside class="search">
        <form @submit.prevent="search">
          <input v-model="q" class="pn-input" type="search" placeholder="Search this source" aria-label="Search this source" />
        </form>
        <p v-if="searching" class="pn-faint">Searching.</p>
        <p v-else-if="error" class="err">{{ error }}</p>
        <p v-else-if="hits && !hits.length" class="pn-faint">No span matches.</p>
        <button v-for="h in hits ?? []" :key="h.span_id" type="button" :class="['hit', { on: focus === h.span_id }]" @click="open(h)">
          <span class="pn-mono pn-faint">s:{{ String(h.seq).padStart(3, '0') }} · {{ h.kind }}</span>
          <span class="txt">{{ h.text }}</span>
        </button>
      </aside>
      <SourceViewer class="doc" :source-id="sourceId" :focus-span-id="focus" />
    </div>
  </PPage>
</template>

<style scoped>
.layout {
  display: grid;
  grid-template-columns: 300px minmax(0, 1fr);
  gap: 24px;
  align-items: start;
}

.search {
  position: sticky;
  top: 12px;
  display: flex;
  flex-direction: column;
  gap: 6px;
  max-height: calc(100vh - 24px);
  overflow: auto;
}

.hit {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 8px;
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
  font-size: 14px;
}

.err {
  color: var(--pn-danger);
  font-size: var(--pn-text-sm);
}

@media (max-width: 900px) {
  .layout {
    grid-template-columns: minmax(0, 1fr);
  }

  .search {
    position: static;
    max-height: none;
  }
}
</style>
