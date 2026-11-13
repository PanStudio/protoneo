<script setup lang="ts">
// The reading room's keys, opened with "?".
import PDialog from '../ui/PDialog.vue'
import { ROOM_KEYS } from './keys'

const open = defineModel<boolean>('open', { required: true })
</script>

<template>
  <PDialog v-model:open="open" title="Reading keys" width="440px">
    <dl class="keys">
      <template v-for="k in ROOM_KEYS" :key="k.keys">
        <dt><kbd>{{ k.shown ?? k.keys }}</kbd></dt>
        <dd>{{ k.label }}</dd>
      </template>
    </dl>
    <p class="pn-faint more">Keys work while no text field has focus. Select text in the document to note, ask or define it.</p>
  </PDialog>
</template>

<style scoped>
.keys {
  display: grid;
  grid-template-columns: max-content 1fr;
  gap: var(--pn-space-2) var(--pn-space-4);
  margin: 0;
}

dt {
  text-align: right;
}

dd {
  margin: 0;
}

kbd {
  display: inline-block;
  min-width: 28px;
  padding: 2px 6px;
  border: 1px solid var(--pn-border-strong);
  font: 500 var(--pn-text-sm) var(--pn-font-mono);
  text-align: center;
}

.more {
  margin: var(--pn-space-4) 0 0;
  font-size: var(--pn-text-sm);
}
</style>
