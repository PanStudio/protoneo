<script setup lang="ts">
// The review's last page (spec 09, sign-off): what your signature covers, the
// scores you give against the panel's, what you ruled and what you left
// unverified. Signing records it on the job and exports it; a change after
// that shows, and asks you to sign again. Open notes and unticked checks are
// yours to weigh, not blocks; only a required answer that is not yours is.
import { computed, ref } from 'vue'
import { useRecord } from '../../../kernel/record/context'
import { useToastsStore } from '../../../kernel/stores/toasts'
import PButton from '../../../kernel/ui/PButton.vue'
import type { VerifyItem, Worksheet } from './api'
import { useReview } from './context'
import { fieldSplit } from './cruxes'
import { saveFile } from './saveFile'
import FinalScores from './FinalScores.vue'
import { coverage, fileStem, orderedRulings, signedReview, whenSaid, type RulingLine } from './signed'
import { questionTitle } from './words'

const props = defineProps<{
  sheet: Worksheet
  title: string
  items: VerifyItem[] | null
  /** The fields with notes still pencilled on them, in form order. */
  noted: { fieldId: string; count: number }[]
  saving: boolean
  approve: () => Promise<boolean>
  exportForm: () => Promise<void>
  failed: () => string | null
}>()
const review = useReview()
const record = useRecord()
const toasts = useToastsStore()

const covers = computed(() => coverage(props.sheet))
const notes = computed(() => props.noted.reduce((n, x) => n + x.count, 0))
const unchecked = computed(() => (props.items ?? []).filter((i) => !props.sheet.checked.includes(i.itemId)))
const unruled = computed(() => props.sheet.cruxes.filter((id) => !props.sheet.rulings[id]).length)
const missing = computed(() => props.sheet.missing)
const approval = computed(() => props.sheet.approval)

const rulings = computed<RulingLine[]>(() =>
  orderedRulings(props.sheet).map(([id, r]) => {
    const [kind, target = ''] = id.split(/:(.*)/s)
    if (kind === 'claim') {
      const text = record?.event(target)?.text ?? ''
      return { title: text ? `The point “${text.length > 60 ? `${text.slice(0, 60).trimEnd()}…` : text}”` : 'A disputed point', side: r.side, score: null, note: r.note }
    }
    const f = props.sheet.fields.find((x) => x.criterionId === target)
    const split = f ? fieldSplit(f) : null
    const camp = split && (r.side === 'higher' ? split.high : r.side === 'lower' ? split.low : null)
    return { title: f ? questionTitle(f.question) : (review?.criterion(target)?.title ?? target), side: r.side, score: camp ? camp.label : null, note: r.note }
  }),
)
const SIDE = { higher: 'With the higher', lower: 'With the lower', neither: 'Neither side', holds: 'It holds', falls: 'It falls' } as const

function downloadSigned(): void {
  const at = approval.value?.at ?? new Date().toISOString()
  const md = signedReview({
    title: props.title,
    signedAt: new Date(at).toLocaleString(undefined, { dateStyle: 'long', timeStyle: 'short', hour12: false }),
    sheet: props.sheet,
    rulings: rulings.value,
    items: props.items ?? [],
  })
  saveFile(`${fileStem(props.title)}-signed-review.md`, new Blob([md], { type: 'text/markdown' }))
}

// What went wrong, said at the signature: the form's own error line is a page away.
const failure = ref<string | null>(null)
const sentence = (text: string) => `${text.charAt(0).toUpperCase()}${text.slice(1).replace(/[.\s]*$/, '')}.`

// One download per click: the venue's form when the job has one, else the signed review.
async function deliver(): Promise<void> {
  failure.value = null
  if (props.sheet.packetKey) {
    await props.exportForm()
    const error = props.failed()
    if (error) failure.value = `Signed, but the form did not export. ${sentence(error)} Try the export again.`
    else toasts.push("Signed. The venue's form is in your downloads.", 'ok')
  } else {
    downloadSigned()
    toasts.push('Signed. The signed review is in your downloads.', 'ok')
  }
}
async function sign(): Promise<void> {
  failure.value = null
  if (await props.approve()) await deliver()
  else failure.value = `Not signed. ${sentence(props.failed() ?? 'the server did not answer')} Your answers are kept; try again.`
}
</script>

<template>
  <section id="ws-sign" class="signoff" aria-labelledby="ws-sign-h" tabindex="-1">
    <header>
      <p class="step">The last step</p>
      <h3 id="ws-sign-h">Sign the review</h3>
      <p class="lede">Your signature covers the answers as they stand. Notes and unticked checks are yours to weigh; only a required answer that is not yours yet holds it back.</p>
    </header>

    <div class="ledger">
      <dl class="covers">
        <div><dt>Drafts taken as written</dt><dd>{{ covers.accepted }}</dd></div>
        <div><dt>Answers you edited</dt><dd>{{ covers.edited }}</dd></div>
        <div><dt>Answers you wrote</dt><dd>{{ covers.written }}</dd></div>
        <div><dt>Ratings and checks you set</dt><dd>{{ covers.rated }}</dd></div>
        <div v-if="rulings.length || unruled"><dt>Splits you ruled on</dt><dd>{{ rulings.length }}<small v-if="unruled"> of {{ rulings.length + unruled }}</small></dd></div>
        <div v-if="items?.length" :class="{ warn: unchecked.length }">
          <dt>Left unverified <button v-if="unchecked.length" type="button" @click="review?.goTo('ws-verify')">See the list</button></dt>
          <dd>{{ unchecked.length }}<small> of {{ items.length }}</small></dd>
        </div>
        <div v-if="notes" class="warn">
          <dt>Notes left open <button type="button" @click="review?.goToField(noted[0]!.fieldId)">Go to the first</button></dt>
          <dd>{{ notes }}</dd>
        </div>
        <div v-if="missing.length" class="bad">
          <dt>Required, not yours yet <button type="button" @click="review?.goToField(missing[0]!)">Go to the first</button></dt>
          <dd>{{ missing.length }}</dd>
        </div>
      </dl>

      <FinalScores :sheet="sheet" />
    </div>

    <ul v-if="rulings.length" class="rulings">
      <li v-for="r in rulings" :key="r.title"><b>{{ r.title }}</b> {{ SIDE[r.side] }}<template v-if="r.score"> · {{ r.score }}</template><span v-if="r.note" class="note">“{{ r.note }}”</span></li>
    </ul>

    <!-- The signature line: empty and dashed until you sign; ink once you have. -->
    <div :class="['sign', { signed: approval?.current, stale: approval && !approval.current }]">
      <p v-if="approval?.current" class="mark">Signed {{ whenSaid(approval.at) }}</p>
      <p v-else-if="approval" class="mark">You changed the review after you signed it {{ whenSaid(approval.at) }}. Sign again to cover the changes.</p>
      <p v-else-if="missing.length" class="mark">{{ missing.length }} required {{ missing.length === 1 ? 'answer is' : 'answers are' }} not yours yet.</p>
      <p v-else class="mark">Signing records the review as yours and exports {{ sheet.packetKey ? "the venue's form" : 'the signed review' }}.</p>
      <div class="acts">
        <PButton v-if="!approval?.current" icon="check" :disabled="missing.length > 0" :loading="saving" @click="sign">{{ approval ? 'Sign again and export' : 'Sign and export' }}</PButton>
        <template v-else>
          <PButton v-if="sheet.packetKey" variant="secondary" icon="export" :loading="saving" @click="deliver">Export the form</PButton>
          <PButton variant="secondary" icon="document" @click="downloadSigned">Download the signed review</PButton>
        </template>
      </div>
      <p v-if="failure" class="fail">{{ failure }}</p>
    </div>
  </section>
</template>

<style scoped>
/* A signature page: a double rule opens it, a ledger of what it covers, and a
   line at the foot that stays dashed until you sign it in ink. */
.signoff {
  display: grid;
  gap: var(--pn-space-4);
  margin-top: var(--pn-space-4);
  padding: var(--pn-space-5) 0 var(--pn-space-6);
  border-top: 3px double var(--pn-border-strong);
  container-type: inline-size;
  scroll-margin-top: 11.75rem;
}

.step {
  margin: 0;
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
  font-weight: 650;
  letter-spacing: 0.08em;
  text-transform: uppercase;
}

h3 {
  margin: 2px 0 var(--pn-space-1);
  font: 600 var(--pn-text-xl) / 1.15 var(--pn-font-display);
  letter-spacing: -0.015em;
}

.lede {
  max-width: var(--pn-reading-measure);
  margin: 0;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
}

.ledger {
  display: grid;
  gap: var(--pn-space-5);
}

/* The scores lead; beside the ledger only when both have room to read. */
.ledger > :deep(.scores) {
  order: -1;
}

@container (min-width: 760px) {
  .ledger {
    grid-template-columns: minmax(0, 0.9fr) minmax(0, 1.1fr);
  }

  .ledger > :deep(.scores) {
    order: 0;
  }
}

.covers {
  display: grid;
  margin: 0;
  align-content: start;
}

.covers > div {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--pn-space-3);
  padding: 6px 0;
  border-bottom: 1px dotted var(--pn-border-strong);
}

dt {
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
}

dt button {
  margin-left: 6px;
  padding: 0;
  border: 0;
  background: none;
  color: var(--pn-ink);
  font: 500 var(--pn-text-xs) var(--pn-font);
  text-decoration: underline;
  text-underline-offset: 3px;
  cursor: pointer;
}

dd {
  margin: 0;
  font: 600 var(--pn-text-lg) var(--pn-font-display);
  font-variant-numeric: lining-nums tabular-nums;
}

dd small {
  color: var(--pn-text-faint);
  font: 400 var(--pn-text-xs) var(--pn-font);
}

.warn dd {
  color: var(--pn-signal);
}

.bad dt,
.bad dd {
  color: var(--pn-danger);
}

.rulings {
  display: grid;
  gap: 4px;
  max-width: var(--pn-reading-measure);
  margin: 0;
  padding: 0;
  list-style: none;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-sm);
}

.rulings b {
  color: var(--pn-text);
  font-weight: 600;
}

.rulings .note {
  display: block;
  font: italic var(--pn-text-sm) var(--pn-font-display);
}

.sign {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  justify-content: space-between;
  gap: var(--pn-space-3);
  padding-top: var(--pn-space-3);
  border-top: 1.5px dashed var(--pn-border-strong);
}

.sign.signed {
  border-top: 2px solid var(--pn-ink);
}

.sign.stale {
  border-top-color: var(--pn-signal);
}

.mark {
  max-width: 34rem;
  margin: 0;
  color: var(--pn-text-muted);
  font: italic var(--pn-text-md) / 1.4 var(--pn-font-display);
}

.signed .mark {
  color: var(--pn-ink);
  font-weight: 600;
}

.stale .mark {
  color: var(--pn-signal);
}

.acts {
  display: flex;
  flex-wrap: wrap;
  gap: var(--pn-space-2);
}

/* The page's alert already speaks it; this is for the eye that is here. */
.fail {
  flex-basis: 100%;
  margin: 0;
  color: var(--pn-danger);
  font-size: var(--pn-text-sm);
}

@media (max-width: 600px) {
  .signoff {
    scroll-margin-top: var(--pn-space-2);
  }
}

@media print {
  .acts,
  dt button {
    display: none;
  }
}
</style>
