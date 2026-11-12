<script setup lang="ts">
import { computed, onMounted } from 'vue'
import PButton from '../../kernel/ui/PButton.vue'
import PEmpty from '../../kernel/ui/PEmpty.vue'
import PSkeleton from '../../kernel/ui/PSkeleton.vue'
import { formatWhen } from '../../kernel/ui/status'
import { useWriteStore } from './store'

const write = useWriteStore()
const recent = computed(() => write.sessions.slice(0, 4))
onMounted(() => void write.loadSessions())
</script>

<template>
  <section class="panel" aria-labelledby="write-home-title">
    <div class="head"><h2 id="write-home-title">Write</h2><PButton icon="plus" :to="{ name: 'write-new' }">Start a session</PButton></div>
    <div class="sub"><h3>Recent sessions</h3><RouterLink :to="{ name: 'write-list' }">All sessions</RouterLink></div>
    <PEmpty v-if="write.error" title="Could not load sessions" tone="bad">{{ write.error }}<template #actions><PButton @click="write.loadSessions()">Reload sessions</PButton></template></PEmpty>
    <PSkeleton v-else-if="write.loading" :lines="3" />
    <PEmpty v-else-if="!recent.length" title="No Write sessions yet" icon="edit">Choose a text manuscript to start.</PEmpty>
    <ul v-else class="rows"><li v-for="s in recent" :key="s.session_id"><RouterLink :to="{ name: 'write-session', params: { sessionId: s.session_id } }"><strong>{{ s.active_file }}</strong><span>{{ s.origin_review_run_id ? 'Review handoff' : 'Author task' }}</span><small>{{ formatWhen(s.updated_at) }}</small></RouterLink></li></ul>
  </section>
</template>

<style scoped>
.panel { display: flex; flex-direction: column; gap: 24px; }
.head { display: flex; align-items: flex-end; flex-wrap: wrap; gap: 16px; }
.head > div { flex: 1; min-width: 220px; }
.head h2 { font-size: var(--pn-text-lg); flex: 1; }
.head p { margin-top: 5px; color: var(--pn-text-muted); }
.sub { display: flex; align-items: baseline; justify-content: space-between; gap: 10px; border-bottom: 2px solid var(--pn-text); padding-bottom: 8px; }
.sub h3 { font-size: var(--pn-text-sm); }
.sub a { font-size: var(--pn-text-sm); }
.rows { padding: 0; margin: 0; list-style: none; }
.rows a { display: grid; grid-template-columns: minmax(0, 1fr) auto auto; gap: 20px; padding: 18px 0; border-bottom: 1px solid var(--pn-border); color: var(--pn-text); }
.rows a:hover { background: var(--pn-surface-muted); text-decoration: none; }
.rows strong { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.rows span, .rows small { color: var(--pn-text-muted); font-size: var(--pn-text-sm); }
@media (max-width: 600px) { .rows a { grid-template-columns: minmax(0, 1fr) auto; } .rows small { display: none; } }
</style>
