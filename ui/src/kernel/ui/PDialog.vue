<script setup lang="ts">
// Modal dialog under a 2px ink rule. Its one primary action is a verb on the
// right ("Export form", never "OK"): pass `primary` for the standard footer
// (Cancel, then the verb) or fill the `footer` slot yourself.
import { ref, watch, onMounted } from 'vue'
import PButton from './PButton.vue'

withDefaults(
  defineProps<{
    title: string
    width?: string
    dismissible?: boolean
    /** Verb label of the primary action; emits `confirm`. */
    primary?: string
    primaryDisabled?: boolean
    busy?: boolean
    danger?: boolean
  }>(),
  { width: '520px', dismissible: true, primary: undefined },
)
defineEmits<{ confirm: [] }>()
const open = defineModel<boolean>('open', { required: true })
const el = ref<HTMLDialogElement | null>(null)

function sync(value: boolean): void {
  const d = el.value
  if (!d) return
  if (value && !d.open) d.showModal()
  if (!value && d.open) d.close()
}

watch(open, sync)
onMounted(() => sync(open.value))
</script>

<template>
  <dialog
    ref="el"
    class="pn-dialog"
    :style="{ width }"
    @close="open = false"
    @cancel="!dismissible && $event.preventDefault()"
  >
    <header class="head">
      <h2 class="title">{{ title }}</h2>
      <PButton v-if="dismissible" variant="ghost" size="sm" icon="close" label="Close" @click="open = false" />
    </header>
    <div class="body"><slot /></div>
    <footer v-if="$slots.footer" class="foot"><slot name="footer" /></footer>
    <footer v-else-if="primary" class="foot">
      <PButton variant="ghost" :disabled="busy" @click="open = false">Cancel</PButton>
      <PButton
        :variant="danger ? 'danger' : 'primary'"
        :disabled="primaryDisabled"
        :loading="busy"
        @click="$emit('confirm')"
      >{{ primary }}</PButton>
    </footer>
  </dialog>
</template>

<style scoped>
.pn-dialog {
  max-width: calc(100vw - 24px);
  max-height: calc(100vh - 48px);
  padding: 0;
  border: 1px solid var(--pn-border);
  border-top: 2px solid var(--pn-text);
  background: var(--pn-surface-raised);
  color: var(--pn-text);
  box-shadow: var(--pn-shadow-float);
}

/* The body scrolls between a fixed header and footer, so actions stay reachable
   in a tall dialog. Only an open dialog becomes a flex box; a closed one stays hidden. */
.pn-dialog[open] {
  display: flex;
  flex-direction: column;
}

.pn-dialog::backdrop {
  background: var(--pn-veil);
}

.head {
  flex: none;
  display: flex;
  align-items: center;
  gap: var(--pn-space-3);
  padding: var(--pn-space-5) var(--pn-space-5) 0;
}

.title {
  flex: 1;
  font-size: var(--pn-text-lg);
}

.body {
  flex: 1 1 auto;
  min-height: 0;
  padding: var(--pn-space-4) var(--pn-space-5) var(--pn-space-5);
  overflow: auto;
}

.foot {
  flex: none;
  display: flex;
  justify-content: flex-end;
  align-items: center;
  gap: var(--pn-space-2);
  padding: var(--pn-space-3) var(--pn-space-5);
  border-top: 1px solid var(--pn-border);
}
</style>
