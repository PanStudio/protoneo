<script setup lang="ts">
// Brand round 3 (spec 09 section 8): the two directions proposed for the look,
// each rendered through the real kit on its own scoped tokens, in both themes.
// The pick is recorded here and in the spec; the other stays as the record.
import '@fontsource-variable/ibm-plex-sans/wght.css'
import '@fontsource-variable/newsreader/opsz.css'
import '@fontsource-variable/newsreader/opsz-italic.css'
import '@fontsource/ibm-plex-mono/latin-400.css'
import './directions.css'
import PButton from '../ui/PButton.vue'
import PDecision from '../ui/PDecision.vue'
import ProtoNeoMark from './ProtoNeoMark.vue'

interface Direction {
  key: 'a' | 'b'
  name: string
  story: string
  faces: { role: string; face: string; sample: string; cls: string }[]
  swatches: { name: string; token: string }[]
}

const DIRECTIONS: Direction[] = [
  {
    key: 'a',
    name: 'Indelible',
    story:
      'The copying pencil: it writes like graphite and, once wetted, turns to a violet ink that never erases. That is ProtoNeo’s one move, pencil becoming ink when you accept it, so the ink is that violet and the machines write in cool lead on a bone sheet.',
    faces: [
      { role: 'The paper and you', face: 'Literata', sample: 'Sparse attention holds its accuracy past 64k tokens', cls: 'serif' },
      { role: 'The interface and the machines', face: 'Schibsted Grotesk', sample: 'Three seats agree the ablation is missing a baseline.', cls: 'sans' },
      { role: 'What machines stamp', face: 'Martian Mono', sample: 'qwen3-8b · local · 55k tok · 2 min', cls: 'mono' },
    ],
    swatches: [
      { name: 'Ink', token: '--pn-ink' },
      { name: 'Ink, deep', token: '--pn-ink-deep' },
      { name: 'Lead', token: '--pn-graphite' },
      { name: 'Bone', token: '--pn-bg' },
      { name: 'Linen desk', token: '--pn-desk' },
      { name: 'Vermilion', token: '--pn-signal' },
    ],
  },
  {
    key: 'b',
    name: 'Iron gall',
    story:
      'The ink of record: a blue-black that darkens as it dries and outlasts the page it is on. A slate desk under a cream sheet, in both themes, so the paper always lies under a lamp; the machines write in warm graphite.',
    faces: [
      { role: 'The paper and you', face: 'Newsreader', sample: 'Sparse attention holds its accuracy past 64k tokens', cls: 'serif' },
      { role: 'The interface and the machines', face: 'IBM Plex Sans', sample: 'Three seats agree the ablation is missing a baseline.', cls: 'sans' },
      { role: 'What machines stamp', face: 'IBM Plex Mono', sample: 'qwen3-8b · local · 55k tok · 2 min', cls: 'mono' },
    ],
    swatches: [
      { name: 'Ink', token: '--pn-ink' },
      { name: 'Ink, deep', token: '--pn-ink-deep' },
      { name: 'Graphite', token: '--pn-graphite' },
      { name: 'Cream', token: '--pn-bg' },
      { name: 'Slate desk', token: '--pn-desk' },
      { name: 'Vermilion', token: '--pn-signal' },
    ],
  },
]

const SCHEMES = ['light', 'dark'] as const
const NAV = ['Home', 'Papers', 'Programs', 'Batches']
</script>

<template>
  <section class="pn-directions" aria-labelledby="dir-head">
    <header class="intro">
      <h2 id="dir-head" class="pn-eyebrow">Brand round 3 · two directions</h2>
      <p>
        Same vocabulary, two looks. Each board below is the real kit on that direction’s tokens and faces, in light and dark.
        Humans write in a serif, the paper and you; machines write in a grotesk and stamp in mono.
      </p>
    </header>

    <article v-for="d in DIRECTIONS" :key="d.key" :class="['dir', `pn-dir--${d.key}`]" :aria-label="`Direction ${d.key.toUpperCase()}: ${d.name}`">
      <header class="dir-head">
        <span class="letter" aria-hidden="true">{{ d.key.toUpperCase() }}</span>
        <div>
          <h3 class="name">{{ d.name }}</h3>
          <p class="story">{{ d.story }}</p>
        </div>
      </header>

      <div class="panes">
        <!-- Each pane is a picture of the direction, so it reads as one image and its
             mock buttons and headings stay out of the tab order and the outline. -->
        <div
          v-for="s in SCHEMES"
          :key="s"
          :class="['pane', s]"
          role="img"
          :aria-label="`${d.name} in the ${s} scheme: a Papers sheet with your move, a seat's pencilled note and a quoted passage`"
        >
          <div class="chrome" inert>
            <span class="brand"><ProtoNeoMark /><span>Proto<b>Neo</b></span></span>
            <span class="drive">
              <span class="chip waiting"><b>3</b> waiting on you</span>
              <span class="chip machines"><span class="pn-sign pn-sign--pencil" />2 at work</span>
            </span>
          </div>
          <div class="body" inert>
            <nav class="nav">
              <span v-for="n in NAV" :key="n" :class="{ on: n === 'Papers' }">{{ n }}</span>
            </nav>
            <div class="sheet">
              <p class="kicker">Papers · 12 in review</p>
              <h4 class="sheet-title">What waits on you</h4>
              <PDecision title="Confirm the three answers you agree with" step="Step 8 of 9">
                The panel drafted them; nothing is signed until you ink it.
                <template #primary><PButton variant="primary" icon="check">Ink the answers</PButton></template>
              </PDecision>
              <div class="pn-pencil slip">
                <p class="who">Methods seat <span>qwen3-8b · local · 2 min</span></p>
                <p>The ablation in table 3 drops the retrieval cache, so the gain may be the cache, not the attention.</p>
              </div>
              <blockquote class="quote">“Overhead stays below 2% on the 64-node partition.”</blockquote>
            </div>
          </div>
          <p class="scheme">{{ s }}</p>
        </div>
      </div>

      <div class="foot">
        <ul class="swatches" aria-label="Palette">
          <li v-for="w in d.swatches" :key="w.token">
            <span class="chip-l" :style="{ background: `var(${w.token})` }" />
            <span class="chip-d" :style="{ background: `var(${w.token})` }" />
            <span>{{ w.name }}</span>
          </li>
        </ul>
        <dl class="faces">
          <div v-for="f in d.faces" :key="f.role">
            <dt>{{ f.role }} · <span>{{ f.face }}</span></dt>
            <dd :class="f.cls">{{ f.sample }}</dd>
          </div>
        </dl>
      </div>
    </article>

    <p class="verdict">
      <span class="pn-sign pn-sign--ink" aria-hidden="true" />
      <span>
        <b>Picked: A, Indelible.</b> Its ink tells the product’s story in one colour: violet is what graphite becomes when it is
        committed, and no other review tool is that colour. Literata carries both a paper’s title and your note at any size;
        Martian Mono makes every machine stamp look like a machine’s. B is handsome but blue-black reads as “serious app”, and its
        dark desk makes the light theme heavy. The risk in A is “AI purple”: it stays deep, flat and inky, never a gradient or a glow.
      </span>
    </p>
  </section>
</template>
