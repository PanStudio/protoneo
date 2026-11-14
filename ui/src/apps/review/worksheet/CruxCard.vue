<script setup lang="ts">
// One split the panel left open (spec 09, judging the review). On a score:
// the seats at the lowest and the highest, each camp with its strongest
// reason, the seats between named apart. On a point: the claim, who made it,
// and the challenges still standing against it. Under either, your ruling.
import { computed, reactive } from 'vue'
import { useRecord } from '../../../kernel/record/context'
import RecordProse from '../../../kernel/record/RecordProse.vue'
import type { LedgerEntry } from '../../../kernel/run/adapters'
import type { WorksheetField } from './api'
import { claimAnchor, useReview } from './context'
import { cappedReason, criterionSplit, fieldSplit, sideValue, type Camp } from './cruxes'
import RulingBar, { type SideChoice } from './RulingBar.vue'
import { questionTitle } from './words'

const props = defineProps<{ cruxId: string; title: string; field?: WorksheetField | null }>()
const review = useReview()
const record = useRecord()
const [kind, target] = [props.cruxId.slice(0, props.cruxId.indexOf(':')), props.cruxId.slice(props.cruxId.indexOf(':') + 1)]
const shown = computed(() => {
  const s = review?.sheet.value
  return !!s && (s.cruxes.includes(props.cruxId) || props.cruxId in s.rulings)
})
const ruled = computed(() => !!review?.sheet.value?.rulings[props.cruxId])
const name = (seat: string) => record?.roster.short(seat) ?? seat
const color = (seat: string) => record?.roster.color(seat)

const split = computed(() => {
  if (kind !== 'criterion') return null
  if (props.field) return fieldSplit(props.field)
  const c = review?.criterion(target)
  return c ? criterionSplit(c, review?.snapshot ?? null) : null
})
// A camp speaks through its most confident seat.
function voice(camp: Camp): { seat: string; entry: LedgerEntry } | null {
  const said = camp.seats
    .map((seat) => ({ seat, entry: review?.stance(seat, target) ?? null }))
    .filter((x): x is { seat: string; entry: LedgerEntry } => !!x.entry?.text)
  return said.sort((a, b) => (b.entry.confidence ?? 0) - (a.entry.confidence ?? 0))[0] ?? null
}
// A capped score leads with why the rubric lowered it: the reason may argue the higher one.
const camps = computed(() =>
  split.value ? [split.value.low, split.value.high].map((camp) => { const v = voice(camp); return { camp, voice: v, said: v ? cappedReason(v.entry.text) : null } }) : [],
)

const claim = computed(() => (kind === 'claim' ? (record?.event(target) ?? null) : null))
const challenges = computed(() => {
  const crux = review?.snapshot?.cruxes.find((c) => c.kind === 'claim' && c.eventId === target)
  return (crux?.openItems ?? []).map((id) => record?.event(id)).filter((e): e is LedgerEntry => !!e)
})
const bearsOn = computed(() => {
  const id = claim.value?.criterionId
  return id ? (review?.criterion(id)?.title ?? id) : null
})

const sides = computed<SideChoice[]>(() => {
  const s = split.value
  if (s) {
    const take = (side: 'lower' | 'higher', camp: Camp) => ({ side, label: side === 'lower' ? 'With the lower' : 'With the higher', sub: camp.label, value: sideValue(s, side) })
    return [take('lower', s.low), { side: 'neither', label: 'Neither' }, take('higher', s.high)]
  }
  return kind === 'claim'
    ? [{ side: 'falls', label: 'It falls' }, { side: 'neither', label: 'Neither' }, { side: 'holds', label: 'It holds' }]
    : [{ side: 'lower', label: 'Lower' }, { side: 'neither', label: 'Neither' }, { side: 'higher', label: 'Higher' }]
})
const heading = computed(() => {
  if (kind === 'claim') return 'A point the panel still disputes'
  return props.field ? 'The panel is split on this score' : `The panel is split on ${questionTitle(props.title)}`
})
// Each card a region of its own name: the heading alone repeats from card to card.
const regionName = computed(() => (kind === 'claim' ? `A disputed point: ${props.title}` : `The panel's split on ${questionTitle(props.title)}`))
const unfolded = reactive(new Set<string>())
const fold = (key: string) => (unfolded.has(key) ? unfolded.delete(key) : unfolded.add(key))
</script>

<template>
  <section v-if="shown && (split || claim)" :id="kind === 'claim' ? claimAnchor(target) : undefined" :class="['crux', { ruled }]" :aria-label="regionName" tabindex="-1">
    <header class="head">
      <span class="tag">{{ ruled ? 'Ruled' : 'Open' }}</span>
      <h4>{{ heading }}</h4>
    </header>

    <div v-if="split" class="camps">
      <div v-for="({ camp, voice: v, said }, i) in camps" :key="camp.rank" :class="['camp', i ? 'high' : 'low']">
        <p class="score"><span class="pn-sr-only">{{ i ? 'Highest' : 'Lowest' }}: </span>{{ camp.label }}</p>
        <p class="seats">
          <span v-for="seat in camp.seats" :key="seat" class="seat"><i :style="{ background: color(seat) }" aria-hidden="true" />{{ name(seat) }}</span>
        </p>
        <template v-if="v && said">
          <p v-if="said.capped" class="capped">{{ said.capped }}</p>
          <blockquote :class="['why', { all: unfolded.has(camp.label) }]"><RecordProse inline :text="said.reason" :speaker="v.seat" /></blockquote>
          <button v-if="said.reason.length > 220" type="button" class="more" :aria-expanded="unfolded.has(camp.label)" @click="fold(camp.label)">
            {{ unfolded.has(camp.label) ? 'Fold' : `Read all of ${name(v.seat)}'s reason` }}
          </button>
        </template>
      </div>
      <span class="or" aria-hidden="true"><span>or</span></span>
    </div>
    <p v-if="split?.between.length" class="between">
      Between them:
      <span v-for="b in split.between" :key="b.seat" class="seat"><i :style="{ background: color(b.seat) }" aria-hidden="true" />{{ name(b.seat) }} <b>{{ b.label }}</b></span>
    </p>

    <template v-if="claim">
      <blockquote :class="['claim', { all: unfolded.has('claim') }]"><RecordProse inline :text="claim.text" :speaker="claim.speaker" /></blockquote>
      <p class="by">
        <span class="seat"><i :style="{ background: color(claim.speaker) }" aria-hidden="true" />{{ name(claim.speaker) }}</span>
        <span v-if="bearsOn">, on {{ bearsOn }}</span>
        <button v-if="claim.citations[0]?.spanId" type="button" class="more" @click="record?.openCitation(claim.citations[0]!, $event.currentTarget as HTMLElement)">Read the passage</button>
      </p>
      <ul v-if="challenges.length" class="challenges" aria-label="Challenges still standing">
        <li v-for="c in challenges" :key="c.eventId">
          <span class="seat"><i :style="{ background: color(c.speaker) }" aria-hidden="true" />{{ name(c.speaker) }}</span>
          <span :class="['text', { all: unfolded.has(c.eventId) }]"><RecordProse inline :text="c.text" :speaker="c.speaker" /></span>
          <button v-if="c.text.length > 220" type="button" class="more" :aria-expanded="unfolded.has(c.eventId)" @click="fold(c.eventId)">{{ unfolded.has(c.eventId) ? 'Fold' : 'Read all' }}</button>
        </li>
      </ul>
    </template>

    <RulingBar :crux-id="cruxId" :title="title" :sides="sides" :unscored="field && field.value == null ? field.fieldId : null" />
  </section>
</template>

<style scoped>
.crux {
  display: grid;
  gap: var(--pn-space-3);
  padding: var(--pn-space-3) var(--pn-space-4) var(--pn-space-4);
  border: 1px solid var(--pn-border);
  border-left: 3px solid var(--pn-signal);
  border-radius: var(--pn-radius);
  background: color-mix(in oklch, var(--pn-signal-soft) 45%, var(--pn-bg));
  scroll-margin-top: 11.75rem;
}

.crux.ruled {
  border-left-color: var(--pn-ink);
  background: color-mix(in oklch, var(--pn-ink-soft) 45%, var(--pn-bg));
}

.crux:focus {
  outline: none;
}

.head {
  display: flex;
  align-items: baseline;
  gap: var(--pn-space-2);
}

.head h4 {
  margin: 0;
  font: 600 var(--pn-text-md) / 1.3 var(--pn-font-display);
}

.tag {
  flex: none;
  padding: 1px 7px;
  border-radius: 999px;
  background: var(--pn-signal);
  color: var(--pn-bg);
  font: 600 10px / 1.5 var(--pn-font);
  letter-spacing: 0.06em;
  text-transform: uppercase;
}

.ruled .tag {
  background: var(--pn-ink);
}

.camps {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr);
  gap: var(--pn-space-3);
}

.camp {
  display: grid;
  align-content: start;
  gap: 6px;
  min-width: 0;
}

.camp.high {
  order: 2;
  text-align: right;
  justify-items: end;
}

/* A hairline between the camps with the word on it. */
.or {
  order: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
  color: var(--pn-text-faint);
  font: italic var(--pn-text-xs) var(--pn-font-display);
}

.or::before,
.or::after {
  content: '';
  flex: 1;
  width: 1px;
  background: var(--pn-border-strong);
}

.score {
  margin: 0;
  font: 600 var(--pn-text-md) var(--pn-font-display);
  font-variant-numeric: lining-nums;
}

.seats,
.between,
.by {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 2px 10px;
  margin: 0;
  font-size: var(--pn-text-xs);
  color: var(--pn-text-muted);
}

.camp.high .seats {
  justify-content: flex-end;
}

.capped {
  margin: 0;
  font-size: var(--pn-text-xs);
  font-weight: 600;
  color: var(--pn-signal);
}

.seat {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  white-space: nowrap;
}

.seat i {
  width: 7px;
  height: 7px;
  border-radius: 50%;
}

.why,
.claim,
.challenges .text {
  display: -webkit-box;
  margin: 0;
  overflow: hidden;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 4;
  line-clamp: 4;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
  line-height: 1.5;
  text-align: left;
}

.why.all,
.claim.all,
.challenges .text.all {
  display: block;
}

.claim {
  padding-left: var(--pn-space-3);
  border-left: 2px solid var(--pn-graphite);
  color: var(--pn-text);
  font-family: var(--pn-font-display);
}

.more {
  justify-self: start;
  padding: 0;
  border: 0;
  background: none;
  color: var(--pn-ink);
  font: 500 var(--pn-text-xs) var(--pn-font);
  text-decoration: underline;
  text-underline-offset: 3px;
  cursor: pointer;
}

.camp.high .more {
  justify-self: end;
}

.between b {
  font-weight: 600;
  color: var(--pn-text);
}

.challenges {
  display: grid;
  gap: var(--pn-space-2);
  margin: 0;
  padding: 0;
  list-style: none;
}

.challenges li {
  display: grid;
  gap: 2px;
  font-size: var(--pn-text-xs);
}

@media (max-width: 600px) {
  .camps {
    grid-template-columns: 1fr;
    gap: var(--pn-space-3);
  }

  .camp.high {
    text-align: left;
    justify-items: start;
  }

  .camp.high .seats {
    justify-content: flex-start;
  }

  .camp.high .more {
    justify-self: start;
  }

  .or {
    display: none;
  }
}

/* Paper prints every reason whole, so nothing is left to unfold. */
@media print {
  .more {
    display: none;
  }
}
</style>
