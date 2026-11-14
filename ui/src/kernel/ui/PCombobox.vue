<script setup lang="ts">
// Accessible filterable combobox backed by reka-ui Combobox, supporting grouped
// items, icons, secondary metadata, and keyboard shortcut badges.
import {
  ComboboxAnchor,
  ComboboxContent,
  ComboboxEmpty,
  ComboboxGroup,
  ComboboxInput,
  ComboboxItem,
  ComboboxLabel,
  ComboboxRoot,
  ComboboxViewport,
  injectListboxRootContext,
} from 'reka-ui'
import { computed, defineComponent, nextTick, onMounted, ref, watch, type PropType } from 'vue'
import PIcon from './PIcon.vue'

export interface ComboboxOption {
  id: string
  label: string
  group?: string
  detail?: string
  icon?: string
  shortcut?: string
  keywords?: readonly string[]
}

const props = withDefaults(
  defineProps<{
    items: readonly ComboboxOption[]
    placeholder?: string
    emptyText?: string
    inline?: boolean
    label?: string
  }>(),
  {
    placeholder: 'Search…',
    emptyText: 'No matching items',
    inline: false,
    label: 'Search items',
  },
)
const emit = defineEmits<{ select: [item: ComboboxOption] }>()
const query = defineModel<string>('query', { default: '' })
const wrapEl = ref<HTMLElement | null>(null)
const controlsId = ref<string | undefined>(undefined)

onMounted(async () => {
  await nextTick()
  controlsId.value = wrapEl.value?.querySelector('[role="listbox"]')?.id || undefined
})

// Each word of the query is found on its own, in any order: "settings models"
// finds "Settings · Models and seats".
const filtered = computed(() => {
  const words = query.value.toLowerCase().split(/\s+/).filter(Boolean)
  if (!words.length) return props.items
  return props.items.filter((item) => {
    const hay = [item.label, item.group, item.detail, ...(item.keywords ?? [])]
      .filter(Boolean)
      .join(' ')
      .toLowerCase()
    return words.every((w) => hay.includes(w))
  })
})

const grouped = computed(() => {
  const map = new Map<string, ComboboxOption[]>()
  for (const item of filtered.value) {
    const key = item.group ?? ''
    const arr = map.get(key) ?? []
    arr.push(item)
    map.set(key, arr)
  }
  return [...map.entries()].map(([group, entries]) => ({ group, entries }))
})

// The list is filtered here, not by reka, so reka keeps its highlight on an
// option the filter has dropped: Enter picks nothing and the input names a gone
// option to a reader. A new query takes the top match; a list that lost the one
// in hand takes the top match too, or none when nothing is left.
const TopMatch = defineComponent({
  props: { query: { type: String, required: true }, shown: { type: Array as PropType<readonly unknown[]>, required: true } },
  setup(p) {
    const box = injectListboxRootContext()
    function settle(reset: boolean): void {
      if (!p.shown.length) box.highlightedElement.value = null
      else if (reset || !box.highlightedElement.value?.isConnected) box.highlightFirstItem()
    }
    watch(() => p.query, () => settle(true), { flush: 'post' })
    watch(() => p.shown, () => settle(false), { flush: 'post' })
    return () => null
  },
})

function onPick(id: unknown): void {
  if (typeof id !== 'string') return
  const found = props.items.find((i) => i.id === id)
  if (found) emit('select', found)
}
</script>

<template>
  <div ref="wrapEl" class="pn-combobox-host">
    <ComboboxRoot
      :open="inline ? true : undefined"
      :ignore-filter="true"
      class="pn-combobox"
      @update:model-value="onPick"
    >
      <TopMatch :query="query" :shown="filtered" />
      <ComboboxAnchor class="anchor">
        <PIcon name="search" :size="16" class="search-icon" />
        <ComboboxInput
          :model-value="query"
          class="input"
          :placeholder="placeholder"
          :aria-label="label"
          :aria-controls="controlsId"
          auto-focus
          @input="query = ($event.target as HTMLInputElement).value"
        />
      </ComboboxAnchor>
      <ComboboxContent :inline="inline" :dismissable="!inline" :aria-label="label" class="content">
        <ComboboxViewport class="viewport">
          <ComboboxEmpty class="empty pn-muted">{{ emptyText }}</ComboboxEmpty>
          <ComboboxGroup v-for="g in grouped" :key="g.group" class="group">
            <ComboboxLabel v-if="g.group" class="pn-label group-label">{{ g.group }}</ComboboxLabel>
            <ComboboxItem
              v-for="item in g.entries"
              :key="item.id"
              :value="item.id"
              class="option"
              @select.prevent="emit('select', item)"
            >
              <PIcon v-if="item.icon" :name="item.icon" :size="15" class="opt-icon" />
              <span class="opt-main">
                <span class="opt-label">{{ item.label }}</span>
                <span v-if="item.detail" class="opt-detail pn-faint">{{ item.detail }}</span>
              </span>
              <kbd v-if="item.shortcut" class="opt-key">{{ item.shortcut }}</kbd>
            </ComboboxItem>
          </ComboboxGroup>
        </ComboboxViewport>
      </ComboboxContent>
    </ComboboxRoot>
  </div>
</template>

<style scoped>
.pn-combobox {
  display: flex;
  flex-direction: column;
  width: 100%;
}

/* The field is the top of the list: one hairline under it, no box around it. */
.anchor {
  display: flex;
  align-items: center;
  gap: var(--pn-space-3);
  padding: 0 var(--pn-space-4);
  min-height: calc(var(--pn-control-height-lg) + 4px);
  border-bottom: 1px solid var(--pn-border);
  background: transparent;
}

.search-icon {
  color: var(--pn-text-faint);
}

/* What you type is your words, so it is set in the human serif. */
.input {
  flex: 1;
  min-width: 0;
  border: 0;
  background: transparent;
  color: var(--pn-text);
  font: 400 var(--pn-text-lg) / 1.4 var(--pn-font-source);
  font-optical-sizing: auto;
  letter-spacing: -0.005em;
  outline: none;
}

.input::placeholder {
  color: var(--pn-text-faint);
  font-style: italic;
}

.content {
  max-height: min(440px, 58vh);
  overflow-y: auto;
  background: var(--pn-surface-raised);
  scrollbar-width: thin;
}

.viewport {
  max-height: min(400px, 52vh);
  overflow-y: auto;
  padding: 6px;
}

.empty {
  padding: var(--pn-space-4);
  text-align: center;
  font-size: var(--pn-text-sm);
}

.group + .group {
  margin-top: var(--pn-space-2);
}

.group-label {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: var(--pn-space-1) var(--pn-space-3);
  font-size: 12px;
}

.group-label::after {
  content: '';
  flex: 1;
  height: 1px;
  background: var(--pn-border);
}

.option {
  display: flex;
  align-items: center;
  gap: var(--pn-space-3);
  min-height: 36px;
  padding: 6px var(--pn-space-3);
  border-radius: var(--pn-radius);
  cursor: pointer;
  outline: none;
  transition: background var(--pn-dur-1) var(--pn-ease);
}

/* The highlighted row is where your hand is: ink ground, ink tick. */
.option[data-highlighted] {
  background: var(--pn-ink-ground);
  box-shadow: inset 2px 0 0 var(--pn-ink);
}

.opt-icon {
  color: var(--pn-text-faint);
}

.option[data-highlighted] .opt-icon {
  color: var(--pn-ink);
}

.opt-main {
  flex: 1;
  min-width: 0;
  display: flex;
  align-items: baseline;
  gap: var(--pn-space-2);
}

.opt-label {
  font-size: var(--pn-text-sm);
  font-weight: 500;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.opt-detail {
  font-size: var(--pn-text-xs);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.opt-key {
  flex: none;
}
</style>
