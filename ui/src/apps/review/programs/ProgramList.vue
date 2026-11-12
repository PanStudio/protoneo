<script setup lang="ts">
// Programs: built-in templates and the user's own. Built-ins are read-only
// and are cloned to change. A venue's program is imported from its review
// form and CFP as a draft that someone confirms.
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ApiError } from '../../../kernel/api/problem'
import PBadge from '../../../kernel/ui/PBadge.vue'
import PButton from '../../../kernel/ui/PButton.vue'
import PEmpty from '../../../kernel/ui/PEmpty.vue'
import PPage from '../../../kernel/ui/PPage.vue'
import PSkeleton from '../../../kernel/ui/PSkeleton.vue'
import { kindLabel } from '../format'
import CloneDialog from './CloneDialog.vue'
import { useProgramsStore, type Program } from './store'

const programs = useProgramsStore()
const router = useRouter()
const status = ref<'loading' | 'ready' | 'error'>('loading')
const error = ref('')
const cloneFrom = ref<Program | null>(null)
const builtIn = computed(() => programs.all.filter((p) => p.source === 'built_in'))
const custom = computed(() => programs.all.filter((p) => p.source !== 'built_in'))

async function load(): Promise<void> {
  status.value = 'loading'
  try {
    await programs.list()
    status.value = 'ready'
  } catch (cause) {
    error.value = cause instanceof ApiError ? cause.message : String(cause)
    status.value = 'error'
  }
}

function phases(p: Program): string {
  const list = (p.protocol.params?.phases ?? []) as { name: string }[]
  return list.map((x) => x.name.replace(/_/g, ' ')).join(' → ') || p.protocol.name
}

onMounted(load)
</script>

<template>
  <PPage title="Programs">
    <template #meta>Criteria, panel, and form for each program.</template>
    <template #primary>
      <PButton variant="primary" icon="upload" :to="{ name: 'review-program-import' }">Import a program</PButton>
    </template>

    <PSkeleton v-if="status === 'loading'" :lines="6" />
    <PEmpty v-else-if="status === 'error'" title="Could not load programs" tone="bad" icon="alert">
      {{ error }}
      <template #actions><PButton size="sm" @click="load">Retry</PButton></template>
    </PEmpty>
    <template v-else>
      <section v-for="group in [{ title: 'Your programs', list: custom }, { title: 'Built in', list: builtIn }]" :key="group.title" class="group">
        <h2>{{ group.title }}</h2>
        <PEmpty v-if="!group.list.length" title="No programs of your own yet" icon="program">
          Clone a built-in program to adjust its rubric, panel or protocol, or import a venue's review form and call for papers.
          <template #actions><PButton :to="{ name: 'review-program-import' }">Import a program</PButton></template>
        </PEmpty>
        <div v-else class="pn-scroll-x">
          <table class="pn-table pn-table--stack">
            <thead>
              <tr><th>Program</th><th>Kind</th><th>Criteria</th><th>Panel</th><th>Deliberation</th><th>Action</th></tr>
            </thead>
            <tbody>
              <tr v-for="p in group.list" :key="p.program_id" class="is-link" @click="router.push({ name: 'review-program', params: { programId: p.program_id } })">
                <td data-label="Program">
                  <RouterLink :to="{ name: 'review-program', params: { programId: p.program_id } }" class="name" @click.stop>{{ p.name }}</RouterLink>
                  <PBadge v-if="p.status === 'draft'" tone="warn" mono class="draft">Draft</PBadge>
                </td>
                <td data-label="Kind">{{ kindLabel(p.kind) }}</td>
                <td data-label="Criteria" class="crit">{{ p.criteria.map((c) => c.title).join(', ') }}</td>
                <td data-label="Panel">{{ p.panel.length }} seats</td>
                <td data-label="Deliberation" class="pn-faint">{{ phases(p) }}</td>
                <td data-label="Action" class="r"><PButton size="sm" variant="ghost" icon="copy" @click.stop="cloneFrom = p">Clone program</PButton></td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </template>
    <CloneDialog v-if="cloneFrom" :from="cloneFrom" @close="cloneFrom = null" />
  </PPage>
</template>

<style scoped>
.group {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin-bottom: 32px;
}

h2 {
  font-size: var(--pn-text-lg);
}

.name {
  color: var(--pn-text);
  font-weight: 600;
}

.draft {
  margin-left: 8px;
}

.crit {
  max-width: 320px;
}

.r {
  text-align: right;
}
@media (max-width: 600px) {
  .crit { max-width: none; }
  .r { text-align: left; }
}
</style>
