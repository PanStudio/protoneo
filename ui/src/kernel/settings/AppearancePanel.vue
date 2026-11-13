<script setup lang="ts">
// Settings › Appearance: theme, density and type size, each wired straight to
// the theme store, each choice showing itself (a small desk in that theme, the
// same rows at that density). Last, the three materials as they look now.
import { watch } from 'vue'
import { useThemeStore, type DensityChoice, type SizeChoice, type ThemeChoice } from '../stores/theme'
import { useToastsStore } from '../stores/toasts'
import SettingsGroup from './SettingsGroup.vue'
import SettingsHead from './SettingsHead.vue'

const theme = useThemeStore()

const themes: { id: ThemeChoice; label: string; detail: string }[] = [
  { id: 'system', label: 'System', detail: 'Follows this device, light by day and dark by night.' },
  { id: 'light', label: 'Light', detail: 'Warm sheet on a stone desk, dark ink.' },
  { id: 'dark', label: 'Dark', detail: 'Lamp-lit charcoal with warm ink, never pure black.' },
]

const densities: { id: DensityChoice; label: string; who: string; detail: string }[] = [
  { id: 'comfortable', label: 'Roomy', who: 'For newcomers, and the default', detail: 'More air between rows and larger targets, so the desk is easy to read while you learn it.' },
  { id: 'compact', label: 'Dense', who: 'For experts', detail: 'Tighter rows and shorter controls, so a long list fits on one screen.' },
]

const sizes: { id: SizeChoice; label: string; scale: string; detail: string }[] = [
  { id: 'compact', label: 'Small', scale: '90%', detail: 'Smaller type and controls; the smallest text stays at 13 px.' },
  { id: 'default', label: 'Default', scale: '100%', detail: 'The size the desk is drawn for.' },
  { id: 'large', label: 'Large', scale: '115%', detail: 'Larger type and targets, for a far screen or tired eyes.' },
]

// Each change is kept at once; one toast says so and can take it back.
const toasts = useToastsStore()
let undoing = false
function confirm<T extends string>(read: () => T, write: (v: T) => void, words: (v: T) => string): void {
  watch(read, (now, before) => {
    if (undoing) {
      undoing = false
      return
    }
    toasts.push(`${words(now)}, saved in this browser`, 'ok', {
      key: 'appearance',
      action: {
        label: 'Undo',
        run: () => {
          undoing = true
          write(before)
        },
      },
    })
  })
}
confirm(() => theme.choice, (v) => (theme.choice = v), (v) => (v === 'system' ? 'Theme follows this device' : `${themes.find((t) => t.id === v)?.label} theme`))
confirm(() => theme.density, (v) => (theme.density = v), (v) => `${densities.find((d) => d.id === v)?.label} rows`)
confirm(() => theme.size, (v) => (theme.size = v), (v) => `${sizes.find((z) => z.id === v)?.label} type`)

const sample = [
  ['Sampling at the edge', 'Ready'],
  ['Cache warmup study', 'Reading'],
  ['Latency notes', 'Ready'],
]
</script>

<template>
  <section class="set-panel" aria-labelledby="set-appearance-h">
    <SettingsHead section="appearance">
      <template #meta><span>Saved in this browser only. Changes apply at once.</span></template>
    </SettingsHead>

    <SettingsGroup title="Theme" lede="PDF pages stay light in both themes so marks on the source stay legible; dark dims them a little.">
      <div class="choices" role="radiogroup" aria-label="Theme">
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
    </SettingsGroup>

    <SettingsGroup title="Density" lede="How much fits on a screen. Start roomy; switch to dense once the desk is familiar.">
      <div class="choices two" role="radiogroup" aria-label="Density">
        <label v-for="d in densities" :key="d.id" :class="['pn-choice', 'dense-choice', { 'is-selected': theme.density === d.id }]">
          <ul :class="['mini', `is-${d.id}`]" aria-hidden="true">
            <li v-for="[t, st] in sample" :key="t"><span>{{ t }}</span><span>{{ st }}</span></li>
          </ul>
          <span class="pick">
            <input v-model="theme.density" type="radio" name="pn-density-choice" :value="d.id" />
            <span class="col">
              <span class="line"><b>{{ d.label }}</b><span class="pn-faint detail">{{ d.who }}</span></span>
              <span class="pn-muted detail">{{ d.detail }}</span>
            </span>
          </span>
        </label>
      </div>
    </SettingsGroup>

    <SettingsGroup title="Type size" lede="Scales type, spacing and controls on every screen.">
      <div class="choices" role="radiogroup" aria-label="Type size">
        <label v-for="s in sizes" :key="s.id" :class="['pn-choice', { 'is-selected': theme.size === s.id }]">
          <input v-model="theme.size" type="radio" name="pn-size-choice" :value="s.id" />
          <span class="col">
            <span class="line"><b>{{ s.label }}</b><span class="pn-mono pn-faint">{{ s.scale }}</span></span>
            <span class="pn-muted detail">{{ s.detail }}</span>
          </span>
        </label>
      </div>
    </SettingsGroup>

    <SettingsGroup title="The three materials" lede="Every block on the desk says where its words came from. This is how each looks with your choices.">
      <div class="materials">
        <blockquote class="mat pn-paper">
          <span class="mat-label"><span class="pn-sign pn-sign--paper" aria-hidden="true" />Paper: the source</span>
          Sampling interval, rather than acquisition latency, decides whether short bursts are seen.
        </blockquote>
        <div class="mat pn-pencil">
          <span class="mat-label"><span class="pn-sign pn-sign--pencil" aria-hidden="true" />Pencil: a machine’s draft</span>
          The seats agree on the latency bound and split on whether a static cache explains the gain.
        </div>
        <div class="mat pn-yours">
          <span class="mat-label"><span class="pn-sign pn-sign--ink" aria-hidden="true" />Ink: yours</span>
          You kept the bound and asked for the cache question to be checked again.
        </div>
      </div>
    </SettingsGroup>
  </section>
</template>

<style scoped>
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

/* A density shows itself: the same three rows at that density's spacing. */
.dense-choice {
  flex-direction: column;
  align-items: stretch;
  gap: var(--pn-space-3);
}

.mini {
  --row: 11px;
  --fs: 12.5px;
  display: flex;
  flex-direction: column;
  margin: 0;
  padding: 2px 12px;
  border-radius: var(--pn-radius);
  background: var(--pn-bg);
  box-shadow: 0 0 0 1px var(--pn-border);
  list-style: none;
  pointer-events: none;
}

.mini.is-compact {
  --row: 5px;
  --fs: 11.5px;
}

.mini li {
  display: flex;
  justify-content: space-between;
  gap: 8px;
  padding: var(--row) 0;
  border-bottom: 1px solid var(--pn-border);
  font-size: var(--fs);
}

.mini li:last-child {
  border-bottom: 0;
}

.mini span:last-child {
  color: var(--pn-text-faint);
}

.materials {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: var(--pn-space-4);
}

.mat {
  margin: 0;
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
  padding: var(--pn-space-4);
  font-size: var(--pn-text-sm);
}

.mat.pn-paper {
  border-radius: var(--pn-radius-md);
  font-size: var(--pn-text-md);
  line-height: 1.5;
}

.mat-label {
  display: flex;
  align-items: center;
  gap: var(--pn-space-2);
  font-family: var(--pn-font);
  font-size: var(--pn-text-xs);
  font-weight: 550;
  color: var(--pn-text-muted);
}

@container shell-main (max-width: 720px) {
  .materials {
    grid-template-columns: minmax(0, 1fr);
  }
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
