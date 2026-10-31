<script setup lang="ts">
import { ref, watch, onMounted } from 'vue'
import PButton from './PButton.vue'

withDefaults(defineProps<{ title: string; width?: string; dismissible?: boolean }>(), {
  width: '520px',
  dismissible: true,
})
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
  </dialog>
</template>

<style scoped>
.pn-dialog {
  max-width: calc(100vw - 24px);
  max-height: calc(100vh - 48px);
  padding: 0;
  border: 1px solid var(--pn-border-strong);
  background: var(--pn-surface-raised);
  color: var(--pn-text);
  box-shadow: var(--pn-shadow);
}

/* The body scrolls between a fixed header and footer, so actions stay reachable
   in a tall dialog. Only an open dialog becomes a flex box; a closed one stays hidden. */
.pn-dialog[open] {
  display: flex;
  flex-direction: column;
}

.pn-dialog::backdrop {
  background: rgba(10, 10, 11, 0.45);
}

.head {
  flex: none;
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 24px 28px 0;
}

.title {
  flex: 1;
  font-size: var(--pn-text-lg);
}

.body {
  flex: 1 1 auto;
  min-height: 0;
  padding: 20px 28px 28px;
  overflow: auto;
}

.foot {
  flex: none;
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  padding: 16px 28px;
  border-top: 1px solid var(--pn-border);
  background: var(--pn-surface-muted);
}
</style>
