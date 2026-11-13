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

function phases(p: Program): string[] {
  const list = (p.protocol.params?.phases ?? []) as { name: string }[]
  const names = list.map((x) => x.name.replace(/_/g, ' '))
  return names.length ? names : [p.protocol.name]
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
        <ul v-else class="shelf">
          <li v-for="p in group.list" :key="p.program_id" class="program pn-card" @click="router.push({ name: 'review-program', params: { programId: p.program_id } })">
            <header class="top">
              <span class="pn-label">{{ kindLabel(p.kind) }}</span>
              <PBadge v-if="p.status === 'draft'" tone="warn" mono>Draft</PBadge>
            </header>
            <RouterLink :to="{ name: 'review-program', params: { programId: p.program_id } }" class="name" @click.stop>{{ p.name }}</RouterLink>
            <ul class="crit" :aria-label="`Criteria of ${p.name}`">
              <li v-for="c in p.criteria" :key="c.title">{{ c.title }}</li>
            </ul>
            <ol class="phases" :aria-label="`Deliberation of ${p.name}`">
              <li v-for="ph in phases(p)" :key="ph">{{ ph }}</li>
            </ol>
            <footer class="foot">
              <span class="seats pn-num">{{ p.panel.length }} seats · {{ p.criteria.length }} criteria</span>
              <PButton size="sm" variant="ghost" icon="copy" @click.stop="cloneFrom = p">Clone program</PButton>
            </footer>
          </li>
        </ul>
      </section>
    </template>
    <CloneDialog v-if="cloneFrom" :from="cloneFrom" @close="cloneFrom = null" />
  </PPage>
</template>

<style scoped>
/* A shelf of programs: each card says what it judges, how the panel deliberates,
   and how many seats sit on it. */
.group {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-4);
  margin-bottom: var(--pn-space-7);
}

h2 {
  padding-bottom: var(--pn-space-3);
  border-bottom: 1px solid var(--pn-border-strong);
  font-size: var(--pn-text-lg);
}

.shelf {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(300px, 1fr));
  gap: var(--pn-space-3);
  margin: 0;
  padding: 0;
  list-style: none;
}

.program {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
  padding: var(--pn-space-4) var(--pn-space-4) var(--pn-space-3);
  cursor: pointer;
  transition:
    border-color var(--pn-dur-1) var(--pn-ease),
    box-shadow var(--pn-dur-1) var(--pn-ease);
}

.program:hover {
  border-color: var(--pn-border-strong);
  box-shadow: var(--pn-shadow-sheet);
}

.top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--pn-space-2);
  min-height: 22px;
}

.name {
  color: var(--pn-text);
  font-size: var(--pn-text-lg);
  font-weight: 600;
  letter-spacing: -0.018em;
  line-height: 1.2;
}

.name:hover {
  text-decoration: none;
  color: var(--pn-accent);
}

.crit {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.crit li {
  padding: 2px 8px;
  border-radius: var(--pn-radius-sm);
  background: var(--pn-surface-muted);
  font-size: 12.5px;
  color: var(--pn-text-muted);
}

/* The protocol as a line of stops. */
.phases {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px 0;
  margin: auto 0 0;
  padding: 0;
  list-style: none;
  font-size: 12.5px;
  color: var(--pn-text-faint);
}

.phases li {
  display: inline-flex;
  align-items: center;
}

.phases li::before {
  content: '';
  width: 6px;
  height: 6px;
  margin-right: 6px;
  border: 1px solid var(--pn-own-panel);
  border-radius: 50%;
}

.phases li:not(:last-child)::after {
  content: '';
  width: 14px;
  height: 1px;
  margin-inline: 8px;
  background: var(--pn-border-strong);
}

.foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--pn-space-2);
  padding-top: var(--pn-space-2);
  border-top: 1px solid var(--pn-border);
}

.seats {
  font-size: 12.5px;
  color: var(--pn-text-faint);
}
</style>
