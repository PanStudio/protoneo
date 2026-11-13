<script setup lang="ts">
import { computed, ref } from 'vue'
import PButton from '../../kernel/ui/PButton.vue'
import PEmpty from '../../kernel/ui/PEmpty.vue'
import { parseDiff } from './diff'
import type { DiffView } from './store'

const props = defineProps<{ view: DiffView | null; settled: boolean }>()
const files = computed(() => parseDiff(props.view?.diff_text ?? ''))
const showAll = ref(false)
const limit = 3000
const visible = (length: number) => showAll.value ? length : Math.min(limit, length)
</script>

<template>
  <div class="diff-view">
    <div class="pn-section-head">
      <div>
        <h2>Changed files</h2>
        <p>{{ view?.changed_files.length ?? 0 }} {{ view?.changed_files.length === 1 ? 'file' : 'files' }} in this turn</p>
      </div>
    </div>
    <PEmpty v-if="!view && !settled" title="Waiting for the turn">The diff appears after the writer finishes.</PEmpty>
    <PEmpty v-else-if="!view?.changed_files.length" title="No text changes captured">
      {{ settled ? 'This turn did not change a tracked manuscript file.' : 'The turn is still running.' }}
    </PEmpty>
    <PEmpty v-else-if="!files.length" title="Diff unavailable" tone="bad">
      The changed file list is recorded, and the text diff could not be rendered.
    </PEmpty>
    <div v-else class="files pn-own--panel">
      <section v-for="file in files" :key="file.path" class="file">
        <header><strong>{{ file.path }}</strong><span class="pn-num">{{ file.lines.length }} lines</span></header>
        <div class="code" role="region" :aria-label="`Changes in ${file.path}`" tabindex="0">
          <div v-for="(line, index) in file.lines.slice(0, visible(file.lines.length))" :key="index" :class="['line', line.kind]">
            <span class="num pn-num" aria-hidden="true">{{ index + 1 }}</span><code>{{ line.text || ' ' }}</code>
          </div>
        </div>
        <div v-if="file.lines.length > limit && !showAll" class="more">
          <span class="pn-num">{{ file.lines.length - limit }} more lines</span>
          <PButton size="sm" @click="showAll = true">Show all lines</PButton>
        </div>
      </section>
    </div>
  </div>
</template>

<style scoped>
.diff-view {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-4);
}

.files {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-4);
}

/* A changed file is a card: its path on the head, the lines under it. */
.file {
  min-width: 0;
  border: 1px solid var(--pn-border);
  border-radius: var(--pn-radius-md);
  background: var(--pn-surface);
  overflow: hidden;
}

.file header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 9px 14px;
  border-bottom: 1px solid var(--pn-border);
  font-size: var(--pn-text-sm);
}

.file header strong {
  font: 500 13px var(--pn-font-mono);
  overflow-wrap: anywhere;
}

.file header span {
  color: var(--pn-text-faint);
  font-size: 12px;
  white-space: nowrap;
}

.code {
  max-height: 620px;
  overflow: auto;
  padding-block: 6px;
  font: 13px / 1.55 var(--pn-font-mono);
}

.line {
  display: grid;
  grid-template-columns: 48px minmax(max-content, 1fr);
  min-height: 20px;
  white-space: pre;
}

.line code {
  display: block;
  font: inherit;
  padding: 0 14px 0 0;
}

.num {
  padding: 0 10px;
  margin-right: 12px;
  text-align: right;
  user-select: none;
  color: var(--pn-text-faint);
  font-size: 12px;
}

.line.header {
  color: var(--pn-text-faint);
}

.line.hunk {
  color: var(--pn-accent);
  background: var(--pn-accent-soft);
}

.line.add {
  background: var(--pn-ok-soft);
}

.line.remove {
  background: var(--pn-danger-soft);
}

.more {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 14px;
  border-top: 1px solid var(--pn-border);
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
}

@media (max-width: 600px) {
  .line {
    grid-template-columns: 36px minmax(max-content, 1fr);
  }

  .num {
    padding: 0 5px;
    margin-right: 8px;
  }
}
</style>
