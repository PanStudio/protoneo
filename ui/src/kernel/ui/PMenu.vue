<script setup lang="ts">
// Dropdown menu backed by reka-ui, preserving PMenu's exact props and slot API.
// Every link or button put in the slot becomes a menu item, so the list is a
// real menu: arrow keys walk it, Enter picks, and a reader hears its items. A
// checkbox or radio item keeps the menu open, as each toggle is one of several.
import {
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuPortal,
  DropdownMenuRoot,
  DropdownMenuTrigger,
} from 'reka-ui'
import { Fragment, h, ref, useSlots, type VNode } from 'vue'
import PButton from './PButton.vue'

const slots = useSlots()
const STAYS_OPEN = new Set(['menuitemcheckbox', 'menuitemradio'])

function flat(nodes: VNode[]): VNode[] {
  return nodes.flatMap((n) => (n.type === Fragment && Array.isArray(n.children) ? flat(n.children as VNode[]) : [n]))
}

function item(n: VNode): VNode {
  if (n.type !== 'a' && n.type !== 'button') return n
  const props = n.props ?? {}
  return h(
    DropdownMenuItem,
    {
      key: n.key ?? undefined,
      asChild: true,
      disabled: props.disabled != null && props.disabled !== false,
      onSelect: (e: Event) => STAYS_OPEN.has(props.role) && e.preventDefault(),
    },
    () => n,
  )
}

const Items = () => flat(slots.default?.() ?? []).map(item)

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
        <Items />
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
