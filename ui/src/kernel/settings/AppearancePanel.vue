<script setup lang="ts">
// Settings › Appearance: theme (System, Light, Dark) and display size
// (Compact, Default, Large) wired directly to --pn-scale via the theme store,
// plus a live sample of the three authorship inks.
import { useThemeStore, type DensityChoice, type SizeChoice, type ThemeChoice } from '../stores/theme'
import POwn from '../ui/POwn.vue'

const theme = useThemeStore()

const themes: { id: ThemeChoice; label: string; detail: string }[] = [
  { id: 'system', label: 'System', detail: 'Match this device preference.' },
  { id: 'light', label: 'Light', detail: 'Warm paper on a stone desk, dark ink.' },
  { id: 'dark', label: 'Dark', detail: 'Lamp-lit charcoal with warm ink, never pure black.' },
]

const densities: { id: DensityChoice; label: string; detail: string }[] = [
  { id: 'comfortable', label: 'Comfortable', detail: 'Generous spacing for long reading and review sessions.' },
  { id: 'compact', label: 'Compact', detail: 'Tighter row padding and control height for high-density queues.' },
]

const sizes: { id: SizeChoice; label: string; scale: string; detail: string }[] = [
  { id: 'compact', label: 'Compact', scale: '90%', detail: 'Denser controls and headings; smallest text stays at 13 px.' },
  { id: 'default', label: 'Default', scale: '100%', detail: 'Balanced reading and workspace density.' },
  { id: 'large', label: 'Large', scale: '115%', detail: 'Larger type and hit targets for wide panels.' },
]
</script>

<template>
  <div class="appearance">
    <section class="block" aria-labelledby="theme-h">
      <div class="pn-section-head"><div class="stack">
        <h2 id="theme-h">Theme</h2>
        <p>Saved in this browser. PDF pages stay light in both themes so source marks remain legible; dark dims them slightly.</p>
      </div></div>
      <div class="choices" role="radiogroup" aria-labelledby="theme-h">
        <label v-for="t in themes" :key="t.id" :class="['pn-choice', 'themed', { 'is-selected': theme.choice === t.id }]">
          <span class="swatch" aria-hidden="true">
            <span v-for="half in t.id === 'system' ? ['light', 'dark'] : [t.id]" :key="half" :class="['half', `is-${half}`]">
              <i class="sw-nav" /><i class="sw-sheet"><i class="sw-title" /><i class="sw-line" /><i class="sw-line short" /><i class="sw-btn" /></i>
            </span>
          </span>
          <span class="pick">
            <input v-model="theme.choice" type="radio" name="pn-theme-choice" :value="t.id" />
            <span class="col">
              <b>{{ t.label }}</b>
              <span class="pn-muted detail">{{ t.detail }}</span>
            </span>
          </span>
        </label>
      </div>
    </section>

    <section class="block" aria-labelledby="density-h">
      <div class="pn-section-head"><div class="stack">
        <h2 id="density-h">Density</h2>
        <p>Adjusts spacing, table padding and control heights across lists and workspaces.</p>
      </div></div>
      <div class="choices two" role="radiogroup" aria-labelledby="density-h">
        <label v-for="d in densities" :key="d.id" :class="['pn-choice', { 'is-selected': theme.density === d.id }]">
          <input v-model="theme.density" type="radio" name="pn-density-choice" :value="d.id" />
          <span class="col">
            <b>{{ d.label }}</b>
            <span class="pn-muted detail">{{ d.detail }}</span>
          </span>
        </label>
      </div>
    </section>

    <section class="block" aria-labelledby="size-h">
      <div class="pn-section-head"><div class="stack">
        <h2 id="size-h">Display size</h2>
        <p>Scales interface type, spacing and controls across every screen.</p>
      </div></div>
      <div class="choices" role="radiogroup" aria-labelledby="size-h">
        <label v-for="s in sizes" :key="s.id" :class="['pn-choice', { 'is-selected': theme.size === s.id }]">
          <input v-model="theme.size" type="radio" name="pn-size-choice" :value="s.id" />
          <span class="col">
            <span class="line"><b>{{ s.label }}</b><span class="pn-mono pn-faint">{{ s.scale }}</span></span>
            <span class="pn-muted detail">{{ s.detail }}</span>
          </span>
        </label>
      </div>
    </section>

    <section class="block" aria-labelledby="inks-h">
      <div class="pn-section-head"><div class="stack">
        <h2 id="inks-h">Three inks sample</h2>
        <p>Every block on screen shows whether its words came from the source, the panel or you.</p>
      </div></div>
      <div class="samples">
        <POwn by="source" label="Source" meta="p. 4 · s:018">
          Sampling interval, rather than acquisition latency, determines whether short bursts are observed.
        </POwn>
        <POwn by="panel" label="Panel draft" meta="synthesizer">
          <p class="pn-prose">The panel agrees on the latency bound and splits on whether a static cache accounts for the gain.</p>
        </POwn>
        <POwn by="you" label="Yours · confirmed">
          <p class="pn-prose">You confirmed this section for export.</p>
        </POwn>
      </div>
    </section>
  </div>
</template>

<style scoped>
.appearance {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-6);
}

.block {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
}

.stack {
  flex-direction: column;
  align-items: flex-start !important;
  gap: 2px !important;
}

/* A theme choice shows itself: a small desk, sheet and ink in that theme's own colors. */
.themed {
  flex-direction: column;
  gap: var(--pn-space-3);
  padding: var(--pn-space-3);
}

.swatch {
  display: flex;
  width: 100%;
  height: 92px;
  border-radius: var(--pn-radius);
  overflow: hidden;
  box-shadow: 0 0 0 1px var(--pn-border);
}

.half {
  flex: 1;
  display: flex;
  gap: 6px;
  padding: 8px 8px 0 0;
  background: var(--pn-desk);
}

.half.is-light {
  color-scheme: light;
}

.half.is-dark {
  color-scheme: dark;
}

.sw-nav {
  width: 22%;
  margin: 2px 0 8px 8px;
  border-radius: 3px;
  background: linear-gradient(var(--pn-bg) 0 0) 0 0 / 100% 9px no-repeat,
    linear-gradient(var(--pn-border) 0 0) 0 16px / 70% 4px no-repeat,
    linear-gradient(var(--pn-border) 0 0) 0 25px / 55% 4px no-repeat;
}

.sw-sheet {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 5px;
  padding: 10px 10px 0;
  border-radius: 5px 5px 0 0;
  background: var(--pn-bg);
  box-shadow: 0 0 0 1px var(--pn-shade-edge);
}

.sw-title {
  width: 46%;
  height: 7px;
  border-radius: 2px;
  background: var(--pn-text);
}

.sw-line {
  height: 4px;
  border-radius: 2px;
  background: var(--pn-border-strong);
  opacity: 0.6;
}

.sw-line.short {
  width: 64%;
}

.sw-btn {
  width: 26%;
  height: 9px;
  margin-top: 3px;
  border-radius: 3px;
  background: var(--pn-text);
}

.pick {
  display: flex;
  gap: var(--pn-space-2);
  align-items: flex-start;
}

.choices {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: var(--pn-space-3);
}

.choices.two {
  grid-template-columns: repeat(2, minmax(0, 1fr));
}

@media (max-width: 600px) {
  .choices.two {
    grid-template-columns: minmax(0, 1fr);
  }
}

.col {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.line {
  display: flex;
  align-items: baseline;
  gap: var(--pn-space-2);
}

.detail {
  font-size: var(--pn-text-xs);
}

.samples {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-4);
  padding: var(--pn-space-5);
  border: 1px solid var(--pn-border);
  border-radius: var(--pn-radius-md);
  background: var(--pn-surface);
}

@media (max-width: 720px) {
  .choices {
    grid-template-columns: minmax(0, 1fr);
  }

  /* The swatch says what a theme looks like, so on a phone the three sit in a row with their names only. */
  .choices:has(> .themed) {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }

  .themed .detail {
    display: none;
  }
}
</style>
