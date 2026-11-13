<script setup lang="ts">
// Sources on this server: every parsed document with its parser and state,
// plus upload. A source can be reviewed by any number of runs.
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useSourcesStore } from '../stores/sources'
import PButton from '../ui/PButton.vue'
import PEmpty from '../ui/PEmpty.vue'
import PPage from '../ui/PPage.vue'
import PSkeleton from '../ui/PSkeleton.vue'
import PStatus from '../ui/PStatus.vue'
import { formatWhen } from '../ui/status'
import { progressOf } from '../reading/progress'
import SourceUpload from './SourceUpload.vue'

const sources = useSourcesStore()
const router = useRouter()
const q = ref('')
const uploading = ref(false)
const rows = computed(() => sources.items.filter((s) => !q.value || s.title.toLowerCase().includes(q.value.toLowerCase())))
const KIND: Record<string, string> = { pdf: 'PDF', markdown: 'Markdown', text: 'Text', latex: 'LaTeX', document: 'Document' }

onMounted(() => void sources.load())
</script>

<template>
  <PPage title="Sources">
    <template #meta>Every document parsed on this server. Files stay in the local artifact store.</template>
    <template #primary>
      <PButton :variant="uploading ? 'secondary' : 'primary'" :icon="uploading ? 'close' : 'upload'" @click="uploading = !uploading">
        {{ uploading ? 'Close upload' : 'Upload documents' }}
      </PButton>
    </template>
    <SourceUpload v-if="uploading" class="up" />
    <input v-if="sources.items.length > 6" v-model="q" class="pn-input filter" type="search" placeholder="Filter by title" aria-label="Filter by title" />
    <PEmpty v-if="sources.status === 'error'" title="Could not list sources" tone="bad">{{ sources.error?.message }}</PEmpty>
    <PSkeleton v-else-if="sources.status === 'loading' && !sources.items.length" :lines="5" />
    <PEmpty v-else-if="!sources.items.length" title="No sources yet">
      Upload a PDF, Markdown, text or LaTeX file to parse it into citable spans.
    </PEmpty>
    <table v-else class="pn-table pn-table--stack">
      <thead>
        <tr>
          <th scope="col">Title</th>
          <th scope="col">Kind</th>
          <th scope="col">Parser</th>
          <th scope="col">State</th>
          <th scope="col" class="r">Read</th>
          <th scope="col" class="r">Added</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="s in rows" :key="s.sourceId" class="is-link" @click="router.push({ name: 'source', params: { sourceId: s.sourceId } })">
          <td data-label="Title" class="pn-cell-bare">
            <div class="t">
              <RouterLink class="pn-source-title" :to="{ name: 'source', params: { sourceId: s.sourceId } }" @click.stop>{{ s.title }}</RouterLink>
              <span v-if="s.error" class="err">{{ s.error }}</span>
            </div>
          </td>
          <td data-label="Kind" class="pn-cell-meta">{{ KIND[s.kind] ?? (s.kind || s.mime) }}</td>
          <td data-label="Parser" class="pn-faint pn-cell-meta">{{ s.parser }}</td>
          <td data-label="State" class="pn-cell-bare">
            <PStatus :status="s.status" :label="s.status === 'failed' ? `Stopped: ${s.error || 'parse failed'}` : undefined" />
          </td>
          <td data-label="Read" :class="['r pn-cell-meta', { 'pn-cell-empty': !progressOf(s.sourceId) }]">
            <span v-if="progressOf(s.sourceId)" class="read" :title="`${progressOf(s.sourceId)!.read.size} of ${progressOf(s.sourceId)!.pages} pages read in this browser`">
              <span class="pn-num">{{ Math.round(progressOf(s.sourceId)!.share * 100) }}%</span>
              <span class="meter" aria-hidden="true"><span :style="{ width: `${progressOf(s.sourceId)!.share * 100}%` }" /></span>
            </span>
          </td>
          <td data-label="Added" class="r pn-faint pn-cell-meta">{{ formatWhen(s.createdAt) }}</td>
        </tr>
      </tbody>
    </table>
  </PPage>
</template>

<style scoped>
.up {
  margin-bottom: var(--pn-space-5);
}

.filter {
  max-width: 320px;
  margin-bottom: var(--pn-space-3);
}

.t {
  display: flex;
  flex-direction: column;
}

.t a {
  font-size: calc(var(--pn-text-md) * 1.04);
  color: var(--pn-text);
  font-weight: 500;
  overflow-wrap: anywhere;
}

.err {
  font-size: var(--pn-text-xs);
  color: var(--pn-danger);
}

.r {
  text-align: right;
  white-space: nowrap;
}

.read {
  display: inline-flex;
  align-items: center;
  gap: var(--pn-space-2);
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
}

.meter {
  display: block;
  width: 48px;
  height: 2px;
  background: var(--pn-border);
}

.meter > span {
  display: block;
  height: 100%;
  background: var(--pn-text-muted);
}

@media (max-width: 600px) {
  .r {
    text-align: left;
    white-space: normal;
  }
}
</style>
