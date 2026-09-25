<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'

const route = useRoute()
// Only same-app paths are followed, so the query cannot redirect elsewhere.
const retryPath = computed(() => {
  const from = route.query.from
  return typeof from === 'string' && from.startsWith('/') && !from.startsWith('//') ? from : '/'
})
</script>

<template>
  <main class="unauthorized">
    <h1>Session token missing or expired</h1>
    <p>
      This page needs the access token that <code>protoneo serve</code> prints when it starts. Open the full URL
      from the terminal where the server is running. It looks like
      <code>http://127.0.0.1:5002/?token=…</code>.
    </p>
    <p class="muted">
      The token is stored in <code>$PROTONEO_HOME/token</code>. After opening the URL once, this browser keeps a
      session cookie.
    </p>
    <p>
      <a :href="retryPath">Try again</a>
    </p>
  </main>
</template>

<style scoped>
.unauthorized {
  max-width: 640px;
  margin: 12vh auto 0;
  padding: var(--pn-space-6);
  background: var(--pn-surface);
  border: 1px solid var(--pn-border);
  border-radius: var(--pn-radius);
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
}

h1 {
  font-size: 18px;
}

p {
  margin: 0;
}

.muted {
  color: var(--pn-text-muted);
}
</style>
