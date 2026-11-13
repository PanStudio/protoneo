<script setup lang="ts">
// Settings › Appearance: theme (System, Light, Dark) and display size
// (Compact, Default, Large) wired directly to --pn-scale via the theme store,
// plus a live sample of the three authorship inks.
import { useThemeStore, type DensityChoice, type SizeChoice, type ThemeChoice } from '../stores/theme'
import POwn from '../ui/POwn.vue'

const theme = useThemeStore()

const themes: { id: ThemeChoice; label: string; detail: string }[] = [
  { id: 'system', label: 'System', detail: 'Match this device preference.' },
  { id: 'light', label: 'Light', detail: 'Neutral light grounds with high-contrast ink.' },
  { id: 'dark', label: 'Dark', detail: 'True-black surfaces with hairline borders.' },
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
      <div class="pn-section-rule">
        <h2 id="theme-h">Theme</h2>
        <p class="pn-muted sub">Saved in this browser. PDF pages stay white in both themes so source marks remain legible.</p>
      </div>
      <div class="choices" role="radiogroup" aria-labelledby="theme-h">
        <label v-for="t in themes" :key="t.id" :class="['pn-choice', { 'is-selected': theme.choice === t.id }]">
          <input v-model="theme.choice" type="radio" name="pn-theme-choice" :value="t.id" />
          <span class="col">
            <b>{{ t.label }}</b>
            <span class="pn-muted detail">{{ t.detail }}</span>
          </span>
        </label>
      </div>
    </section>

    <section class="block" aria-labelledby="density-h">
      <div class="pn-section-rule">
        <h2 id="density-h">Density</h2>
        <p class="pn-muted sub">Adjusts spacing, table padding and control heights across lists and workspaces.</p>
      </div>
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
      <div class="pn-section-rule">
        <h2 id="size-h">Display size</h2>
        <p class="pn-muted sub">Scales interface type, spacing and controls across every screen.</p>
      </div>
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
      <div class="pn-section-rule">
        <h2 id="inks-h">Three inks sample</h2>
        <p class="pn-muted sub">Every block on screen shows whether its words came from the source, the panel or you.</p>
      </div>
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

h2 {
  font-size: var(--pn-text-lg);
}

.sub {
  margin-top: var(--pn-space-1);
  font-size: var(--pn-text-sm);
}

.choices {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: var(--pn-space-3);
}

.choices.two {
  grid-template-columns: repeat(2, minmax(0, 1fr));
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
  padding: var(--pn-space-4);
  border: 1px solid var(--pn-border);
  background: var(--pn-surface);
}

@media (max-width: 720px) {
  .choices {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
