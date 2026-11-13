<script setup lang="ts">
// The papers on this server, as they were given. Each row says where you stand
// with it (not opened, reading, read through) or why it cannot be read yet; a
// tally of those states is also the filter (route query `show`). Reading is
// kept in this browser; files stay on this server.
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { progressOf } from '../reading/progress'
import { useSourcesStore } from '../stores/sources'
import PButton from '../ui/PButton.vue'
import PEmpty from '../ui/PEmpty.vue'
import PPage from '../ui/PPage.vue'
import PSkeleton from '../ui/PSkeleton.vue'
import PTally, { type TallyItem } from '../ui/PTally.vue'
import SourceRow from './SourceRow.vue'
import SourceUpload from './SourceUpload.vue'
import { READ_STATES, countStates, readStateOf, type ReadState } from './sourcesList'

const sources = useSourcesStore()
const route = useRoute()
const q = ref('')
const uploading = ref(false)

const show = computed(() => (typeof route.query.show === 'string' ? (route.query.show as ReadState) : null))
const stateOf = (s: (typeof sources.items)[number]) => readStateOf(s, progressOf(s.sourceId))
const counts = computed(() => countStates(sources.items.map(stateOf)))
const known = computed(() => sources.status === 'ready' || sources.items.length > 0)
const rows = computed(() =>
  sources.items.filter((s) => (!show.value || stateOf(s) === show.value) && (!q.value || s.title.toLowerCase().includes(q.value.toLowerCase()))),
)

const tally = computed<TallyItem[]>(() => {
  const states = READ_STATES.filter((s) => !s.quiet || show.value === s.id || counts.value[s.id] > 0).map((s) => ({
    id: s.id,
    value: known.value ? counts.value[s.id] : null,
    label: s.label,
    tone: s.tone,
    to: { query: { ...route.query, show: show.value === s.id ? undefined : s.id } },
    active: show.value === s.id,
  }))
  const all: TallyItem = { id: 'all', value: known.value ? sources.items.length : null, label: 'All papers', to: { query: { ...route.query, show: undefined } }, active: !show.value }
  return [...states, all]
})

onMounted(() => void sources.load())
</script>

<template>
  <PPage title="Sources">
    <template #lede>Every paper on this server, as it was given. Open one to read it, ask it, and keep your notes beside it.</template>
    <template #primary>
      <PButton :variant="uploading ? 'secondary' : 'primary'" :icon="uploading ? 'close' : 'upload'" @click="uploading = !uploading">
        {{ uploading ? 'Close' : 'Add papers' }}
      </PButton>
    </template>

    <SourceUpload v-if="uploading" class="block up" />

    <PEmpty v-if="sources.status === 'error'" title="Could not list the papers" tone="bad">
      The server did not answer: {{ sources.error?.message }}
      <template #actions><PButton size="sm" @click="sources.load()">Try again</PButton></template>
    </PEmpty>
    <PSkeleton v-else-if="!known" :lines="6" />
    <PEmpty v-else-if="!sources.items.length && !uploading" title="No papers yet" icon="document">
      A paper is parsed once into spans every answer can quote, so each claim points back to its words. Files stay on this machine.
      <template #actions><PButton variant="primary" icon="upload" @click="uploading = true">Add your first paper</PButton></template>
    </PEmpty>
    <section v-else-if="sources.items.length" class="block" aria-labelledby="papers-h">
      <h2 id="papers-h" class="pn-sr-only">Every paper</h2>
      <PTally :items="tally" label="Papers by where you stand; pick one to show only those" />
      <div class="under">
        <p class="pn-faint kept">Reading is counted in this browser: a page counts once it stays in view for a few seconds.</p>
        <input v-if="sources.items.length > 6" v-model="q" class="pn-input filter" type="search" placeholder="Find by title" aria-label="Find a paper by title" />
      </div>
      <PEmpty v-if="!rows.length" :title="q ? 'No paper has that in its title' : 'No papers here'">
        <template v-if="q">Try fewer words, or clear the search.</template>
        <template v-else>Pick another state in the tally, or show every paper.</template>
        <template #actions>
          <PButton v-if="q" size="sm" @click="q = ''">Clear the search</PButton>
          <PButton v-else size="sm" :to="{ query: {} }">Show every paper</PButton>
        </template>
      </PEmpty>
      <ul v-else class="list">
        <SourceRow v-for="s in rows" :key="s.sourceId" :source="s" />
      </ul>
    </section>
  </PPage>
</template>

<style scoped>
.block + .block {
  margin-top: var(--pn-rhythm);
}

.under {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--pn-space-3);
  margin: var(--pn-space-3) 0 var(--pn-space-2);
}

.kept {
  margin: 0;
  font-size: var(--pn-text-xs);
}

.filter {
  width: min(100%, 280px);
}

.list {
  margin: 0;
  padding: 0;
  list-style: none;
}
</style>
