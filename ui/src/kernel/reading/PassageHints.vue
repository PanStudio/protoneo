<script setup lang="ts">
// What the passage view says with nothing in hand: how to take a passage up,
// and the three things the room does with one, each in its material (the
// paper's own words, your note in ink, a machine's answer in pencil) with the
// key that does it. The same keys are listed in full under "?".
import { useSourceNoun } from '../record/verify'

const noun = useSourceNoun()
</script>

<template>
  <div class="hints">
    <p class="lead">Select words on the {{ noun() }}, or pick a mark, a figure or a reference.</p>
    <ul class="ways" :aria-label="`What you can do with a passage of the ${noun()}`">
      <li>
        <span class="pn-sign pn-sign--paper" aria-hidden="true" />
        <span class="say"><strong>The passage</strong> shows here in the {{ noun() }}'s own words, with what bears on it.</span>
      </li>
      <li>
        <span class="pn-sign pn-sign--ink" aria-hidden="true" />
        <span class="say"><strong>Write a note on it.</strong> Notes are yours and are never sent to a model.</span>
        <kbd aria-label="Key N">N</kbd>
      </li>
      <li>
        <span class="pn-sign pn-sign--pencil" aria-hidden="true" />
        <span class="say"><strong>Ask about it.</strong> The answer comes from this {{ noun() }} only, in pencil, with every quote checked.</span>
        <kbd aria-label="Key A">A</kbd>
      </li>
    </ul>
    <ul class="more" aria-label="More keys">
      <li><kbd>/</kbd> finds words in the {{ noun() }}</li>
      <li><kbd>D</kbd> defines a selected term</li>
      <li><kbd>?</kbd> lists every reading key</li>
    </ul>
  </div>
</template>

<style scoped>
.hints {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-4);
  padding: var(--pn-space-4) var(--pn-space-1);
}

.lead {
  margin: 0;
  max-width: 34ch;
  color: var(--pn-text);
  font-size: var(--pn-text-md);
  font-weight: 500;
  line-height: 1.4;
  text-wrap: pretty;
}

.ways {
  display: flex;
  flex-direction: column;
  margin: 0;
  padding: 0;
  list-style: none;
  border-top: 1px solid var(--pn-border);
}

.ways li {
  display: grid;
  grid-template-columns: 14px minmax(0, 1fr) auto;
  align-items: baseline;
  gap: var(--pn-space-3);
  padding: var(--pn-space-3) 0;
  border-bottom: 1px solid var(--pn-border);
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
  line-height: 1.5;
}

.ways .pn-sign {
  justify-self: center;
  height: 12px;
  transform: translateY(1px);
}

.ways .pn-sign--paper {
  width: 8px;
}

strong {
  color: var(--pn-text);
  font-weight: 600;
}

.more {
  display: flex;
  flex-wrap: wrap;
  gap: var(--pn-space-1) var(--pn-space-3);
  margin: 0;
  padding: 0;
  list-style: none;
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
}

/* Each key keeps its words; a line breaks between keys, never inside one. */
.more li {
  white-space: nowrap;
}

@media (pointer: coarse) {
  kbd,
  .more {
    display: none;
  }
}
</style>
