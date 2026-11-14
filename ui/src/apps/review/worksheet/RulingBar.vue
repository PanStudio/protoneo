<script setup lang="ts">
// Your call on one split (spec 09, judging the review): a side or neither,
// with a line of why that goes on the record. Siding with a camp on a rating
// takes its score into your answer in the same write; the pressed side is the
// ruling in ink, and withdrawing it leaves the score you set.
import { computed, ref, watch } from 'vue'
import PButton from '../../../kernel/ui/PButton.vue'
import { formatWhen } from '../../../kernel/ui/status'
import type { Answer, Side } from './api'
import { useReview } from './context'
import { rulingSaid } from './cruxes'

export interface SideChoice {
  side: Side
  label: string
  /** The score the side stands on, said small under it. */
  sub?: string
  /** The rating it sets on the form, if any. */
  value?: Answer | null
}

const props = defineProps<{
  cruxId: string
  title: string
  sides: SideChoice[]
  /** The answer this split scores, while it is still empty: ruling neither leaves it to you. */
  unscored?: string | null
}>()
const review = useReview()
const ruling = computed(() => review?.sheet.value?.rulings[props.cruxId] ?? null)
const note = ref(ruling.value?.note ?? '')
watch(
  () => ruling.value?.note,
  (v) => (note.value = v ?? note.value),
)
const busy = ref(false)
const said = ref('')
const noteId = `why-${props.cruxId.replace(/[^\w-]/g, '-')}`

async function send(side: Side | null, value: Answer | null, sub: string | null): Promise<void> {
  if (!review || busy.value) return
  busy.value = true
  const ok = await review.rule(props.cruxId, value !== null ? { side, note: note.value, value } : { side, note: note.value })
  busy.value = false
  if (ok) said.value = rulingSaid(props.title, side, value !== null ? sub : null) + (yours(side) ? ' The score is yours to give.' : '')
}
const yours = (side: Side | null | undefined) => side === 'neither' && !!props.unscored

const pick = (s: SideChoice) => (ruling.value?.side === s.side ? undefined : send(s.side, s.value ?? null, s.sub ?? null))
const withdraw = () => send(null, null, null)
// A changed note re-records the ruling as it stands, leaving the score alone.
function keepNote(): void {
  if (ruling.value && note.value.trim() !== ruling.value.note) void send(ruling.value.side, null, null)
}
</script>

<template>
  <div class="ruling" role="group" :aria-label="`Your ruling on ${title}`">
    <div class="sides">
      <button
        v-for="s in sides"
        :key="s.side"
        type="button"
        :class="['side', s.side]"
        :aria-pressed="ruling?.side === s.side"
        :aria-describedby="noteId"
        :disabled="busy"
        @click="pick(s)"
      >
        <span class="say">{{ s.label }}</span>
        <span v-if="s.sub" class="sub">{{ s.sub }}</span>
      </button>
    </div>
    <label class="why">
      <span class="pn-sr-only">Why, in a line</span>
      <input :id="noteId" v-model="note" class="pn-input" maxlength="4000" placeholder="Why, in a line. It goes on the record with your ruling." @change="keepNote" />
    </label>
    <p v-if="yours(ruling?.side)" class="next">
      Neither side holds, so the score is yours to give.
      <PButton size="sm" variant="ghost" @click="review?.goToField(unscored!)">Give your score</PButton>
    </p>
    <p v-if="ruling" class="stamp">
      <span>Ruled {{ formatWhen(ruling.at) }}</span>
      <PButton size="sm" variant="ghost" :disabled="busy" @click="withdraw">Withdraw</PButton>
    </p>
    <p class="pn-sr-only" role="status">{{ said }}</p>
  </div>
</template>

<style scoped>
.ruling {
  display: grid;
  gap: var(--pn-space-2);
}

.sides {
  display: grid;
  grid-auto-flow: column;
  grid-auto-columns: minmax(0, 1fr);
  gap: 6px;
}

.side {
  display: grid;
  align-content: center;
  gap: 1px;
  min-height: 48px;
  padding: 6px 10px;
  border: 1px solid var(--pn-border-strong);
  border-radius: var(--pn-radius);
  background: var(--pn-bg);
  color: var(--pn-text);
  font: 500 var(--pn-text-sm) var(--pn-font);
  text-align: center;
  cursor: pointer;
  transition:
    background-color var(--pn-dur-1) var(--pn-ease),
    border-color var(--pn-dur-1) var(--pn-ease),
    transform var(--pn-dur-1) var(--pn-ease);
}

.side.neither {
  max-width: 9rem;
  justify-self: center;
  width: 100%;
  color: var(--pn-text-muted);
}

.side:hover:not(:disabled, [aria-pressed='true']) {
  border-color: var(--pn-ink);
  background: var(--pn-desk-hover);
}

.side:active:not(:disabled) {
  transform: translateY(1px);
}

.side[aria-pressed='true'] {
  border-color: var(--pn-ink);
  background: var(--pn-ink);
  color: var(--pn-on-ink);
}

.side:disabled {
  cursor: progress;
}

.sub {
  font-size: var(--pn-text-xs);
  font-weight: 400;
  opacity: 0.8;
}

.next {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: var(--pn-space-2);
  margin: 0;
  color: var(--pn-signal);
  font-size: var(--pn-text-sm);
  font-weight: 600;
}

.why .pn-input {
  width: 100%;
}

.stamp {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--pn-space-2);
  margin: 0;
  color: var(--pn-ink);
  font: italic var(--pn-text-xs) var(--pn-font-display);
}

/* On a phone the three sides stack, each a full-width row: the side on
   the left, the score it gives on the right. */
@media (max-width: 600px) {
  .sides {
    grid-auto-flow: row;
  }

  .side {
    display: flex;
    align-items: center;
    justify-content: space-between;
    min-height: 44px;
    text-align: left;
  }

  .side.neither {
    max-width: none;
  }
}

@media (prefers-reduced-motion: reduce) {
  .side {
    transition: none;
  }
}

/* On paper a ruling is the side you took and why; an open split prints no buttons. */
/* On paper the ruling is a line of ink, not a pressed key. */
@media print {
  .sides {
    display: block;
  }

  .side[aria-pressed='true'] {
    display: flex;
    flex-wrap: wrap;
    gap: 0 0.75ch;
    min-height: 0;
    padding: 0 0 0 10px;
    border: 0;
    border-left: 2px solid var(--pn-ink);
    border-radius: 0;
    background: none;
    color: var(--pn-ink);
    text-align: left;
  }

  .side[aria-pressed='true'] .sub {
    color: var(--pn-text-muted);
  }

  .next,
  .side:not([aria-pressed='true']),
  .sides:not(:has([aria-pressed='true'])),
  .why:has(.pn-input:placeholder-shown) {
    display: none;
  }
}
</style>
