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
    <template #actions>
      <PButton :variant="uploading ? 'secondary' : 'primary'" :icon="uploading ? 'close' : 'upload'" @click="uploading = !uploading">
        {{ uploading ? 'Close upload' : 'Upload' }}
      </PButton>
    </template>
    <SourceUpload v-if="uploading" class="up" />
    <input v-if="sources.items.length > 6" v-model="q" class="pn-input filter" type="search" placeholder="Filter by title" aria-label="Filter by title" />
    <PEmpty v-if="sources.status === 'error'" title="Could not list sources" tone="bad" icon="alert">{{ sources.error?.message }}</PEmpty>
    <PSkeleton v-else-if="sources.status === 'loading' && !sources.items.length" :lines="5" />
    <PEmpty v-else-if="!sources.items.length" title="No sources yet" icon="source">Upload a PDF, Markdown, text or LaTeX file to parse it into citable spans.</PEmpty>
    <div v-else class="pn-scroll-x">
      <table class="pn-table">
        <thead><tr><th>Title</th><th>Kind</th><th>Parser</th><th>State</th><th class="r">Added</th></tr></thead>
        <tbody>
          <tr v-for="s in rows" :key="s.sourceId" class="is-link" @click="router.push({ name: 'source', params: { sourceId: s.sourceId } })">
            <td class="t">
              <RouterLink :to="{ name: 'source', params: { sourceId: s.sourceId } }" @click.stop>{{ s.title }}</RouterLink>
              <span v-if="s.error" class="err">{{ s.error }}</span>
            </td>
            <td>{{ KIND[s.kind] ?? (s.kind || s.mime) }}</td>
            <td class="pn-faint">{{ s.parser }}</td>
            <td><PStatus :status="s.status" /></td>
            <td class="r pn-faint">{{ formatWhen(s.createdAt) }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </PPage>
</template>

<style scoped>
.up {
  margin-bottom: 20px;
}

.filter {
  max-width: 320px;
  margin-bottom: 12px;
}

.t {
  display: flex;
  flex-direction: column;
}

.t a {
  color: var(--pn-text);
  font-weight: 500;
}

.err {
  font-size: var(--pn-text-xs);
  color: var(--pn-danger);
}

.r {
  text-align: right;
}
</style>
