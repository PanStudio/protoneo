<script setup lang="ts">
import { computed, ref } from 'vue'
import PBadge from '../../kernel/ui/PBadge.vue'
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
    <div class="summary pn-section-rule">
      <div>
        <h2>Changed files</h2>
        <p class="pn-num">{{ view?.changed_files.length ?? 0 }} files in this turn</p>
      </div>
      <PBadge v-if="view?.diff_text" tone="ok">Unified diff</PBadge>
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
.diff-view { display: flex; flex-direction: column; gap: 16px; }
.summary { display: flex; align-items: center; justify-content: space-between; gap: 12px; border-bottom: 1px solid var(--pn-border-strong); padding-bottom: 8px; }
.summary h2 { font-size: var(--pn-text-lg); }
.summary p { color: var(--pn-text-faint); font-size: var(--pn-text-sm); margin-top: 2px; }
.files { display: flex; flex-direction: column; gap: 20px; }
.file { min-width: 0; border: 1px solid var(--pn-border); background: var(--pn-surface); }
.file header { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 9px 12px; border-bottom: 1px solid var(--pn-border); background: var(--pn-surface-muted); font-size: var(--pn-text-sm); }
.file header strong { font-family: var(--pn-font-mono); overflow-wrap: anywhere; }
.file header span { color: var(--pn-text-faint); white-space: nowrap; }
.code { max-height: 620px; overflow: auto; font: var(--pn-text-xs) / 1.5 var(--pn-font-mono); }
.line { display: grid; grid-template-columns: 48px max-content; min-height: 18px; white-space: pre; }
.line code { display: block; font: inherit; padding: 0 12px 0 0; }
.num { padding: 0 10px; text-align: right; user-select: none; color: var(--pn-text-faint); border-right: 1px solid var(--pn-border); margin-right: 12px; }
.line.header { color: var(--pn-text-muted); background: var(--pn-surface-muted); }
.line.hunk { color: var(--pn-accent); background: var(--pn-accent-soft); }
.line.add { color: var(--pn-ok); background: var(--pn-ok-soft); }
.line.remove { color: var(--pn-danger); background: var(--pn-danger-soft); }
.more { display: flex; align-items: center; justify-content: space-between; padding: 8px 12px; border-top: 1px solid var(--pn-border); color: var(--pn-text-muted); font-size: var(--pn-text-sm); }
@media (max-width: 600px) { .code { font-size: var(--pn-text-xs); } .line { grid-template-columns: 36px max-content; } .num { padding: 0 5px; margin-right: 8px; } }
</style>
