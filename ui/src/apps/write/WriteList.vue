<script setup lang="ts">
import { computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import PBadge from '../../kernel/ui/PBadge.vue'
import PButton from '../../kernel/ui/PButton.vue'
import PEmpty from '../../kernel/ui/PEmpty.vue'
import PPage from '../../kernel/ui/PPage.vue'
import PSkeleton from '../../kernel/ui/PSkeleton.vue'
import { formatWhen } from '../../kernel/ui/status'
import { useWriteStore } from './store'

const write = useWriteStore()
const router = useRouter()
const recent = computed(() => write.sessions)
onMounted(() => void write.loadSessions())
</script>

<template>
  <PPage title="Write">
    <template #meta><span v-if="recent.length">{{ recent.length }} sessions</span></template>
    <template #actions><PButton variant="primary" icon="plus" :to="{ name: 'write-new' }">New session</PButton></template>

    <div class="intro"><div class="marker" aria-hidden="true">W</div><div><h2>Revise a manuscript</h2><p>Work from a Review finding or write your own task. Each turn keeps its events and a diff of the files it changed.</p></div></div>

    <div class="section-head"><h2>Sessions</h2><span class="pn-faint">Most recent first</span></div>
    <PEmpty v-if="write.error" title="Could not load sessions" tone="bad" icon="alert">{{ write.error }}<template #actions><PButton size="sm" @click="write.loadSessions()">Retry</PButton></template></PEmpty>
    <PSkeleton v-else-if="write.loading" :lines="5" />
    <PEmpty v-else-if="!recent.length" title="No Write sessions yet" icon="edit">Select an editable manuscript to begin.<template #actions><PButton variant="primary" size="sm" :to="{ name: 'write-new' }">New session</PButton></template></PEmpty>
    <div v-else class="pn-scroll-x"><table class="pn-table"><thead><tr><th>Manuscript</th><th>Workspace</th><th>Origin</th><th class="when">Updated</th></tr></thead><tbody>
      <tr v-for="s in recent" :key="s.session_id" class="is-link" @click="router.push({ name: 'write-session', params: { sessionId: s.session_id } })">
        <td><RouterLink :to="{ name: 'write-session', params: { sessionId: s.session_id } }" @click.stop>{{ s.active_file }}</RouterLink></td>
        <td class="path">{{ s.workspace_path }}</td>
        <td><PBadge v-if="s.origin_review_run_id" tone="signal">Review</PBadge><span v-else class="pn-faint">Author task</span></td>
        <td class="when pn-faint">{{ formatWhen(s.updated_at) }}</td>
      </tr>
    </tbody></table></div>
  </PPage>
</template>

<style scoped>
.intro { display: flex; gap: 18px; align-items: center; padding: 24px; margin-bottom: 30px; border: 1px solid var(--pn-border); background: var(--pn-surface); }
.marker { display: grid; place-items: center; width: 56px; height: 56px; flex: none; color: var(--pn-on-strong); background: var(--pn-signal); font: 500 34px var(--pn-font-display); }
.intro h2 { font: 500 var(--pn-text-xl) var(--pn-font-display); }
.intro p { color: var(--pn-text-muted); margin-top: 5px; max-width: 65ch; }
.section-head { display: flex; align-items: baseline; justify-content: space-between; padding-bottom: 8px; border-bottom: 2px solid var(--pn-text); margin-bottom: 4px; }
.section-head h2 { font-size: var(--pn-text-lg); }
.section-head span { font-size: var(--pn-text-sm); }
.path { max-width: 380px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: var(--pn-text-muted); font-family: var(--pn-font-mono); font-size: var(--pn-text-sm); }
.when { text-align: right; white-space: nowrap; }
@media (max-width: 600px) { .intro { align-items: flex-start; padding: 16px; } .marker { width: 40px; height: 40px; font-size: 26px; } .path { max-width: 150px; } }
</style>
