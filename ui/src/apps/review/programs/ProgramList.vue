<script setup lang="ts">
// Programs: built-in templates and the user's own. Built-ins are read-only
// and are cloned to change. A venue's program is imported from its review
// form and CFP as a draft that someone confirms, so drafts lead the page.
import { computed, onMounted, ref } from 'vue'
import { ApiError } from '../../../kernel/api/problem'
import PButton from '../../../kernel/ui/PButton.vue'
import PDecision from '../../../kernel/ui/PDecision.vue'
import PEmpty from '../../../kernel/ui/PEmpty.vue'
import PIcon from '../../../kernel/ui/PIcon.vue'
import PPage from '../../../kernel/ui/PPage.vue'
import PSkeleton from '../../../kernel/ui/PSkeleton.vue'
import { isPanelist } from '../../../kernel/run/display'
import { kindLabel } from '../format'
import CloneDialog from './CloneDialog.vue'
import { useProgramsStore, type Program } from './store'

const programs = useProgramsStore()
const status = ref<'loading' | 'ready' | 'error'>('loading')
const error = ref('')
const cloneFrom = ref<Program | null>(null)
const builtIn = computed(() => programs.all.filter((p) => p.source === 'built_in'))
const custom = computed(() => programs.all.filter((p) => p.source !== 'built_in'))
const drafts = computed(() => custom.value.filter((p) => p.status === 'draft'))
const firstDraft = computed(() => drafts.value[0] ?? null)
const groups = computed(() => [
  {
    id: 'yours',
    title: 'Your programs',
    lede: 'Programs you imported or cloned. Change any of them; a draft waits until you confirm it.',
    list: custom.value,
  },
  {
    id: 'built-in',
    title: 'Built in',
    lede: 'Templates that come with ProtoNeo. They are read-only; clone one to change it.',
    list: builtIn.value,
  },
])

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
  const names = list.map((x) => x.name.replace(/_/g, ' ')).map((n) => n.charAt(0).toUpperCase() + n.slice(1))
  return names.length ? names : [p.protocol.name]
}

// Panelists as a review counts them; the synthesizer reads but does not score.
const panelists = (p: Program) => p.panel.filter((r) => isPanelist(r.capabilities)).length

function to(p: Program) {
  return { name: 'review-program', params: { programId: p.program_id } }
}

onMounted(load)
</script>

<template>
  <PPage title="Programs">
    <template #meta>What each review judges, who sits on its panel, and how they deliberate.</template>
    <template #primary>
      <PButton :variant="drafts.length ? 'secondary' : 'primary'" icon="upload" :to="{ name: 'review-program-import' }">Import a program</PButton>
    </template>

    <PSkeleton v-if="status === 'loading'" :lines="6" />
    <PEmpty v-else-if="status === 'error'" title="Could not load programs" tone="bad" icon="alert" :retry="load">
      {{ error }}
    </PEmpty>
    <div v-else class="programs">
      <PDecision
        v-if="firstDraft"
        :title="drafts.length === 1 ? `Confirm the draft of ${firstDraft.name}` : `Confirm ${drafts.length} drafted programs`"
      >
        A model drafted {{ drafts.length === 1 ? 'this program' : 'these programs' }} from a venue's form.
        Reviews cannot use {{ drafts.length === 1 ? 'it' : 'them' }} until you check the criteria against their quotes and confirm.
        <ul v-if="drafts.length > 1" class="drafts">
          <li v-for="d in drafts" :key="d.program_id"><RouterLink :to="to(d)">{{ d.name }}</RouterLink></li>
        </ul>
        <template #primary>
          <PButton variant="primary" icon="check" :to="to(firstDraft)">Check the draft</PButton>
        </template>
      </PDecision>

      <section v-for="group in groups" :key="group.id" class="group" :aria-labelledby="`h-${group.id}`">
        <header class="pn-section-head">
          <div>
            <h2 :id="`h-${group.id}`">{{ group.title }}</h2>
            <span class="count pn-num">{{ group.list.length }}</span>
          </div>
        </header>
        <p class="lede">{{ group.lede }}</p>
        <PEmpty v-if="!group.list.length" title="No programs of your own yet" icon="program">
          Clone a built-in program to adjust its rubric, panel or protocol, or import a venue's review form and call for papers.
          <template #actions><PButton :to="{ name: 'review-program-import' }">Import a program</PButton></template>
        </PEmpty>
        <ul v-else class="rows" role="list">
          <li v-for="p in group.list" :key="p.program_id" class="row pn-open-row">
            <div class="what">
              <p class="kind">
                <span>{{ kindLabel(p.kind) }}</span>
                <span v-if="p.status === 'draft'" class="state"><span class="pn-sign pn-sign--pencil" aria-hidden="true" />Draft, not confirmed</span>
                <span v-else-if="p.source !== 'built_in'" class="state"><span class="pn-sign pn-sign--ink" aria-hidden="true" />Confirmed</span>
              </p>
              <RouterLink :to="to(p)" class="name pn-cover">{{ p.name }}</RouterLink>
              <p class="crit" :aria-label="`Criteria of ${p.name}`">{{ p.criteria.map((c) => c.title).join(' · ') }}</p>
            </div>
            <ol class="phases" :aria-label="`Deliberation of ${p.name}`">
              <li v-for="(ph, i) in phases(p)" :key="ph"><span class="pn-num n">{{ i + 1 }}</span>{{ ph }}</li>
            </ol>
            <p class="size pn-num">
              <span><b>{{ panelists(p) }}</b> {{ panelists(p) === 1 ? 'panelist' : 'panelists' }}</span>
              <span><b>{{ p.criteria.length }}</b> {{ p.criteria.length === 1 ? 'criterion' : 'criteria' }}</span>
            </p>
            <div class="acts">
              <PButton v-if="p.status !== 'draft'" size="sm" variant="ghost" icon="plus" :to="{ name: 'review-new', query: { program: p.program_id } }" :aria-label="`Add papers to ${p.name}`">Add papers</PButton>
              <PButton size="sm" variant="ghost" icon="copy" @click="cloneFrom = p">Clone program</PButton>
              <PIcon name="right" :size="16" class="pn-chev" />
            </div>
          </li>
        </ul>
      </section>
    </div>
    <CloneDialog v-if="cloneFrom" :from="cloneFrom" @close="cloneFrom = null" />
  </PPage>
</template>

<style scoped>
/* A ledger of programs: each row says what it judges, how the panel
   deliberates and how many seats sit on it. Rows are ruled, never boxed. */
.programs {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-7);
  container: program-list / inline-size;
}

.drafts {
  margin: var(--pn-space-2) 0 0;
  padding-left: var(--pn-space-4);
}

.group {
  display: flex;
  flex-direction: column;
}

.count {
  font-size: var(--pn-text-sm);
  color: var(--pn-text-faint);
}

.lede {
  margin: var(--pn-space-2) 0 var(--pn-space-2);
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
}

.rows {
  margin: 0;
  padding: 0;
  list-style: none;
}

.row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 240px) 96px auto;
  gap: var(--pn-space-5);
  align-items: start;
  padding: var(--pn-space-4) 0;
  border-bottom: 1px solid var(--pn-border);
}

.what {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-1);
  min-width: 0;
}

.kind {
  display: flex;
  flex-wrap: wrap;
  gap: var(--pn-space-3);
  margin: 0;
  font-size: var(--pn-label-size);
  color: var(--pn-text-faint);
}

.state {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: var(--pn-text-muted);
}

/* A program's name is a title, so it is set in the serif. */
.name {
  color: var(--pn-text);
  font-family: var(--pn-font-display);
  font-size: calc(var(--pn-text-lg) * 1.14);
  font-weight: 560;
  font-optical-sizing: auto;
  letter-spacing: -0.012em;
  line-height: 1.2;
}

.name:hover {
  text-decoration: none;
}

.crit {
  margin: 0;
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
}

/* The protocol as a numbered line of phases. */
.phases {
  display: flex;
  flex-direction: column;
  gap: 2px;
  margin: 0;
  padding: 0;
  list-style: none;
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
}

.n {
  display: inline-block;
  width: 1.8em;
  color: var(--pn-text-faint);
  font: 400 11px / 1 var(--pn-font-mono);
}

.size {
  display: flex;
  flex-direction: column;
  gap: 2px;
  margin: 0;
  font-size: var(--pn-text-sm);
  color: var(--pn-text-faint);
}

.size span {
  white-space: nowrap;
}

.size b {
  color: var(--pn-text);
  font-family: var(--pn-font-display);
  font-size: var(--pn-text-md);
  font-weight: 600;
}

.acts {
  display: flex;
  align-items: center;
  gap: var(--pn-space-2);
}

@container program-list (max-width: 760px) {
  .row {
    grid-template-columns: minmax(0, 1fr) auto;
    gap: var(--pn-space-2) var(--pn-space-4);
  }

  .what {
    grid-column: 1 / -1;
  }

  .phases {
    flex-direction: row;
    flex-wrap: wrap;
    gap: 2px var(--pn-space-3);
  }

  .size {
    grid-column: 1;
    flex-direction: row;
    align-self: center;
    gap: var(--pn-space-3);
  }

  .phases {
    grid-column: 1 / -1;
  }

  .acts {
    grid-column: 2;
    justify-self: end;
  }
}

/* On a phone the facts take a line and the actions the next, flush with
   the text above (the ghost buttons' padding hangs into the margin). */
@container program-list (max-width: 520px) {
  .size,
  .acts {
    grid-column: 1 / -1;
  }

  .acts {
    justify-self: start;
    margin-inline-start: calc(-1 * var(--pn-space-3));
  }

  .acts :deep(.pn-chev) {
    display: none;
  }
}
</style>
