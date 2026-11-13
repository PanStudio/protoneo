<script setup lang="ts">
// Picks a folder and shows what will be sent: only documents the server
// keeps, grouped into submissions the way the server will group them.
import { computed } from 'vue'
import PBadge from '../../../kernel/ui/PBadge.vue'
import { DOCUMENT_SUFFIXES, isDocument, planItems } from './model'

const files = defineModel<{ file: File; path: string }[]>({ required: true })
const skipped = defineModel<number>('skipped', { required: true })
const plan = computed(() => planItems(files.value.map((f) => f.path)))
const folder = computed(() => files.value[0]?.path.split('/')[0] ?? '')

function pick(event: Event): void {
  const all = [...((event.target as HTMLInputElement).files ?? [])].map((file) => ({ file, path: file.webkitRelativePath || file.name }))
  const kept = all.filter((f) => isDocument(f.path))
  files.value = kept
  skipped.value = all.length - kept.length
}
</script>

<template>
  <div class="picker">
    <label class="file">
      <input type="file" webkitdirectory multiple aria-label="Folder of submissions" @change="pick" />
      <span>{{ files.length ? 'Choose another folder' : 'Choose folder' }}</span>
    </label>
    <p class="pn-faint hint">Kept: {{ DOCUMENT_SUFFIXES.join(' ') }}. A folder of documents is one submission per document; a folder of packet folders is one submission per packet.</p>
    <template v-if="files.length || skipped">
      <p class="sum">
        <span class="pn-mono">{{ folder }}</span>: {{ files.length }} document{{ files.length === 1 ? '' : 's' }} to send as {{ plan.length }} submission{{ plan.length === 1 ? '' : 's' }}<template v-if="skipped">, {{ skipped }} other file{{ skipped === 1 ? '' : 's' }} left out</template>.
      </p>
      <ul class="plan">
        <li v-for="i in plan" :key="i.key" :class="{ bad: i.problem }">
          <span class="key">{{ i.key }}</span>
          <span class="pn-mono pn-faint">{{ i.document ?? i.files.join(', ') }}</span>
          <PBadge v-if="i.files.length > 1 && !i.problem" mono>+{{ i.files.length - 1 }} supporting</PBadge>
          <span v-if="i.problem" class="err">{{ i.problem }}</span>
        </li>
      </ul>
    </template>
  </div>
</template>

<style scoped>
.picker {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 8px;
}

.file {
  position: relative;
  display: inline-flex;
  align-items: center;
  min-height: var(--pn-control-height);
  padding: 0 14px;
  border: 1px solid var(--pn-border-control);
  border-radius: var(--pn-radius);
  background: var(--pn-surface);
  box-shadow: var(--pn-shadow-control);
  font-size: var(--pn-text-sm);
  font-weight: 500;
  cursor: pointer;
}

.file:hover {
  background: var(--pn-surface-muted);
}

.file:focus-within {
  outline: 2px solid var(--pn-accent);
  outline-offset: 2px;
}

.file input {
  position: absolute;
  inset: 0;
  opacity: 0;
  cursor: pointer;
}

.hint,
.sum {
  font-size: var(--pn-text-sm);
}

.plan {
  list-style: none;
  margin: 0;
  padding: 0;
  width: 100%;
  max-height: 320px;
  overflow: auto;
  border: 1px solid var(--pn-border);
  border-radius: var(--pn-radius-md);
  background: var(--pn-surface);
}

.plan li {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 4px 12px;
  padding: 8px var(--pn-space-3);
  border-top: 1px solid var(--pn-border);
  font-size: var(--pn-text-sm);
}

.plan li:first-child {
  border-top: 0;
}

.key {
  font-weight: 500;
}

.err {
  color: var(--pn-danger);
}
.pn-mono { font-size: var(--pn-text-xs); overflow-wrap: anywhere; max-width: 100%; }
</style>
