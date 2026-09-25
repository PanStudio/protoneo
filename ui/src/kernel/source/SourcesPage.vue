<script setup lang="ts">
// Sources on this server, with upload.
import { onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { formatTime } from '../run/display'
import { useSourcesStore } from '../stores/sources'
import type { SourceInfo } from './adapters'
import SourceUpload from './SourceUpload.vue'

const sources = useSourcesStore()
const router = useRouter()

onMounted(() => void sources.load())

function opened(source: SourceInfo): void {
  void router.push({ name: 'source', params: { sourceId: source.sourceId } })
}
</script>

<template>
  <div class="sources">
    <h1>Sources</h1>
    <SourceUpload @ready="opened" />
    <p v-if="sources.status === 'error'" class="error">Could not list sources: {{ sources.error?.message }}</p>
    <p v-else-if="sources.status === 'ready' && sources.items.length === 0" class="muted">No sources yet.</p>
    <ul v-if="sources.items.length > 0" class="list">
      <li v-for="s in sources.items" :key="s.sourceId">
        <RouterLink :to="{ name: 'source', params: { sourceId: s.sourceId } }">{{ s.title }}</RouterLink>
        <span class="muted">{{ s.mime || s.kind }}</span>
        <span class="muted">{{ s.status }}</span>
        <span class="muted">{{ formatTime(s.createdAt) }}</span>
      </li>
    </ul>
  </div>
</template>

<style scoped>
.sources {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-4);
}

h1 {
  font-size: 20px;
}

.list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  border: 1px solid var(--pn-border);
  border-radius: var(--pn-radius);
  background: var(--pn-surface);
}

.list li {
  display: flex;
  flex-wrap: wrap;
  gap: var(--pn-space-3);
  padding: var(--pn-space-2) var(--pn-space-3);
  border-bottom: 1px solid var(--pn-border);
}

.list li:last-child {
  border-bottom: 0;
}

.muted {
  margin: 0;
  color: var(--pn-text-muted);
  font-size: 13px;
}

.error {
  margin: 0;
  color: var(--pn-danger);
}
</style>
