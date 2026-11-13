<script setup lang="ts">
// Accessible context menu backed by reka-ui ContextMenu.
import {
  ContextMenuContent,
  ContextMenuItem,
  ContextMenuPortal,
  ContextMenuRoot,
  ContextMenuSeparator,
  ContextMenuTrigger,
} from 'reka-ui'
import PIcon from './PIcon.vue'

export interface ContextAction {
  id: string
  label: string
  icon?: string
  shortcut?: string
  disabled?: boolean
  separatorBefore?: boolean
}

defineProps<{ items: readonly ContextAction[] }>()
const emit = defineEmits<{ select: [id: string] }>()
</script>

<template>
  <ContextMenuRoot>
    <ContextMenuTrigger as-child>
      <slot />
    </ContextMenuTrigger>
    <ContextMenuPortal>
      <ContextMenuContent class="pn-context-menu">
        <template v-for="item in items" :key="item.id">
          <ContextMenuSeparator v-if="item.separatorBefore" class="sep" />
          <ContextMenuItem
            class="item"
            :disabled="item.disabled"
            @select="emit('select', item.id)"
          >
            <PIcon v-if="item.icon" :name="item.icon" :size="14" />
            <span class="label">{{ item.label }}</span>
            <kbd v-if="item.shortcut" class="key">{{ item.shortcut }}</kbd>
          </ContextMenuItem>
        </template>
      </ContextMenuContent>
    </ContextMenuPortal>
  </ContextMenuRoot>
</template>

<style scoped>
:global(.pn-context-menu) {
  z-index: 85;
  min-width: 200px;
  padding: 4px;
  background: var(--pn-surface-raised);
  color: var(--pn-text);
  border: 0;
  border-radius: var(--pn-radius-md);
  box-shadow: var(--pn-elevation-raised);
}

:global(.pn-context-menu .sep) {
  height: 1px;
  margin: 4px 0;
  background: var(--pn-border);
}

:global(.pn-context-menu .item) {
  display: flex;
  align-items: center;
  gap: var(--pn-space-2);
  min-height: var(--pn-control-height-sm);
  padding: 6px 10px;
  font: 400 var(--pn-text-sm) var(--pn-font);
  cursor: pointer;
  outline: none;
}

:global(.pn-context-menu .item[data-highlighted]) {
  background: var(--pn-surface-muted);
}

:global(.pn-context-menu .item[data-disabled]) {
  color: var(--pn-text-faint);
  cursor: not-allowed;
}

:global(.pn-context-menu .label) {
  flex: 1;
}
</style>
