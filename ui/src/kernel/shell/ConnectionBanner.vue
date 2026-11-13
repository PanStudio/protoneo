<script setup lang="ts">
// The slip pinned under the drive bar while the ProtoNeo server does not
// answer (spec 09, out of touch). It says since when, counts to the next ask,
// and offers to ask now. When the server answers again, it reads the frame's
// shared state again and says so once.
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { clockTime } from '../run/display'
import { useAppsStore } from '../stores/apps'
import { useConnectionStore, useOnReconnect } from '../stores/connection'
import { useSystemStore } from '../stores/system'
import { useToastsStore } from '../stores/toasts'
import { useWaitingStore } from '../stores/waiting'
import PButton from '../ui/PButton.vue'
import PIcon from '../ui/PIcon.vue'

const connection = useConnectionStore()
const apps = useAppsStore()
const system = useSystemStore()
const waiting = useWaitingStore()
const toasts = useToastsStore()

const now = ref(Date.now())
let clock: ReturnType<typeof setInterval> | null = null
watch(
  () => connection.lost,
  (lost) => {
    if (clock) clearInterval(clock)
    clock = lost ? setInterval(() => (now.value = Date.now()), 1000) : null
    now.value = Date.now()
  },
  { immediate: true },
)
onBeforeUnmount(() => clock && clearInterval(clock))

const since = computed(() => (connection.lostAt ? clockTime(new Date(connection.lostAt).toISOString()) : ''))
const left = computed(() => (connection.nextTry ? Math.max(1, Math.ceil((connection.nextTry - now.value) / 1000)) : 0))

useOnReconnect(async () => {
  await Promise.all([
    apps.status === 'error' ? apps.load() : null,
    system.status === 'error' ? system.load() : system.summaryStatus === 'error' ? system.loadSummary() : null,
  ])
  void waiting.load(true)
  toasts.push('The server answers again.', 'ok', { actor: 'machine' })
})
</script>

<template>
  <Transition name="slip">
    <div v-if="connection.lost" class="wire" role="status">
      <span class="cut" aria-hidden="true"><PIcon name="server" :size="16" /></span>
      <p class="say">
        <strong>Out of touch with the server.</strong>{{ ' ' }}
        <template v-if="connection.heard">What shows is as of <time class="at">{{ since }}</time>, and what you type stays on the page.</template>
        <template v-else>Nothing could be read from it since this page opened.</template>
      </p>
      <span class="next" aria-hidden="true">{{ connection.trying ? 'Asking now' : `Asking again in ${left} s` }}</span>
      <PButton size="sm" variant="ghost" icon="refresh" :loading="connection.trying" @click="connection.retry()">Try now</PButton>
    </div>
  </Transition>
</template>

<style scoped>
/* A slip pinned across the top of the sheet: the wire to the server, cut. */
.wire {
  position: sticky;
  z-index: 25;
  top: var(--pn-drive-h);
  display: flex;
  align-items: center;
  gap: var(--pn-space-3);
  margin: 0 0 var(--pn-space-2);
  padding: var(--pn-space-2) var(--pn-space-2) var(--pn-space-2) var(--pn-space-4);
  border-radius: var(--pn-radius-md);
  background:
    linear-gradient(90deg, var(--pn-warn) 0 3px, transparent 3px),
    var(--pn-warn-soft);
  box-shadow: inset 0 0 0 1px color-mix(in oklab, var(--pn-warn) 28%, transparent);
  color: var(--pn-text);
  font-size: var(--pn-text-sm);
}

.cut {
  position: relative;
  display: grid;
  place-items: center;
  flex: none;
  color: var(--pn-warn);
}

/* The cut: a short stroke through the server, as a pen would strike it. */
.cut::after {
  content: '';
  position: absolute;
  width: 20px;
  height: 1.5px;
  background: currentcolor;
  transform: rotate(-38deg);
  box-shadow: 0 0 0 1.5px var(--pn-warn-soft);
}

.say {
  flex: 1;
  min-width: 0;
  margin: 0;
  line-height: 1.45;
}

.say strong {
  font-weight: 600;
}

.at,
.next {
  font: 400 12px / 1 var(--pn-font-mono);
  font-variant-numeric: tabular-nums;
}

.next {
  flex: none;
  color: var(--pn-text-muted);
}

.slip-enter-active,
.slip-leave-active {
  transition:
    opacity var(--pn-dur-2) var(--pn-ease-out),
    transform var(--pn-dur-2) var(--pn-ease-out);
}

.slip-enter-from,
.slip-leave-to {
  opacity: 0;
  transform: translateY(-6px);
}

@media (max-width: 560px) {
  .wire {
    flex-wrap: wrap;
  }

  .say {
    flex-basis: calc(100% - 32px);
  }

  .next {
    margin-left: 32px;
    margin-right: auto;
  }
}

@media (prefers-reduced-motion: reduce) {
  .slip-enter-active,
  .slip-leave-active {
    transition: none;
  }
}
</style>
