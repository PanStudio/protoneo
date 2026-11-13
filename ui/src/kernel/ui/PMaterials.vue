<script setup lang="ts">
// The three materials (spec 09): paper is what you bring, pencil is the
// machines, ink is you. `samples` draws each with the real parts (a source
// quote, a signed pencil slip, the same slip kept in ink) over a caption, for
// someone meeting ProtoNeo for the first time. `legend` is the one-line key.
import PProvenance, { type Where } from './PProvenance.vue'

withDefaults(
  defineProps<{
    variant?: 'samples' | 'legend'
    /** Who signs the sample pencil slip; the lineup's reader seat reads true. */
    signer?: { who: string; model: string | null; where: Where | null } | null
    /** Heading level of each caption in `samples`. */
    level?: 2 | 3 | 4
    quote?: string
    draft?: string
  }>(),
  {
    variant: 'samples',
    signer: null,
    level: 3,
    quote: 'The broker accepts a message before it is stored.',
    draft: 'It stores first only with acks set to all.',
  },
)
</script>

<template>
  <ul v-if="variant === 'legend'" class="pn-materials legend">
    <li><span class="pn-sign pn-sign--paper" aria-hidden="true" /><b>Paper</b> the source</li>
    <li><span class="pn-sign pn-sign--pencil" aria-hidden="true" /><b>Pencil</b> a machine’s draft</li>
    <li><span class="pn-sign pn-sign--ink" aria-hidden="true" /><b>Ink</b> yours</li>
  </ul>
  <ol v-else class="pn-materials three">
    <li class="m">
      <figure class="spec" aria-hidden="true">
        <blockquote class="pn-paper quote">{{ quote }}</blockquote>
      </figure>
      <component :is="`h${level}`" class="cap"><span class="pn-sign pn-sign--paper" aria-hidden="true" />Paper is what you bring</component>
      <p>Your documents, as given. Each is cut once into spans on this machine, so every answer can quote its exact words.</p>
    </li>
    <li class="m">
      <figure class="spec" aria-hidden="true">
        <div class="pn-pencil slip">
          <PProvenance :who="signer?.who ?? 'Reader'" :model="signer?.model ?? null" :where="signer?.where ?? null" />
          <span class="line">{{ draft }}</span>
        </div>
      </figure>
      <component :is="`h${level}`" class="cap"><span class="pn-sign pn-sign--pencil" aria-hidden="true" />Pencil is the machines</component>
      <p>Seats read, draft and argue. Their work is hatched and signed: who wrote it, on which model, and where it ran. It is never final.</p>
    </li>
    <li class="m">
      <figure class="spec" aria-hidden="true">
        <div class="pn-pencil is-inked slip">
          <span class="kept"><span class="pn-sign pn-sign--ink" />Kept by you</span>
          <span class="line">{{ draft }}</span>
        </div>
      </figure>
      <component :is="`h${level}`" class="cap"><span class="pn-sign pn-sign--ink" aria-hidden="true" />Ink is you</component>
      <p>You decide what to keep, what to send, and when a piece of work is done. Pencil turns to ink only when you take it.</p>
    </li>
  </ol>
</template>

<style scoped>
.pn-materials {
  margin: 0;
  padding: 0;
  list-style: none;
}

.three {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  grid-template-rows: auto auto auto;
  gap: var(--pn-space-2) var(--pn-space-5);
}

.m {
  display: grid;
  grid-row: span 3;
  grid-template-rows: subgrid;
  min-width: 0;
}

.spec {
  display: flex;
  align-items: stretch;
  min-height: 92px;
  margin: 0 0 var(--pn-space-2);
}

.quote {
  flex: 1;
  margin: 0;
  padding: var(--pn-space-4) var(--pn-space-4) var(--pn-space-4) var(--pn-space-5);
  border-left: 2px solid var(--pn-own-source);
  font-size: var(--pn-text-md);
  line-height: 1.45;
  text-wrap: pretty;
}

.slip {
  flex: 1;
  display: flex;
  flex-direction: column;
  justify-content: center;
  gap: var(--pn-space-2);
  min-width: 0;
  padding-block: var(--pn-space-3);
  padding-right: var(--pn-space-3);
  font-size: var(--pn-text-sm);
}

.slip :deep(.pn-prov) {
  flex-wrap: wrap;
  row-gap: 2px;
}

.line {
  color: var(--pn-text);
  line-height: 1.4;
}

.kept {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: var(--pn-ink);
  font-size: var(--pn-text-xs);
  font-weight: 600;
}

.cap {
  display: flex;
  align-items: center;
  gap: var(--pn-space-2);
  margin: 0;
  font-size: var(--pn-text-md);
  font-weight: 600;
}

.m p {
  margin: 0;
  max-width: 40ch;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
  line-height: 1.5;
}

.legend {
  display: flex;
  flex-wrap: wrap;
  gap: var(--pn-space-2) var(--pn-space-5);
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
}

.legend li {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.legend b {
  color: var(--pn-text);
  font-weight: 600;
}

/* The paper sign is a sheet, taller than it is wide; beside text it sits a little shorter. */
.cap .pn-sign--paper,
.legend .pn-sign--paper {
  height: 12px;
}

@container shell-main (max-width: 760px) {
  .three {
    grid-template-columns: minmax(0, 1fr);
    row-gap: var(--pn-space-2);
  }

  .m + .m {
    margin-top: var(--pn-space-4);
  }

  .spec {
    min-height: 0;
  }
}
</style>
