<script setup lang="ts">
// The layer switches. Rows stop the click so the menu stays open while several
// layers are toggled; the owner of `layers` applies each toggle.
import PIcon from '../ui/PIcon.vue'
import PMenu from '../ui/PMenu.vue'
import type { SourceLayer } from './layers'

defineProps<{ layers: readonly SourceLayer[] }>()
const emit = defineEmits<{ 'toggle-layer': [id: string] }>()
</script>

<template>
  <PMenu label="Layers" align="right">
    <button
      v-for="layer in layers"
      :key="layer.id"
      type="button"
      role="menuitemcheckbox"
      :aria-checked="layer.on"
      :data-layer="layer.id"
      @click.stop="emit('toggle-layer', layer.id)"
    >
      <span class="box" :class="{ on: layer.on }"><PIcon v-if="layer.on" name="check" :size="14" /></span>
      {{ layer.label }}
      <span class="hint">{{ layer.count }}</span>
    </button>
  </PMenu>
</template>

<style scoped>
.box {
  display: grid;
  place-items: center;
  flex: none;
  width: 18px;
  height: 18px;
  border: 1px solid var(--pn-border-strong);
}

.box.on {
  background: var(--pn-text);
  border-color: var(--pn-text);
  color: var(--pn-on-strong);
}
</style>
