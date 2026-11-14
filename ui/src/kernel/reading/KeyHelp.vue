<script setup lang="ts">
// The reading room's keys, opened with "?": grouped by what they act on, in two
// columns where the screen has room, so the whole sheet reads without a scroll.
import PDialog from '../ui/PDialog.vue'
import { KEY_GROUPS } from './keys'

const open = defineModel<boolean>('open', { required: true })
</script>

<template>
  <PDialog v-model:open="open" title="Reading keys" width="720px">
    <div class="groups">
      <section v-for="g in KEY_GROUPS" :key="g.title" class="group">
        <h3 class="pn-label">{{ g.title }}</h3>
        <dl class="keys">
          <template v-for="r in g.rows" :key="r.label">
            <dt>
              <kbd v-for="k in r.keys" :key="k.key"><template v-if="k.shown?.startsWith('⇧')"><span aria-hidden="true">⇧</span><span class="pn-sr-only">Shift </span>{{ k.shown.slice(1) }}</template><template v-else>{{ k.shown ?? k.key }}</template></kbd>
            </dt>
            <dd>{{ r.label }}</dd>
          </template>
        </dl>
      </section>
    </div>
    <p class="pn-faint more">Keys work while no text field has focus. Select text in the document to note, ask or define it.</p>
  </PDialog>
</template>

<style scoped>
.groups {
  columns: 2 280px;
  column-gap: var(--pn-space-6);
}

.group {
  break-inside: avoid;
  padding-bottom: var(--pn-space-4);
}

.group h3 {
  margin: 0 0 var(--pn-space-1);
  color: var(--pn-text-muted);
}

.keys {
  display: grid;
  grid-template-columns: 5.25em 1fr;
  margin: 0;
}

dt,
dd {
  display: flex;
  align-items: center;
  min-height: 34px;
  margin: 0;
  padding-block: 4px;
  border-bottom: 1px solid var(--pn-border);
  font-size: var(--pn-text-sm);
  line-height: 1.35;
}

dt {
  flex-wrap: wrap;
  gap: 4px;
  padding-right: var(--pn-space-3);
}

.more {
  margin: 0;
  font-size: var(--pn-text-xs);
}
</style>
