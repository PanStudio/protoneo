<script setup lang="ts">
// How many panels review the submission. Above one, the engine runs an
// ensemble of varied panels one after another, so the cost grows with k.
const count = defineModel<number>({ required: true })
const CHOICES = [1, 2, 3, 4, 5, 6, 7, 8]
</script>

<template>
  <fieldset class="panels">
    <legend class="pn-label">Panels</legend>
    <div class="seg" role="radiogroup" aria-label="Number of panels">
      <label v-for="k in CHOICES" :key="k" :class="['opt', { on: count === k }]">
        <input v-model="count" type="radio" name="panels" :value="k" class="pn-sr-only" />{{ k }}
      </label>
    </div>
    <p v-if="count === 1" class="pn-muted note">One panel deliberates and writes the report.</p>
    <p v-else class="pn-muted note">
      An ensemble of {{ count }} varied panels runs one after another, so the review takes about {{ count }} times as long.
      Only the first panel writes a report; the ensemble shows where the panels agree and where they split.
    </p>
  </fieldset>
</template>

<style scoped>
.panels {
  border: 0;
  margin: 12px 0 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.seg {
  display: flex;
  flex-wrap: wrap;
}

.opt {
  display: grid;
  place-items: center;
  width: 44px;
  height: 44px;
  margin-right: -1px;
  border: 1px solid var(--pn-border-strong);
  background: var(--pn-surface);
  font: 500 var(--pn-text-md) var(--pn-font-mono);
  cursor: pointer;
}

.opt:hover {
  background: var(--pn-surface-muted);
}

.opt.on {
  background: var(--pn-text);
  border-color: var(--pn-text);
  color: var(--pn-on-strong);
}

.opt:focus-within {
  outline: 2px solid var(--pn-accent);
  outline-offset: 2px;
  z-index: 1;
}

.note {
  font-size: var(--pn-text-sm);
  max-width: var(--pn-reading-measure);
}
</style>
