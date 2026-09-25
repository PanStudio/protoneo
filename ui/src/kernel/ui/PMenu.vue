<script setup lang="ts">
// A button that opens a short list of actions. Items are plain buttons or
// links in the default slot; clicking any of them closes the menu.
import { onBeforeUnmount, onMounted, ref } from 'vue'
import PButton from './PButton.vue'

withDefaults(defineProps<{ label: string; icon?: string; variant?: 'primary' | 'secondary' | 'ghost'; align?: 'left' | 'right' }>(), {
  icon: undefined,
  variant: 'secondary',
  align: 'right',
})
const open = ref(false)
const root = ref<HTMLElement | null>(null)

function onDoc(e: MouseEvent): void {
  if (root.value && !root.value.contains(e.target as Node)) open.value = false
}
function onKey(e: KeyboardEvent): void {
  if (e.key === 'Escape') open.value = false
}
onMounted(() => {
  document.addEventListener('click', onDoc)
  document.addEventListener('keydown', onKey)
})
onBeforeUnmount(() => {
  document.removeEventListener('click', onDoc)
  document.removeEventListener('keydown', onKey)
})
</script>

<template>
  <div ref="root" class="pn-menu">
    <PButton :variant="variant" :icon="icon" icon-right="down" :aria-expanded="open" aria-haspopup="menu" @click="open = !open">
      {{ label }}
    </PButton>
    <div v-if="open" :class="['list', `align-${align}`]" role="menu" @click="open = false">
      <slot />
    </div>
  </div>
</template>

<style scoped>
.pn-menu {
  position: relative;
  display: inline-block;
}

.list {
  position: absolute;
  top: calc(100% + 6px);
  z-index: 30;
  min-width: 232px;
  padding: 6px;
  background: var(--pn-surface-raised);
  border: 1px solid var(--pn-border-strong);
  box-shadow: var(--pn-shadow);
  display: flex;
  flex-direction: column;
}

.align-right {
  right: 0;
}

.align-left {
  left: 0;
}

.list :slotted(button),
.list :slotted(a) {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  min-height: 42px;
  padding: 10px 12px;
  border: 0;
  background: none;
  color: var(--pn-text);
  font: 400 var(--pn-text-md) var(--pn-font);
  text-align: left;
  cursor: pointer;
  text-decoration: none;
}

.list :slotted(button:hover),
.list :slotted(a:hover) {
  background: var(--pn-surface-muted);
}

.list :slotted(.hint) {
  margin-left: auto;
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
  font-family: var(--pn-font-mono);
}
</style>
