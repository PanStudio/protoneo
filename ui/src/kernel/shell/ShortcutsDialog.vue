<script setup lang="ts">
// The keyboard map, opened with `?`. Left: where a chord takes you, in sidebar
// order. Right: this page's own keys, the frame's, and the keys every list and
// text box answers to. A paper's page has its own sheet (kernel/reading/keys).
import { computed } from 'vue'
import PDialog from '../ui/PDialog.vue'
import { GO_TO, useShortcutsStore } from './shortcuts'

const shortcuts = useShortcutsStore()

interface Row {
  id: string
  label: string
  keys: string[]
  /** How the keys join: pressed one after the other, or either one. */
  join: 'then' | 'or' | null
}

const mod = typeof navigator !== 'undefined' && /Mac|iPhone|iPad/.test(navigator.platform) ? '⌘' : 'Ctrl'

const everywhere: Row[] = [
  { id: 'send', label: 'Send what you wrote: a note, a question, a steer', keys: [`${mod}+Enter`], join: null },
  { id: 'stop', label: 'Stop an answer while it is written', keys: ['Esc'], join: null },
  { id: 'close', label: 'Close a dialog, a menu or the palette', keys: ['Esc'], join: null },
  { id: 'legs', label: 'Move between the steps at the top of a review or decision', keys: ['←', '→'], join: 'or' },
  { id: 'list', label: 'Move through the palette and menus', keys: ['↑', '↓'], join: 'or' },
  { id: 'pick', label: 'Take the highlighted entry', keys: ['Enter'], join: null },
]

const columns = computed(() => {
  const rows = (items: (typeof shortcuts.groups)[number]['items']): Row[] =>
    items.map((e) => ({ id: e.id, label: e.label, keys: e.display.split(' ').filter(Boolean), join: e.keys.includes(' ') ? 'then' : null }))
  const go = shortcuts.groups.find((g) => g.group === GO_TO)
  const rest = shortcuts.groups.filter((g) => g.group !== GO_TO).map((g) => ({ group: g.group, rows: rows(g.items) }))
  return {
    go: go ? rows(go.items) : [],
    rest: [...rest, { group: 'In lists and text', rows: everywhere }],
  }
})
</script>

<template>
  <PDialog v-model:open="shortcuts.helpOpen" title="Keyboard shortcuts" width="760px">
    <div class="map">
      <section v-if="columns.go.length" class="group go" aria-labelledby="keys-go">
        <h3 id="keys-go" class="head">{{ GO_TO }}</h3>
        <p class="pn-faint lede">Press g, then the key.</p>
        <dl class="list">
          <div v-for="r in columns.go" :key="r.id" class="row">
            <dt>{{ r.label }}</dt>
            <dd class="keys"><kbd>{{ r.keys[1] }}</kbd></dd>
          </div>
        </dl>
      </section>
      <div class="side">
        <section v-for="g in columns.rest" :key="g.group" class="group">
          <h3 class="head">{{ g.group }}</h3>
          <dl class="list">
            <div v-for="r in g.rows" :key="r.id" class="row">
              <dt>{{ r.label }}</dt>
              <dd class="keys">
                <template v-for="(k, i) in r.keys" :key="i">
                  <span v-if="i > 0 && r.join" class="join">{{ r.join }}</span>
                  <kbd>{{ k }}</kbd>
                </template>
              </dd>
            </div>
          </dl>
        </section>
      </div>
    </div>
    <p class="pn-faint note">
      On a paper's page, <kbd>?</kbd> opens its reading keys instead. Keys rest while you type in a box, and never take
      the browser's own find or zoom.
    </p>
  </PDialog>
</template>

<style scoped>
.map {
  display: grid;
  grid-template-columns: minmax(0, 5fr) minmax(0, 7fr);
  gap: var(--pn-space-5) var(--pn-space-6);
  align-items: start;
}

.side {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-5);
}

.group {
  min-width: 0;
}

.head {
  margin: 0 0 var(--pn-space-1);
  font-family: var(--pn-font-display);
  font-size: var(--pn-text-md);
  font-weight: 600;
  color: var(--pn-text);
}

.lede {
  margin: 0 0 var(--pn-space-1);
  font-size: var(--pn-text-xs);
}

.list {
  margin: 0;
  border-top: 1px solid var(--pn-border-strong);
}

.row {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--pn-space-3);
  padding: 7px 0;
  border-bottom: 1px solid var(--pn-border);
  font-size: var(--pn-text-sm);
  color: var(--pn-text);
}

.keys {
  margin: 0;
  flex: none;
  display: inline-flex;
  align-items: baseline;
  gap: 5px;
}

/* Go to: one column of keys, so the eye runs down the letters. */
.go .keys kbd {
  min-width: 2.2em;
  text-align: center;
}

.join {
  font-size: var(--pn-text-xs);
  color: var(--pn-text-faint);
}

.note {
  margin: var(--pn-space-5) 0 0;
  font-size: var(--pn-text-xs);
}

@media (max-width: 680px) {
  .map {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
