<script setup lang="ts">
// Sources already in the library, for a review without a compliance check.
// Several chosen sources start one review each.
import { computed, onMounted, ref } from 'vue'
import { useSourcesStore } from '../../../kernel/stores/sources'
import PButton from '../../../kernel/ui/PButton.vue'
import PEmpty from '../../../kernel/ui/PEmpty.vue'
import PSkeleton from '../../../kernel/ui/PSkeleton.vue'
import { formatWhen } from '../../../kernel/ui/status'
import { useReviewStore } from '../store'
import { reviewableSources } from './library'

const ids = defineModel<string[]>({ required: true })
const sources = useSourcesStore()
const review = useReviewStore()
const filter = ref('')
const library = computed(() => reviewableSources(sources.items, review.programs, filter.value))

onMounted(() => void sources.load())
</script>

<template>
  <div class="library">
    <div class="lib-head">
      <span class="pn-faint">{{ library.length }} ready {{ library.length === 1 ? 'source' : 'sources' }}. Choose several to start one review for each.</span>
      <input v-model="filter" class="pn-input lib-filter" type="search" placeholder="Filter" aria-label="Filter uploaded sources" />
    </div>
    <PEmpty v-if="sources.error" title="Could not load uploaded sources" tone="bad" :retry="() => sources.load()" retry-label="Reload sources">{{ sources.error.message }}</PEmpty>
    <PSkeleton v-else-if="sources.status === 'loading'" :lines="3" />
    <PEmpty v-else-if="!library.length" :title="filter ? 'No sources match this title' : 'No uploaded sources yet'">Choose Upload new files above<template v-if="filter"> or clear the title filter</template>.<template v-if="filter" #actions><PButton @click="filter = ''">Clear filter</PButton></template></PEmpty>
    <div v-else class="lib-list" role="group" aria-label="Uploaded sources">
      <label v-for="s in library" :key="s.sourceId" :class="['pn-choice', 'src', { 'is-selected': ids.includes(s.sourceId) }]">
        <input v-model="ids" type="checkbox" :value="s.sourceId" />
        <span class="src-t">{{ s.title }}</span>
        <span class="pn-faint">{{ s.kind || s.mime }} · {{ formatWhen(s.createdAt) }}</span>
      </label>
    </div>
  </div>
</template>

<style scoped>
.library {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: var(--pn-text-sm);
}

.lib-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  margin-bottom: 4px;
}

.lib-filter {
  width: 180px;
  margin-left: auto;
}

.lib-list {
  display: flex;
  flex-direction: column;
  gap: 4px;
  max-height: 560px;
  overflow-y: auto;
  overscroll-behavior: contain;
}

.src {
  flex-shrink: 0;
  align-items: center;
  padding: 12px 16px;
}

.src-t {
  flex: 1;
  min-width: 0;
  font-family: var(--pn-font-source);
  font-size: var(--pn-text-md);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
@media (max-width: 600px) {
  .lib-filter { width: 100%; margin-left: 0; }
  .src { flex-wrap: wrap; }
  .src > .pn-faint { flex-basis: 100%; padding-left: 24px; }
}
</style>
