// The on and off state of a desk's layers, remembered per browser. The state
// before a panel speaks and the state after are kept apart, so a choice made at
// intake does not switch the panel's marks off later.
import { computed, ref, toValue, watch, type MaybeRefOrGetter } from 'vue'
import { rememberedLayers, saveLayers, type SourceLayer, type SpanMark } from '../../../kernel/source/layers'
import { buildLayers } from './layers'

const KEY = 'protoneo.review.layers'

export function useDeskLayers(ids: readonly string[], marks: MaybeRefOrGetter<readonly SpanMark[]>, panelSpoken: MaybeRefOrGetter<boolean>) {
  const storageKey = computed(() => `${KEY}.${toValue(panelSpoken) ? 'panel' : 'intake'}`)
  const defaults = () => buildLayers(ids, toValue(marks), toValue(panelSpoken))
  const state = ref<Record<string, boolean>>({})

  watch(
    storageKey,
    (key) => {
      state.value = Object.fromEntries(rememberedLayers(key, defaults()).map((l) => [l.id, l.on]))
    },
    { immediate: true },
  )

  const layers = computed<SourceLayer[]>(() => defaults().map((l) => ({ ...l, on: state.value[l.id] ?? l.on })))

  function toggle(id: string): void {
    state.value = { ...state.value, [id]: !state.value[id] }
    saveLayers(storageKey.value, layers.value)
  }

  return { layers, toggle }
}
