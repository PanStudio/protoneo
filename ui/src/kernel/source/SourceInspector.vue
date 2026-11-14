<script setup lang="ts">
// The surface's default detail view: the passage, object or reference in hand,
// with links to the spans that bear on it.
import { computed } from 'vue'
import PBadge from '../ui/PBadge.vue'
import PEmpty from '../ui/PEmpty.vue'
import type { HeadingEntry, ObjectEntry, ReferenceEntry, Span } from './adapters'
import { captionOf, readable } from './printed'
import type { PassageSelection } from './layers'
import { describedAs, descriptionText, OBJECT_STATUS, pipeTable, REFERENCE_FLAG, sectionPaths, spanLabel } from './navigator'

const props = defineProps<{
  selection: PassageSelection | null
  object: ObjectEntry | null
  reference: ReferenceEntry | null
  spans: readonly Span[]
  figureUrl: (spanId: string) => string
  /** The outline and title, which name the section a linked span sits in; without them, the parse's own path. */
  outline?: readonly HeadingEntry[]
  title?: string | null
}>()
const emit = defineEmits<{ 'span-link': [spanId: string] }>()

const byId = computed(() => new Map(props.spans.map((s) => [s.spanId, s])))
const known = (ids: readonly string[]): Span[] => ids.map((id) => byId.value.get(id)).filter((s): s is Span => !!s)
const paths = computed(() => (props.outline?.length ? sectionPaths(props.outline, props.spans, props.title ?? null) : null))
const label = (span: Span) => spanLabel(span, paths.value?.get(span.spanId) ?? null)

const objectSpan = computed(() => (props.object?.span_id ? (byId.value.get(props.object.span_id) ?? null) : null))
const caption = computed(() => (props.object ? captionOf(props.object) : null))
const table = computed(() => (props.object?.kind === 'table' && objectSpan.value ? pipeTable(objectSpan.value.text) : null))
const description = computed(() => (props.object?.kind === 'table' ? '' : descriptionText(objectSpan.value)))
const machineWritten = computed(() => props.object?.status === 'described' || props.object?.status === 'decoded')
const passageSpans = computed(() => (props.selection ? known(props.selection.spanIds) : []))
// A described figure in hand is a model's account of the image, never the source's words.
const described = computed(() => !props.selection?.quote && !!describedAs(passageSpans.value[0] ?? null))
const passageText = computed(() =>
  described.value ? descriptionText(passageSpans.value[0]!) : readable(props.selection?.quote ?? passageSpans.value[0]?.text.replace(/^#+\s+/, '') ?? ''),
)
</script>

<template>
  <div class="inspector">
    <template v-if="object">
      <header class="top">
        <h2>{{ object.label }}</h2>
        <PBadge :tone="OBJECT_STATUS[object.status].tone">{{ OBJECT_STATUS[object.status].word }}</PBadge>
        <span v-if="object.page" class="pn-faint where">p. {{ object.page }}</span>
      </header>
      <img v-if="object.has_crop && object.span_id && !table" class="crop" :src="figureUrl(object.span_id)" :alt="object.caption || object.label" />
      <p v-if="caption" :class="['caption', { caps: caption.caps }]">{{ caption.text }}</p>
      <div v-if="table" class="pn-scroll-x">
        <table class="pn-table">
          <thead>
            <tr><th v-for="(c, i) in table[0]" :key="i">{{ c }}</th></tr>
          </thead>
          <tbody>
            <tr v-for="(row, r) in table.slice(1)" :key="r"><td v-for="(c, i) in row" :key="i">{{ c }}</td></tr>
          </tbody>
        </table>
      </div>
      <section v-if="description" class="block">
        <PBadge v-if="machineWritten" mono>Machine-generated</PBadge>
        <p class="body" :class="{ mono: object.kind === 'equation' }">{{ description }}</p>
        <p v-if="machineWritten" class="pn-faint hint">A model wrote this description from the image. It is not text from the source.</p>
      </section>
      <section class="block">
        <h3 class="pn-label">Mentioned in</h3>
        <p v-if="!object.mentions.length" class="pn-faint hint">No span mentions it.</p>
        <button v-for="s in known(object.mentions)" :key="s.spanId" type="button" class="link" @click="emit('span-link', s.spanId)">{{ label(s) }}</button>
      </section>
    </template>

    <template v-else-if="reference">
      <header class="top">
        <h2>Reference<template v-if="reference.number !== null && reference.number !== undefined"> [{{ reference.number }}]</template></h2>
      </header>
      <p class="body">{{ reference.text }}</p>
      <div v-if="reference.flags.length" class="flags">
        <PBadge v-for="f in reference.flags" :key="f" tone="warn">{{ REFERENCE_FLAG[f] }}</PBadge>
      </div>
      <p v-if="reference.doi" class="pn-mono where">DOI {{ reference.doi }}</p>
      <p v-if="reference.url" class="where"><a :href="reference.url" target="_blank" rel="noopener noreferrer">{{ reference.url }}</a></p>
      <section class="block">
        <h3 class="pn-label">Cited in</h3>
        <p v-if="!reference.cited_by.length" class="pn-faint hint">No span cites it.</p>
        <button v-for="s in known(reference.cited_by)" :key="s.spanId" type="button" class="link" @click="emit('span-link', s.spanId)">{{ label(s) }}</button>
      </section>
    </template>

    <template v-else-if="selection">
      <section v-if="described" class="block">
        <PBadge mono>Machine-generated</PBadge>
        <p class="body">{{ passageText }}</p>
        <p class="pn-faint hint">A model wrote this description from the image. It is not text from the source.</p>
      </section>
      <blockquote v-else-if="passageText" class="quote pn-own--source" data-peekable>{{ passageText }}</blockquote>
      <section class="block">
        <h3 class="pn-label">Spans</h3>
        <p v-if="!passageSpans.length" class="pn-faint hint">This text sits outside every parsed span.</p>
        <button v-for="s in passageSpans" :key="s.spanId" type="button" class="link" @click="emit('span-link', s.spanId)">{{ label(s) }}</button>
      </section>
    </template>

    <slot v-else name="empty">
      <PEmpty title="Nothing selected" icon="mark">Select text on the page, or pick an object or reference from the list.</PEmpty>
    </slot>
  </div>
</template>

<style scoped>
.inspector {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
  padding: var(--pn-space-4);
}

.top {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--pn-space-2);
}

h2 {
  font-size: var(--pn-text-md);
  font-weight: 600;
}

.where,
.hint {
  font-size: var(--pn-text-sm);
  overflow-wrap: anywhere;
}

.crop {
  display: block;
  max-width: 100%;
  background: var(--pn-page-ground);
  border: 1px solid var(--pn-border);
  border-radius: var(--pn-radius);
}

.caption {
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
}

.caps {
  font-variant-caps: small-caps;
  letter-spacing: 0.02em;
}

.quote {
  margin: 0;
  max-height: 13.5em;
  overflow-y: auto;
  font-family: var(--pn-font-source);
  font-size: var(--pn-text-read);
  line-height: 1.5;
  overflow-wrap: anywhere;
}

.body {
  font-family: var(--pn-font-read);
  font-size: var(--pn-text-md);
  line-height: var(--pn-read-lead);
  overflow-wrap: anywhere;
}

.body.mono {
  font-family: var(--pn-font-mono);
  font-size: var(--pn-text-sm);
}

.block {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: var(--pn-space-1);
}

.flags {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}

.link {
  min-height: 40px;
  padding: 0;
  border: 0;
  background: none;
  color: var(--pn-accent);
  font: 400 var(--pn-text-sm) var(--pn-font);
  text-align: left;
  cursor: pointer;
}

.link:hover {
  text-decoration: underline;
  text-underline-offset: 2px;
}
</style>
