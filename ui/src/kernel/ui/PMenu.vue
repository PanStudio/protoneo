<script setup lang="ts">
// Dropdown menu backed by reka-ui, preserving PMenu's exact props and slot API.
import {
  DropdownMenuContent,
  DropdownMenuPortal,
  DropdownMenuRoot,
  DropdownMenuTrigger,
} from 'reka-ui'
import { ref } from 'vue'
import PButton from './PButton.vue'

withDefaults(
  defineProps<{
    label: string
    icon?: string
    variant?: 'primary' | 'secondary' | 'ghost'
    align?: 'left' | 'right'
  }>(),
  {
    icon: undefined,
    variant: 'secondary',
    align: 'right',
  },
)
const open = ref(false)
</script>

<template>
  <DropdownMenuRoot v-model:open="open">
    <DropdownMenuTrigger as-child>
      <PButton :variant="variant" :icon="icon" icon-right="down" :aria-expanded="open">
        {{ label }}
      </PButton>
    </DropdownMenuTrigger>
    <DropdownMenuPortal>
      <DropdownMenuContent
        class="pn-menu-list"
        :align="align === 'left' ? 'start' : 'end'"
        :side-offset="6"
        :collision-padding="12"
        @click="open = false"
      >
        <slot />
      </DropdownMenuContent>
    </DropdownMenuPortal>
  </DropdownMenuRoot>
</template>

<style scoped>
:global(.pn-menu-list) {
  z-index: 60;
  min-width: 220px;
  padding: 5px;
  background: var(--pn-surface-raised);
  border: 0;
  border-radius: var(--pn-radius-md);
  box-shadow: var(--pn-elevation-raised);
  display: flex;
  flex-direction: column;
  outline: none;
}

:global(.pn-menu-list button),
:global(.pn-menu-list a) {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  min-height: 32px;
  padding: 6px 10px;
  border: 0;
  border-radius: var(--pn-radius);
  background: none;
  color: var(--pn-text);
  font: 400 var(--pn-text-sm) var(--pn-font);
  text-align: left;
  cursor: pointer;
  text-decoration: none;
}

:global(.pn-menu-list button:hover),
:global(.pn-menu-list a:hover),
:global(.pn-menu-list [data-highlighted]) {
  background: var(--pn-surface-muted);
  text-decoration: none;
}

:global(.pn-menu-list .hint) {
  margin-left: auto;
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
  font-family: var(--pn-font-mono);
}
</style>
