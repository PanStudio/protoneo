<script setup lang="ts">
// The AI-text hint, drawn as a machine's exchange in pencil, never as a verdict.
// Three things stay apart: the assistance the text declares, the style-pattern
// signal (how strongly patterns common in model output recur, capped below
// certainty), and how far that signal can be trusted. The signal is not a
// probability that a model wrote the text. Nothing the panel writes reads it,
// and machine help is never a fault: it tells the reader what the text shares.
import { computed } from 'vue'
import { useSourceNoun } from '../record/verify'
import { readable } from '../source/printed'
import PButton from '../ui/PButton.vue'
import PEmpty from '../ui/PEmpty.vue'
import PExchange from '../ui/PExchange.vue'
import PSkeleton from '../ui/PSkeleton.vue'
import AiTextDetail from './AiTextDetail.vue'
import { BAND_LABEL, declaredLine, type AiTextStore } from './aitext'

const props = defineProps<{
  store: AiTextStore
  /** Whether the densest passages are marked on the page. */
  marked?: boolean
}>()
const emit = defineEmits<{ span: [spanId: string]; note: []; mark: [] }>()
const noun = useSourceNoun()

const report = computed(() => props.store.report)
const statements = computed(() => report.value?.disclosure.statements ?? [])
const signal = computed(() => report.value?.style_likelihood ?? 0)
const sureLabel = computed(() => (report.value ? `Signal confidence ${report.value.confidence}` : undefined))
const where = (page: number | null | undefined) => (page == null ? '' : `p. ${page}`)
</script>

<template>
  <div class="estimate">
    <PSkeleton v-if="store.status === 'loading' || store.status === 'idle'" :lines="6" />
    <PEmpty v-else-if="store.status === 'error'" title="Could not read the AI-text hint" tone="bad" :retry="() => store.load()">{{ store.error }}</PEmpty>
    <PEmpty v-else-if="!report" title="No AI-text hint" icon="mark">{{ store.error ?? `The hint is computed once the ${noun()} is parsed.` }}</PEmpty>
    <template v-else>
      <PExchange
        kind="Hint"
        who="Text-pattern check"
        :model="report.version"
        where="local"
        :title="BAND_LABEL[report.band]"
        :level="report.confidence"
        :confidence-label="sureLabel"
        :lines="0"
      >
        <p class="declared">{{ declaredLine(report.disclosure, noun()) }}</p>
        <div class="gauge">
          <p class="likely">
            <span class="num">{{ signal }}</span><span class="of"> / 100</span>
            <span class="read">Style-pattern signal. Not a probability that a model wrote the {{ noun() }}, and not a share of machine-written words.</span>
          </p>
          <div class="meter" role="meter" :aria-valuenow="signal" aria-valuemin="0" aria-valuemax="100" aria-label="Style-pattern signal, not an authorship probability">
            <span :style="{ width: `${signal}%` }" />
            <i class="ceiling" :style="{ left: `${report.style_ceiling}%` }" :title="`The signal never passes ${report.style_ceiling}`" />
          </div>
          <p class="scale"><span>Few style patterns</span><span>The signal stops at {{ report.style_ceiling }}</span></p>
        </div>
        <p class="summary">{{ report.summary }}</p>
        <section v-if="statements.length" class="stated">
          <h3 class="pn-eyebrow">What the {{ noun() }} states</h3>
          <button v-for="(s, i) in statements" :key="i" type="button" class="quote" @click="emit('span', s.span_id)">
            <q>{{ readable(s.quote) }}</q>
            <span class="at">{{ where(s.page) }}<template v-if="s.scopes.length"> · {{ s.denies ? 'denies' : 'covers' }} {{ s.scopes.join(', ') }}</template><template v-if="s.vendors.length"> · {{ s.vendors.join(', ') }}</template></span>
          </button>
        </section>
        <template #note>
          <p class="hint">
            <b>A hint for you to weigh, not a verdict.</b> Counted from the words when the {{ noun() }} came in, with no model involved. The panel never sees it. Machine help is not a fault, and declared editing help is not evidence about the research.
          </p>
        </template>
        <template #actions>
          <PButton size="sm" variant="ghost" icon="note" @click="emit('note')">Note on it</PButton>
          <PButton v-if="report.passages.length" size="sm" variant="ghost" icon="mark" :aria-pressed="!!marked" @click="emit('mark')">
            {{ marked ? 'Hide' : 'Mark' }} {{ report.passages.length }} passages on the page
          </PButton>
        </template>
      </PExchange>
      <AiTextDetail :report="report" @span="emit('span', $event)" />
    </template>
  </div>
</template>

<style scoped>
.estimate {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-4);
  padding: var(--pn-space-3) var(--pn-space-4) var(--pn-space-5);
  font-size: var(--pn-text-sm);
  min-width: 0;
}

.declared {
  margin: 0 0 var(--pn-space-2);
  color: var(--pn-text);
  font-size: var(--pn-text-sm);
  font-weight: 550;
}

.gauge {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-bottom: var(--pn-space-3);
}

.likely {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  column-gap: var(--pn-space-2);
  margin: 0;
}

.num {
  font: 600 var(--pn-text-2xl) / 1 var(--pn-font-display);
  font-variant-numeric: tabular-nums;
  color: var(--pn-text);
}

.of {
  margin-left: -4px;
  color: var(--pn-text-faint);
  font-size: var(--pn-text-sm);
}

.read {
  flex: 1 1 14ch;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-xs);
  line-height: 1.35;
}

/* A pencil scale, not a traffic light: the signal is graphite on tracing paper. */
.meter {
  position: relative;
  height: 6px;
  border-radius: var(--pn-radius-pill);
  background: var(--pn-border);
}

.meter > span {
  display: block;
  height: 100%;
  border-radius: inherit;
  background: var(--pn-hatch);
  box-shadow: inset 0 0 0 1px var(--pn-graphite);
}

.ceiling {
  position: absolute;
  top: -4px;
  bottom: -4px;
  width: 1px;
  background: var(--pn-text-faint);
}

.scale {
  display: flex;
  justify-content: space-between;
  gap: var(--pn-space-2);
  margin: 0;
  color: var(--pn-text-faint);
  font-size: 11px;
}

.summary {
  margin: 0;
  font-size: var(--pn-text-sm);
  line-height: 1.55;
}

.stated {
  display: flex;
  flex-direction: column;
  gap: 2px;
  margin-top: var(--pn-space-3);
}

.quote {
  all: unset;
  box-sizing: border-box;
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 6px 8px;
  border-left: 1.5px solid var(--pn-own-source);
  cursor: pointer;
}

.quote q {
  font-family: var(--pn-font-source);
  font-size: var(--pn-text-sm);
  line-height: 1.45;
  color: var(--pn-text);
}

.quote:hover {
  background: var(--pn-surface);
}

.quote:focus-visible {
  outline: var(--pn-focus-ring);
}

.at {
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
}

.hint {
  margin: 0;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-xs);
  line-height: 1.5;
}

.hint b {
  color: var(--pn-text);
  font-weight: 600;
}
</style>
