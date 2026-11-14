<script setup lang="ts">
import { onMounted } from 'vue'
import PButton from '../ui/PButton.vue'
import PIcon from '../ui/PIcon.vue'
import { forceStates } from './forceStates'

/* A proof sheet of the kit: each control held in every state it can take, on
   the live rules, in light and dark. The board is inert, so nothing on it
   takes a real pointer or the keyboard and muddies the held state. */
type Held = { say: string; force?: string; disabled?: boolean; loading?: boolean; invalid?: boolean; on?: boolean }

const SCHEMES = ['light', 'dark'] as const

const BUTTONS = [
  { variant: 'primary', name: 'Ink', label: 'Sign it', icon: 'check' },
  { variant: 'secondary', name: 'Button', label: 'Open' },
  { variant: 'ghost', name: 'Quiet', label: 'Details', icon: 'info' },
  { variant: 'danger', name: 'Danger', label: 'Delete' },
] as const

const PRESS: Held[] = [
  { say: 'Rest' },
  { say: 'Hover', force: 'hover' },
  { say: 'Focus', force: 'focus-visible' },
  { say: 'Pressed', force: 'hover active' },
  { say: 'Disabled', disabled: true },
  { say: 'Loading', loading: true },
]

const FIELD: Held[] = [
  { say: 'Rest' },
  { say: 'Hover', force: 'hover' },
  { say: 'Focus', force: 'focus focus-visible' },
  { say: 'Invalid', invalid: true },
  { say: 'Disabled', disabled: true },
]

const SWITCH: Held[] = [
  { say: 'Off' },
  { say: 'On', on: true },
  { say: 'Focus', on: true, force: 'focus focus-visible' },
  { say: 'Disabled', disabled: true },
]

const CHOICE: Held[] = [
  { say: 'Rest' },
  { say: 'Hover', force: 'hover' },
  { say: 'Chosen', on: true },
  { say: 'Focus', on: true, force: 'focus-within' },
]

const ROW: Held[] = [{ say: 'Rest' }, { say: 'Hover', force: 'hover' }, { say: 'Focus', force: 'focus-within' }]

const held = (h: Held) => (h.force ?? '').split(' ').filter(Boolean).map((f) => `pn-force-${f}`)
// A row or choice is focused through the link or radio inside it.
const cover = (h: Held) => (h.force === 'focus-within' ? ['pn-force-focus-visible'] : [])

onMounted(() => forceStates())
</script>

<template>
  <section class="pn-states band" aria-labelledby="states-head">
    <header class="intro">
      <h2 id="states-head" class="pn-eyebrow">The kit, every state held still</h2>
      <p>
        Each control below is the live part with its state forced on the real rules. Hover steps the ground one level; focus is a
        ring of ink; pressed goes down into the stock; disabled stays legible.
      </p>
    </header>

    <div class="panes">
      <div v-for="s in SCHEMES" :key="s" :class="['pane', s]">
        <p class="scheme">{{ s }}</p>
        <div class="sheet" inert>
          <div v-for="b in BUTTONS" :key="b.variant" class="part">
            <p class="name">{{ b.name }}</p>
            <ul class="cells press">
              <li v-for="h in PRESS" :key="h.say">
                <PButton :class="held(h)" :variant="b.variant" :icon="'icon' in b ? b.icon : undefined" :disabled="h.disabled" :loading="h.loading">{{ b.label }}</PButton>
                <span class="stamp">{{ h.say }}</span>
              </li>
            </ul>
          </div>

          <div class="part">
            <p class="name">Text field</p>
            <ul class="cells">
              <li v-for="h in FIELD" :key="h.say" class="wide">
                <input :class="['pn-input', held(h)]" :value="h.say === 'Rest' ? '' : 'Overhead below 2%'" placeholder="Name the claim" :disabled="h.disabled" :aria-invalid="h.invalid || undefined" aria-label="Sample field" />
                <span class="stamp">{{ h.say }}</span>
              </li>
            </ul>
          </div>

          <div class="part">
            <p class="name">Pick</p>
            <ul class="cells">
              <li v-for="h in FIELD.slice(0, 3)" :key="h.say" class="wide">
                <select :class="['pn-input', held(h)]" aria-label="Sample pick"><option>Strong accept</option></select>
                <span class="stamp">{{ h.say }}</span>
              </li>
              <li>
                <div class="pn-seg seg">
                  <label class="on"><input type="radio" :name="`seg-${s}`" checked />Paper</label>
                  <label><input class="pn-force-focus-visible" type="radio" :name="`seg-${s}`" />Note</label>
                </div>
                <span class="stamp">Chosen · focus</span>
              </li>
            </ul>
          </div>

          <div class="part">
            <p class="name">Switch</p>
            <ul class="cells">
              <li v-for="h in SWITCH" :key="h.say">
                <input :class="['pn-switch', held(h)]" type="checkbox" :checked="h.on" :disabled="h.disabled" aria-label="Sample switch" />
                <span class="stamp">{{ h.say }}</span>
              </li>
            </ul>
          </div>

          <div class="part">
            <p class="name">Choice</p>
            <ul class="cells">
              <li v-for="h in CHOICE" :key="h.say" class="wide">
                <label :class="['pn-choice', held(h), { 'is-selected': h.on }]">
                  <input :class="cover(h)" type="radio" :checked="h.on" />
                  <b>From a review</b>
                </label>
                <span class="stamp">{{ h.say }}</span>
              </li>
            </ul>
          </div>

          <div class="part">
            <p class="name">Open row</p>
            <ul class="cells rows">
              <li v-for="h in ROW" :key="h.say">
                <div :class="['pn-open-row', 'orow', held(h)]">
                  <span class="pn-sign pn-sign--ink" aria-hidden="true" />
                  <a :class="['pn-cover', 'pn-source-title', 'title', cover(h)]" href="#states-head">Attention under a fixed budget</a>
                  <PIcon class="pn-chev" name="right" :size="16" />
                  <span class="when">2 h ago</span>
                </div>
                <span class="stamp">{{ h.say }}</span>
              </li>
            </ul>
          </div>
        </div>
      </div>
    </div>
  </section>
</template>

<style scoped>
.intro {
  display: grid;
  gap: var(--pn-space-2);
  max-width: 68ch;
}

.intro p {
  color: var(--pn-text-muted);
}

.panes {
  display: grid;
  gap: var(--pn-space-4);
}

.pane {
  position: relative;
  padding: var(--pn-space-5) var(--pn-space-6) var(--pn-space-4);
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

.scheme {
  position: absolute;
  top: var(--pn-space-3);
  right: var(--pn-space-4);
  color: var(--pn-text-faint);
  font: 500 var(--pn-text-xs) / 1 var(--pn-font-mono);
  text-transform: uppercase;
  letter-spacing: 0.08em;
}

.part {
  display: grid;
  grid-template-columns: 7.5rem 1fr;
  gap: var(--pn-space-4);
  align-items: start;
  padding-block: var(--pn-space-4);
  border-top: 1px solid var(--pn-border);
}

.part:first-child {
  border-top: 0;
}

.name {
  padding-top: 7px;
  font-weight: 600;
  font-size: var(--pn-text-sm);
}

.cells {
  display: flex;
  flex-wrap: wrap;
  gap: var(--pn-space-4) var(--pn-space-5);
  margin: 0;
  padding: 0;
  list-style: none;
}

.cells > li {
  display: grid;
  justify-items: start;
  align-content: start;
  gap: var(--pn-space-2);
}

/* Buttons sit on a shared grid, so a state lines up down the four kinds. */
.press {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(6.5rem, 1fr));
}

.cells > li.wide {
  width: 13rem;
}

.stamp {
  color: var(--pn-text-faint);
  font: 500 var(--pn-text-xs) / 1 var(--pn-font-mono);
  letter-spacing: 0.02em;
}

.seg {
  width: 12rem;
}

.rows {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(min(17rem, 100%), 1fr));
  column-gap: var(--pn-space-6);
}

.rows > li {
  justify-items: stretch;
}

.orow {
  display: flex;
  align-items: center;
  gap: var(--pn-space-3);
  min-width: 0;
  padding-block: var(--pn-row-y, 12px);
}

.title {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--pn-text);
  text-decoration: none;
}

.when {
  margin-left: auto;
  color: var(--pn-text-faint);
  font-size: var(--pn-text-xs);
  white-space: nowrap;
}

@media (max-width: 640px) {
  .pane {
    padding-inline: var(--pn-space-4);
  }

  .part {
    grid-template-columns: 1fr;
    gap: var(--pn-space-3);
  }

  .name {
    padding-top: 0;
  }
}
</style>
