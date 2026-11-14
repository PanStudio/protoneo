<script setup lang="ts">
// Settings › Models › Change seats (D-43): any model the gateway serves, or a
// subscription model, on any role, with thinking on or off. Saving writes the
// lineup file (the server keeps a dated .bak of the one it replaces); "Save and
// use" also makes it the lineup new reviews start on, without a restart.
// Reviews already running keep the lineup they started with.
import { computed, onMounted, ref, shallowRef } from 'vue'
import { ApiError } from '../api/problem'
import { useSettingsStore } from '../stores/settings'
import { useSystemStore } from '../stores/system'
import PButton from '../ui/PButton.vue'
import PSelect from '../ui/PSelect.vue'
import { roleLabel, type Lineup } from './adapters'
import { changedRoles, choiceOptions, draftOf, LINEUP_NAME, type ModelChoice, type RoleDraft } from './lineupEdit'

const props = defineProps<{ lineup: Lineup }>()
const emit = defineEmits<{ done: [] }>()
const settings = useSettingsStore()
const system = useSystemStore()

const models = shallowRef<ModelChoice[]>([])
const gatewayError = ref<string | null>(null)
const loading = ref(true)
const draft = ref<RoleDraft[]>(draftOf(props.lineup.roles))
const name = ref(props.lineup.name)
const busy = ref(false)
const problem = ref<string | null>(null)
const problems = shallowRef<string[]>([])

const options = computed(() => choiceOptions(models.value, draft.value.map((d) => d.route)))
const thinks = computed(() => new Set(models.value.filter((m) => m.thinking).map((m) => m.route)))
const changes = computed(() => changedRoles(props.lineup.roles, draft.value))
const count = computed(() => Object.keys(changes.value).length)
const renamed = computed(() => name.value.trim() !== props.lineup.name)
const nameOk = computed(() => LINEUP_NAME.test(name.value.trim()))
const canSave = computed(() => nameOk.value && (count.value > 0 || renamed.value) && !busy.value)

onMounted(async () => {
  try {
    const found = await settings.lineupChoices()
    models.value = found.models
    gatewayError.value = found.gateway_error ?? null
  } catch (cause) {
    if (!(cause instanceof ApiError)) throw cause
    gatewayError.value = cause.detail ?? cause.message
  } finally {
    loading.value = false
  }
})

async function submit(activate: boolean): Promise<void> {
  if (!canSave.value) return
  busy.value = true
  problem.value = null
  problems.value = []
  try {
    const target = name.value.trim()
    await settings.saveLineup(target, { roles: changes.value, base: props.lineup.name, activate })
    emit('done')
    if (activate) await system.load()
  } catch (cause) {
    if (!(cause instanceof ApiError)) throw cause
    problem.value = cause.detail ?? cause.message
    const errors = cause.problem.errors
    problems.value = Array.isArray(errors) ? errors.map(String) : []
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <form class="editor" aria-label="Change seats" @submit.prevent="submit(false)">
    <p v-if="loading" class="pn-muted">Asking the gateway which models it serves…</p>
    <p v-else-if="gatewayError" class="pn-pencil">The gateway did not list its models ({{ gatewayError }}). You can still pick subscription models.</p>

    <ul v-if="!loading" class="pn-rows roles">
      <li v-for="d in draft" :key="d.role" class="role">
        <span class="who">
          <b>{{ roleLabel(d.role) }}</b>
          <span class="pn-mono pn-faint">{{ d.role }}</span>
        </span>
        <PSelect v-model="d.route" class="pick" :options="options" :label="`Model for ${roleLabel(d.role)}`" />
        <label class="think">
          <input v-model="d.thinking" class="pn-switch" type="checkbox" />
          <span>Thinks first</span>
          <span v-if="d.thinking && !thinks.has(d.route)" class="pn-faint">(the gateway reports no reasoning mode)</span>
        </label>
      </li>
    </ul>

    <div class="save">
      <label class="name">
        <span>Save as</span>
        <input v-model="name" class="pn-input pn-mono" :aria-invalid="!nameOk" spellcheck="false" />
      </label>
      <span class="pn-muted pn-num">
        {{ count }} {{ count === 1 ? 'seat' : 'seats' }} changed<template v-if="renamed"> · a new lineup file</template>
      </span>
      <span class="actions">
        <PButton variant="ghost" type="button" @click="emit('done')">Cancel</PButton>
        <PButton type="submit" :disabled="!canSave">Save</PButton>
        <PButton variant="primary" type="button" :disabled="!canSave" :loading="busy" @click="submit(true)">Save and use</PButton>
      </span>
    </div>
    <p class="pn-faint fine">
      The file keeps a dated copy of what it replaces. Reviews already running keep the lineup they started with.
    </p>

    <div v-if="problem" class="err" role="alert">
      <p>{{ problem }}</p>
      <ul v-if="problems.length"><li v-for="p in problems" :key="p" class="pn-mono">{{ p }}</li></ul>
    </div>
  </form>
</template>

<style scoped>
.editor {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-4);
}

.role {
  display: grid;
  grid-template-columns: minmax(150px, 1fr) minmax(0, 1.6fr) minmax(0, 1fr);
  gap: var(--pn-space-2) var(--pn-space-4);
  align-items: center;
  padding: var(--pn-space-2) 0;
}

.who {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.who .pn-faint {
  font-size: var(--pn-text-xs);
}

.pick {
  min-width: 0;
}

.think {
  display: inline-flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--pn-space-2);
  font-size: var(--pn-text-sm);
}

.save {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--pn-space-3) var(--pn-space-4);
}

.name {
  display: inline-flex;
  align-items: center;
  gap: var(--pn-space-2);
  font-size: var(--pn-text-sm);
}

.name input {
  width: 16rem;
  max-width: 100%;
}

.actions {
  display: inline-flex;
  gap: var(--pn-space-2);
  margin-left: auto;
}

.fine {
  font-size: var(--pn-text-sm);
}

.err {
  color: var(--pn-danger);
}

.err ul {
  margin: 0;
  padding-left: var(--pn-space-5);
}

@container shell-main (max-width: 640px) {
  .role {
    grid-template-columns: 1fr;
  }

  .actions {
    margin-left: 0;
  }
}
</style>
