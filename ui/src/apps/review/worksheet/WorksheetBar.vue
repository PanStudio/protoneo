<script setup lang="ts">
// The review's tally, kept in view (spec 09): how much of the form is in your
// ink, one mark per required answer, the answers still to take, and the keys
// that judge it answer by answer. Its one action leads to the signature;
// once the review is signed and unchanged, it exports the form again.
import { computed } from 'vue'
import { useShortcutsStore } from '../../../kernel/shell/shortcuts'
import PButton from '../../../kernel/ui/PButton.vue'
import PMenu from '../../../kernel/ui/PMenu.vue'
import PStatus from '../../../kernel/ui/PStatus.vue'
import type { Worksheet } from './api'

const props = defineProps<{
  sheet: Worksheet
  saving: boolean
  paperOpen: boolean
  /** Your answers as a document, at any stage; the panel's drafts are left out. */
  documents?: { markdown: string; pdf: string } | null
}>()
const emit = defineEmits<{ paper: []; export: []; sign: []; jump: [fieldId: string] }>()
const shortcuts = useShortcutsStore()

const signed = computed(() => props.sheet.approval?.current === true)
// Where the signature stands: the last step is yours (ink) until it covers the answers as they are.
const status = computed<[string, string]>(() => {
  const approval = props.sheet.approval
  if (props.sheet.status === 'exported' && (!approval || approval.current)) return ['completed', 'Exported']
  if (approval?.current) return ['completed', 'Signed']
  if (props.sheet.missing.length) return ['draft', 'Draft']
  return ['awaiting_human', approval ? 'Changed since you signed' : 'Ready to sign']
})
const name = (id: string) => (props.sheet.fields.find((f) => f.fieldId === id)?.question ?? id).replace(/\s*\(required\)\s*$/i, '')
const missingNames = computed(() => props.sheet.missing.map((id) => ({ id, name: name(id) })))
const required = computed(() => props.sheet.fields.filter((f) => f.required))
const mine = computed(() => required.value.filter((f) => !props.sheet.missing.includes(f.fieldId)).length)
// One mark per required answer: ink when it is yours, hatched while it is the panel's draft.
const marks = computed(() =>
  required.value.map((f) => ({ id: f.fieldId, by: !props.sheet.missing.includes(f.fieldId) ? 'you' : f.origin === 'panel' && f.value ? 'panel' : 'none' })),
)
</script>

<template>
  <header class="bar">
    <div class="tally">
      <span class="count"><b class="pn-num">{{ mine }}</b> of {{ required.length }} answers are yours</span>
      <PStatus :status="status[0]" :label="status[1]" />
      <span class="own-bar" aria-hidden="true"><i v-for="m in marks" :key="m.id" :class="m.by" /></span>
    </div>
    <button type="button" class="keys" title="The judging keys" @click="shortcuts.helpOpen = true">
      <kbd>j</kbd><kbd>k</kbd><span>to judge answer by answer</span>
    </button>
    <PButton class="paper-toggle" size="sm" icon="document" @click="emit('paper')">{{ paperOpen ? 'Hide paper' : 'Show paper' }}</PButton>
    <PMenu v-if="documents" label="Download" icon="document">
      <a :href="documents.markdown" download>Your answers as Markdown<span class="hint">.md</span></a>
      <a :href="documents.pdf" download>Your answers as PDF<span class="hint">.pdf</span></a>
    </PMenu>
    <PButton v-if="signed && sheet.packetKey" variant="primary" icon="export" :loading="saving" @click="emit('export')">Export the form</PButton>
    <PButton v-else :variant="signed ? 'secondary' : 'primary'" icon="check" :disabled="sheet.missing.length > 0" @click="emit('sign')">{{ signed ? 'Your signature' : sheet.approval ? 'Sign again' : 'Sign the review' }}</PButton>
    <p v-if="missingNames.length" class="missing" role="status">
      <span class="pn-label">Not yet yours</span>
      <a v-for="m in missingNames" :key="m.id" :href="`#ws-${m.id}-q`" class="jump" @click.prevent="emit('jump', m.id)">{{ m.name }}</a>
    </p>
  </header>
</template>

<style scoped>
.bar {
  position: sticky;
  top: 0;
  z-index: 2;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--pn-space-3);
  margin-bottom: var(--pn-space-4);
  padding-block: var(--pn-space-4) var(--pn-space-3);
  background: var(--pn-bg);
  border-bottom: 1px solid var(--pn-border);
  font-size: var(--pn-text-sm);
}

/* The status goes under the count when the pane is narrow; it is never cut short. */
.tally {
  flex: 1;
  min-width: 220px;
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 8px var(--pn-space-3);
}

.tally .pn-status {
  flex: none;
}

.count {
  font-size: var(--pn-text-md);
  color: var(--pn-text-muted);
}

.count b {
  font-family: var(--pn-font-display);
  font-size: var(--pn-text-xl);
  font-weight: 600;
  letter-spacing: -0.03em;
  color: var(--pn-ink);
  margin-right: 2px;
}

.own-bar {
  flex-basis: 100%;
  display: flex;
  gap: 3px;
  max-width: 420px;
}

.own-bar i {
  flex: 1;
  height: 8px;
  border-radius: 2px;
  box-shadow: inset 0 0 0 1px var(--pn-border-strong);
  transition: background-color var(--pn-dur-3) var(--pn-ease);
}

.own-bar i.you {
  background: var(--pn-ink);
  box-shadow: none;
}

.own-bar i.panel {
  background: var(--pn-hatch-fine);
  box-shadow: inset 0 0 0 1px var(--pn-graphite);
}

.keys {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  min-height: 32px;
  padding: 0 8px;
  border: 0;
  border-radius: var(--pn-radius);
  background: none;
  color: var(--pn-text-faint);
  font: inherit;
  font-size: var(--pn-text-xs);
  cursor: pointer;
}

.keys span {
  margin-left: 4px;
}

.keys:hover {
  background: var(--pn-desk-hover);
  color: var(--pn-text-muted);
}

.missing {
  display: flex;
  flex-basis: 100%;
  align-items: center;
  gap: 6px;
  min-width: 0;
  margin: 0;
  /* One row that scrolls sideways: ten open questions must not pin four rows of chips. */
  overflow-x: auto;
  scrollbar-width: none;
  mask-image: linear-gradient(to right, #000 calc(100% - 32px), transparent);
  padding-right: 32px;
  color: var(--pn-text-muted);
  font-size: 13px;
}

.missing .pn-label {
  position: sticky;
  left: 0;
  z-index: 1;
  flex: none;
  padding-right: 10px;
  background: var(--pn-bg);
}

.jump {
  display: inline-flex;
  flex: none;
  align-items: center;
  gap: 6px;
  padding: 2px 9px 2px 7px;
  white-space: nowrap;
  border: 1px solid var(--pn-border);
  border-radius: var(--pn-radius-pill);
  background: var(--pn-surface);
  color: var(--pn-text-muted);
}

.jump::before {
  content: '';
  width: 4px;
  height: 11px;
  background: var(--pn-hatch-fine);
}

.jump:hover {
  border-color: var(--pn-border-strong);
  color: var(--pn-text);
  text-decoration: none;
}

.paper-toggle {
  display: none;
}

/* Keys need a keyboard: a touch screen or a narrow pane shows no hint. */
@media (pointer: coarse), (max-width: 1100px) {
  .keys {
    display: none;
  }
}

@media (max-width: 960px) {
  .paper-toggle {
    display: inline-flex;
  }
}

/* A phone: the tally takes its own line, and the bar scrolls away so the ten
   "not yet yours" links do not hold a third of the screen. */
@media (max-width: 600px) {
  .bar {
    position: static;
  }

  .tally {
    flex-basis: 100%;
  }
}
</style>
