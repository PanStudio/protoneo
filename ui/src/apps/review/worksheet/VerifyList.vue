<script setup lang="ts">
// The few things the machine could not check (spec 09, verify yourself): a
// claim about other work, an artifact, a proof, a quote or a number the paper's
// text does not show. Each is tied to its place; you tick it off once you have
// looked. What you leave unticked shows on your sign-off, and is no block.
import { computed, nextTick, ref } from 'vue'
import { useRecord } from '../../../kernel/record/context'
import PButton from '../../../kernel/ui/PButton.vue'
import type { VerifyItem, VerifyKind } from './api'
import { useReview } from './context'
import { questionTitle } from './words'

const props = defineProps<{
  items: VerifyItem[] | null
  error: string | null
  checked: readonly string[]
  check: (itemId: string, done: boolean) => Promise<void>
}>()
const emit = defineEmits<{ retry: [] }>()
const review = useReview()
const record = useRecord()

const KIND: Record<VerifyKind, { tag: string; how: string }> = {
  audit: { tag: 'Audit', how: 'An audit of the draft found this and its one repair did not settle it. Check it against the paper, then keep or change your text.' },
  external: { tag: 'Beyond the paper', how: 'The paper cannot settle this. Check it against the work it names.' },
  artifact: { tag: 'Artifact', how: 'Open it and see that it is there and runs, or say in your review that you did not.' },
  proof: { tag: 'Proof', how: 'Nobody followed this proof to its end. Read it through.' },
  quote: { tag: 'Quote', how: 'The panel quoted words the paper does not have in that place. Find them.' },
  numbers: { tag: 'Numbers', how: 'The paper’s text does not show these numbers. They may come from a figure; read it.' },
}

const done = computed(() => (props.items ?? []).filter((i) => props.checked.includes(i.itemId)).length)
const busy = ref(new Set<string>())
async function tick(item: VerifyItem, box: HTMLInputElement): Promise<void> {
  busy.value = new Set(busy.value).add(item.itemId)
  try {
    await props.check(item.itemId, box.checked)
  } finally {
    const next = new Set(busy.value)
    next.delete(item.itemId)
    busy.value = next
    // A write that failed leaves the sheet as it was: the box goes back with it.
    await nextTick()
    box.checked = props.checked.includes(item.itemId)
  }
}

const fieldName = (id: string) => questionTitle(review?.sheet.value?.fields.find((f) => f.fieldId === id)?.question ?? id)
const link = (item: VerifyItem) => (item.kind === 'artifact' && /^https?:\/\//.test(item.detail) ? item.detail : null)
function read(item: VerifyItem, el: EventTarget | null): void {
  if (item.spanId) record?.openCitation({ spanId: item.spanId, eventId: item.eventId, quote: item.kind === 'quote' ? item.detail : '', status: 'unverified' }, el as HTMLElement)
}
</script>

<template>
  <section id="ws-verify" class="verify" aria-labelledby="ws-verify-h" tabindex="-1">
    <header>
      <h3 id="ws-verify-h">Verify yourself</h3>
      <p v-if="items?.length" class="tally" aria-live="polite"><b>{{ done }}</b> of {{ items.length }} checked</p>
    </header>
    <p v-if="error" class="trouble">
      The list did not load: {{ error }}
      <PButton size="sm" variant="ghost" icon="refresh" @click="emit('retry')">Try again</PButton>
    </p>
    <p v-else-if="items === null" class="lede">Finding what the panel could not check…</p>
    <p v-else-if="!items.length" class="lede">Nothing left for you to check. The panel matched every quote to the paper, and the review names no artifact, proof or other work.</p>
    <template v-else>
      <p class="lede">The panel could not check these. Look at each in the paper or beyond it and tick it off. What you leave unticked shows when you sign.</p>
      <ol>
        <li v-for="item in items" :key="item.itemId" :class="['item', { on: checked.includes(item.itemId) }]">
          <label class="pn-check">
            <input type="checkbox" :checked="checked.includes(item.itemId)" :disabled="busy.has(item.itemId)" @change="tick(item, $event.target as HTMLInputElement)" />
            <span class="what"><span class="kind">{{ KIND[item.kind].tag }}</span> <span class="t">{{ item.title }}</span></span>
          </label>
          <p :class="['detail', item.kind]">{{ item.kind === 'artifact' ? item.detail : `“${item.detail}”` }}</p>
          <p class="how">{{ KIND[item.kind].how }}</p>
          <p class="acts">
            <a v-if="link(item)" :href="link(item)!" target="_blank" rel="noopener noreferrer">Open the artifact</a>
            <button v-if="item.spanId" type="button" @click="read(item, $event.currentTarget)">Show it in the paper</button>
            <button v-if="item.eventId && record?.openEvent" type="button" @click="record.openEvent(item.eventId)">The panel's point</button>
            <span v-if="item.fieldIds.length" class="in">
              In
              <template v-for="(id, i) in item.fieldIds" :key="id"><template v-if="i">, </template><button type="button" @click="review?.goToField(id)">{{ fieldName(id) }}</button></template>
            </span>
          </p>
        </li>
      </ol>
    </template>
  </section>
</template>

<style scoped>
.verify {
  display: grid;
  gap: var(--pn-space-3);
  padding: var(--pn-space-5) 0 var(--pn-space-4);
  border-top: 1px solid var(--pn-border);
  scroll-margin-top: 11.75rem;
}

@media (max-width: 600px) {
  .verify {
    scroll-margin-top: var(--pn-space-2);
  }
}

header {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--pn-space-2);
}

h3 {
  margin: 0;
  font: 600 var(--pn-text-lg) / 1.25 var(--pn-font-display);
}

.tally {
  margin: 0;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
  font-variant-numeric: tabular-nums;
}

.tally b {
  color: var(--pn-ink);
  font: 600 var(--pn-text-lg) var(--pn-font-display);
}

.lede,
.trouble {
  max-width: var(--pn-reading-measure);
  margin: 0;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
}

.trouble {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--pn-space-2);
  color: var(--pn-danger);
}

/* A checklist on the page's ruled lines: each thing to check a row, its box in the margin. */
ol {
  display: grid;
  margin: 0;
  padding: 0;
  list-style: none;
  max-width: var(--pn-reading-measure);
  border-top: 1px solid var(--pn-border);
}

.item {
  display: grid;
  gap: 4px;
  padding: var(--pn-space-3) 0 var(--pn-space-3) 0;
  border-bottom: 1px solid var(--pn-border);
  transition: opacity var(--pn-dur-2) var(--pn-ease);
}

.what {
  font-size: var(--pn-text-sm);
  font-weight: 600;
  line-height: 1.4;
}

.kind {
  margin-right: 6px;
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
  font-weight: 650;
  letter-spacing: 0.06em;
  text-transform: uppercase;
}

.detail,
.how,
.acts {
  margin: 0 0 0 calc(16px + var(--pn-space-2));
}

.detail {
  color: var(--pn-text);
  font: var(--pn-text-sm) / 1.5 var(--pn-font-display);
  overflow-wrap: anywhere;
}

.detail.artifact {
  font: var(--pn-text-xs) / 1.5 var(--pn-font-mono);
}

.how {
  color: var(--pn-text-muted);
  font-size: var(--pn-text-xs);
}

.acts {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 2px var(--pn-space-3);
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
}

.acts a,
.acts button {
  padding: 0;
  border: 0;
  background: none;
  color: var(--pn-ink);
  font: 500 var(--pn-text-xs) var(--pn-font);
  text-decoration: underline;
  text-underline-offset: 3px;
  cursor: pointer;
}

/* Checked: the row steps back and its title is struck through in ink. */
.item.on {
  opacity: 0.62;
}

.item.on .t {
  text-decoration: line-through 1.5px var(--pn-ink);
}

.item.on:hover,
.item.on:focus-within {
  opacity: 1;
}

@media (prefers-reduced-motion: reduce) {
  .item {
    transition: none;
  }
}

@media print {
  .acts,
  .how {
    display: none;
  }
}
</style>
