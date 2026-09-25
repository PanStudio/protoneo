<script setup lang="ts">
import { computed } from 'vue'
import { RouterLink, type RouteLocationRaw } from 'vue-router'
import PIcon from './PIcon.vue'

const props = withDefaults(
  defineProps<{
    variant?: 'primary' | 'secondary' | 'ghost' | 'danger'
    size?: 'sm' | 'md' | 'lg'
    icon?: string
    iconRight?: string
    to?: RouteLocationRaw
    href?: string
    type?: 'button' | 'submit'
    loading?: boolean
    disabled?: boolean
    /** Accessible name when the button shows only an icon. */
    label?: string
  }>(),
  { variant: 'secondary', size: 'md', type: 'button' },
)

const tag = computed(() => (props.to ? RouterLink : props.href ? 'a' : 'button'))
const attrs = computed(() => {
  if (props.to) return { to: props.to }
  if (props.href) return { href: props.href }
  return { type: props.type, disabled: props.disabled || props.loading }
})
const iconSize = computed(() => (props.size === 'sm' ? 14 : 16))
</script>

<template>
  <component
    :is="tag"
    v-bind="attrs"
    :class="['pn-btn', `pn-btn--${variant}`, `pn-btn--${size}`, { 'is-loading': loading }]"
    :aria-label="label"
    :aria-busy="loading || undefined"
  >
    <span v-if="loading" class="spinner" aria-hidden="true" />
    <PIcon v-else-if="icon" :name="icon" :size="iconSize" />
    <slot />
    <PIcon v-if="iconRight" :name="iconRight" :size="iconSize - 2" />
  </component>
</template>

<style scoped>
.pn-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  height: var(--pn-control-height);
  padding: 0 16px;
  border: 1px solid var(--pn-border-strong);
  border-radius: var(--pn-radius);
  background: var(--pn-surface);
  color: var(--pn-text);
  font: 500 var(--pn-text-md) / 1 var(--pn-font);
  white-space: nowrap;
  cursor: pointer;
  text-decoration: none;
  transition:
    background 120ms var(--pn-ease),
    color 120ms var(--pn-ease);
}

.pn-btn:hover:not(:disabled) {
  background: var(--pn-surface-muted);
  text-decoration: none;
}

.pn-btn:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.pn-btn--primary {
  background: var(--pn-text);
  border-color: var(--pn-text);
  color: var(--pn-on-strong);
}

.pn-btn--primary:hover:not(:disabled) {
  background: var(--pn-text-muted);
  border-color: var(--pn-text-muted);
}

.pn-btn--ghost {
  border-color: transparent;
  background: transparent;
  color: var(--pn-text-muted);
}

.pn-btn--ghost:hover:not(:disabled) {
  color: var(--pn-text);
}

.pn-btn--danger {
  border-color: var(--pn-danger);
  color: var(--pn-danger);
}

.pn-btn--danger:hover:not(:disabled) {
  background: var(--pn-danger-soft);
}

.pn-btn--sm {
  height: calc(34px * var(--pn-scale));
  padding: 0 12px;
  font-size: var(--pn-text-sm);
}

.pn-btn--lg {
  height: calc(48px * var(--pn-scale));
  padding: 0 22px;
  font-size: var(--pn-text-lg);
}

.spinner {
  width: 12px;
  height: 12px;
  border: 1.5px solid currentColor;
  border-right-color: transparent;
  border-radius: 50%;
  animation: spin 700ms linear infinite;
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}
</style>
