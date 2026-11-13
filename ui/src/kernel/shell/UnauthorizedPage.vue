<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import PButton from '../ui/PButton.vue'
import PIcon from '../ui/PIcon.vue'

const route = useRoute()
// Only same-app paths are followed, so the query cannot redirect elsewhere.
const retryPath = computed(() => {
  const from = route.query.from
  return typeof from === 'string' && from.startsWith('/') && !from.startsWith('//') ? from : '/'
})
</script>

<template>
  <main class="unauthorized">
    <span class="tile" aria-hidden="true"><PIcon name="lock" :size="18" /></span>
    <header>
      <p class="pn-label">Access required</p>
      <h1>Session token missing or expired</h1>
    </header>
    <p class="pn-prose">
      This server requires the startup access token that <code class="pn-mono">protoneo serve</code> prints when it
      starts. Open the full URL from the terminal where the server is running, such as
      <code class="pn-mono">http://127.0.0.1:5002/?token=…</code>.
    </p>
    <p class="pn-muted detail">
      The token is stored in <code class="pn-mono">$PROTONEO_HOME/token</code>. After opening the URL once, this
      browser keeps a session cookie.
    </p>
    <div class="actions">
      <PButton variant="primary" :href="retryPath">Retry page</PButton>
    </div>
  </main>
</template>

<style scoped>
.unauthorized {
  max-width: 640px;
  margin: 10vh auto 0;
  padding: var(--pn-space-7);
  border-radius: var(--pn-radius-md);
  background: var(--pn-bg);
  box-shadow: var(--pn-shadow-sheet);
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-4);
}

.tile {
  display: grid;
  place-items: center;
  width: 40px;
  height: 40px;
  border: 1px solid var(--pn-border);
  border-radius: var(--pn-radius-md);
  background: var(--pn-surface);
  box-shadow: var(--pn-shadow-control);
  color: var(--pn-text-muted);
}

h1 {
  margin-top: var(--pn-space-1);
  font-size: var(--pn-text-xl);
}

.detail {
  font-size: var(--pn-text-sm);
}

.actions {
  display: flex;
}

@media (max-width: 680px) {
  .unauthorized {
    margin: var(--pn-space-4);
    padding: var(--pn-space-4);
  }
}
</style>
