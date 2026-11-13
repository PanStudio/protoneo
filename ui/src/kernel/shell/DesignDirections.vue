<script setup lang="ts">
// Brand round 3 (spec 09 section 8): the two directions proposed for the look,
// each rendered through the real kit on its own scoped tokens, in both themes.
// The pick is recorded here and in the spec; the other stays as the record.
import '@fontsource-variable/literata/opsz.css'
import '@fontsource-variable/literata/opsz-italic.css'
import '@fontsource-variable/schibsted-grotesk/wght.css'
import '@fontsource-variable/martian-mono/wdth.css'
import '@fontsource-variable/ibm-plex-sans/wght.css'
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
  <section class="directions" aria-labelledby="dir-head">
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
        <div v-for="s in SCHEMES" :key="s" :class="['pane', s]">
          <div class="chrome">
            <span class="brand"><ProtoNeoMark /><span>Proto<b>Neo</b></span></span>
            <span class="drive">
              <span class="chip waiting"><b>3</b> waiting on you</span>
              <span class="chip machines"><span class="pn-sign pn-sign--pencil" />2 at work</span>
            </span>
          </div>
          <div class="body">
            <nav class="nav" aria-hidden="true">
              <span v-for="n in NAV" :key="n" :class="{ on: n === 'Papers' }">{{ n }}</span>
            </nav>
            <div class="sheet">
              <p class="kicker">Papers · 12 in review</p>
              <h4 class="title">What waits on you</h4>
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

<style scoped>
.directions {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-6);
}

.intro p {
  margin-top: var(--pn-space-2);
  max-width: var(--pn-measure);
  color: var(--pn-text-muted);
}

.dir {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-5);
  padding-top: var(--pn-space-5);
  border-top: 2px solid var(--pn-text);
}

.dir-head {
  display: grid;
  grid-template-columns: auto 1fr;
  gap: var(--pn-space-5);
  align-items: start;
}

.letter {
  font: 600 72px / 0.8 var(--pn-font-display);
  font-optical-sizing: auto;
  color: var(--pn-ink);
}

.name {
  font: 600 var(--pn-text-2xl) / 1.05 var(--pn-font-display);
  letter-spacing: -0.02em;
}

.story {
  margin-top: var(--pn-space-2);
  max-width: 72ch;
  color: var(--pn-text-muted);
  font-size: var(--pn-text-md);
}

.panes {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 460px), 1fr));
  gap: var(--pn-space-4);
}

.pane {
  position: relative;
  overflow: hidden;
  border-radius: 10px;
  background: var(--pn-desk);
  color: var(--pn-text);
  box-shadow: 0 0 0 1px var(--pn-shade-edge);
}

.pane.light {
  color-scheme: light;
}

.pane.dark {
  color-scheme: dark;
}

.chrome {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--pn-space-3);
  padding: 10px 14px;
  background: var(--dir-chrome);
  color: var(--dir-chrome-text);
}

.brand {
  display: flex;
  align-items: center;
  gap: 8px;
  --pn-mark-size: 20px;
  font: 500 15px / 1 var(--pn-font-display);
}

.brand b {
  font-weight: 650;
  color: var(--pn-ink);
}

.pn-dir--b .brand b {
  color: oklch(0.86 0.06 232);
}

.drive {
  display: flex;
  gap: 6px;
}

.chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 28px;
  padding: 0 10px;
  border-radius: 6px;
  font-size: 12.5px;
  white-space: nowrap;
}

.chip.waiting {
  background: var(--pn-ink);
  color: var(--pn-on-ink);
  font-weight: 550;
}

.chip.waiting b {
  font: 600 17px / 1 var(--pn-font-display);
  font-variant-numeric: lining-nums;
}

.chip.machines {
  box-shadow: inset 0 0 0 1px color-mix(in oklab, currentColor 35%, transparent);
}

.body {
  display: grid;
  grid-template-columns: 92px 1fr;
}

.nav {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 14px 0 14px 12px;
  font-size: 13px;
  color: var(--pn-text-muted);
}

.nav span {
  padding: 5px 8px;
  border-radius: 6px 0 0 6px;
}

.nav .on {
  background: var(--pn-bg);
  color: var(--pn-text);
  font-weight: 600;
  box-shadow: inset 3px 0 0 var(--pn-ink);
}

.pn-dir--b .nav {
  background: var(--dir-chrome);
  color: var(--dir-chrome-text);
}

.sheet {
  display: flex;
  flex-direction: column;
  gap: 12px;
  min-width: 0;
  margin: 10px 10px 34px 0;
  padding: 18px 18px 20px;
  border-radius: 8px;
  background: var(--pn-bg);
  box-shadow: var(--pn-shadow-sheet);
}

.kicker {
  font: 500 11.5px / 1.2 var(--pn-font-mono);
  color: var(--pn-text-faint);
}

.title {
  margin-top: -6px;
  font: 600 30px / 1.05 var(--pn-font-display);
  font-optical-sizing: auto;
  letter-spacing: -0.02em;
}

.sheet :deep(.pn-decision) {
  padding: 12px 14px 12px 18px;
}

.sheet :deep(.pn-decision .title) {
  font-size: 17px;
}

.slip {
  padding-block: 10px;
  padding-right: 12px;
  font-size: 13.5px;
  color: var(--pn-text-muted);
}

.who {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 8px;
  margin-bottom: 4px;
  font-weight: 600;
  color: var(--pn-text);
}

.who span {
  font: 400 11px / 1.6 var(--pn-font-mono);
  color: var(--pn-text-faint);
}

.quote {
  margin: 0;
  padding-left: 12px;
  border-left: 1.5px solid var(--pn-own-source);
  font: italic 400 16px / 1.45 var(--pn-font-source);
}

.scheme {
  position: absolute;
  right: 14px;
  bottom: 9px;
  font: 400 11px / 1 var(--pn-font-mono);
  color: var(--pn-text-faint);
}

.foot {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1.6fr);
  gap: var(--pn-space-6);
  align-items: start;
}

.swatches {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: var(--pn-space-3);
  margin: 0;
  padding: 0;
  list-style: none;
  font-size: var(--pn-text-xs);
  color: var(--pn-text-muted);
}

.swatches li {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 4px 0;
}

.swatches li > span:last-child {
  grid-column: 1 / -1;
}

.chip-l,
.chip-d {
  height: 40px;
  box-shadow: inset 0 0 0 1px var(--pn-shade-edge);
}

.chip-l {
  color-scheme: light;
  border-radius: 4px 0 0 4px;
}

.chip-d {
  color-scheme: dark;
  border-radius: 0 4px 4px 0;
}

.faces {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-4);
  margin: 0;
}

.faces dt {
  font-size: var(--pn-text-xs);
  color: var(--pn-text-faint);
}

.faces dt span {
  color: var(--pn-text);
  font-weight: 600;
}

.faces dd {
  margin: 2px 0 0;
}

.faces .serif {
  font: 500 var(--pn-text-xl) / 1.15 var(--pn-font-display);
  font-optical-sizing: auto;
  letter-spacing: -0.015em;
  text-wrap: balance;
}

.faces .sans {
  font: 400 var(--pn-text-md) / 1.5 var(--pn-font);
}

.faces .mono {
  font: 400 var(--pn-text-xs) / 1.5 var(--pn-font-mono);
  color: var(--pn-text-muted);
}

.verdict {
  display: flex;
  gap: var(--pn-space-3);
  align-items: baseline;
  max-width: 88ch;
  padding: var(--pn-space-4) var(--pn-space-5);
  border-radius: var(--pn-radius-md);
  background: var(--pn-ink-ground);
  box-shadow: inset 4px 0 0 var(--pn-ink);
  color: var(--pn-text-muted);
}

.verdict b {
  color: var(--pn-text);
}

@media (max-width: 720px) {
  .foot {
    grid-template-columns: 1fr;
  }

  .body {
    grid-template-columns: 1fr;
  }

  .nav {
    display: none;
  }

  .sheet {
    margin: 10px 10px 34px;
  }

  .letter {
    font-size: 48px;
  }
}
</style>
