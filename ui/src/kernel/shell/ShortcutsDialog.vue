<script setup lang="ts">
// Keyboard shortcut reference dialog opened with `?`.
import PDialog from '../ui/PDialog.vue'
import { useShortcutsStore } from './shortcuts'

const shortcuts = useShortcutsStore()

function splitKeys(display: string): string[] {
  return display.split(' ').filter(Boolean)
}
</script>

<template>
  <PDialog v-model:open="shortcuts.helpOpen" title="Keyboard shortcuts" width="520px">
    <div class="shortcuts">
      <section v-for="g in shortcuts.groups" :key="g.group" class="group">
        <h3 class="pn-label">{{ g.group }}</h3>
        <dl class="list">
          <div v-for="item in g.items" :key="item.id" class="row">
            <dt class="desc">{{ item.label }}</dt>
            <dd class="keys">
              <kbd v-for="(k, idx) in splitKeys(item.display)" :key="idx">{{ k }}</kbd>
            </dd>
          </div>
        </dl>
      </section>
      <p class="pn-faint note">
        Shortcuts pause automatically inside text inputs and never override browser find or zoom keys.
      </p>
    </div>
  </PDialog>
</template>

<style scoped>
.shortcuts {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-4);
}

.group {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
}

.list {
  margin: 0;
  display: flex;
  flex-direction: column;
}

.row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--pn-space-3);
  padding: var(--pn-space-2) 0;
  border-bottom: 1px solid var(--pn-border);
  font-size: var(--pn-text-sm);
}

.desc {
  color: var(--pn-text);
}

.keys {
  margin: 0;
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.note {
  font-size: var(--pn-text-xs);
}
</style>
