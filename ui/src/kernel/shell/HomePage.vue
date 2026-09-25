<script setup lang="ts">
import { useAppsStore } from '../stores/apps'
import AppIcon from './AppIcon.vue'

const appsStore = useAppsStore()
</script>

<template>
  <div class="home">
    <section class="section">
      <h1>ProtoNeo</h1>
      <p class="lead">Structured deliberation runs with auditable records.</p>
    </section>

    <section class="section" aria-labelledby="apps-heading">
      <h2 id="apps-heading">Applications</h2>
      <p v-if="appsStore.status === 'loading'" class="muted">Loading applications.</p>
      <p v-else-if="appsStore.status === 'error'" class="error">
        Could not load applications: {{ appsStore.error?.message }}
        <button type="button" class="retry" @click="appsStore.load()">Retry</button>
      </p>
      <p v-else-if="appsStore.status === 'ready' && appsStore.all.length === 0" class="muted">
        No applications are installed on this server.
      </p>
      <ul v-if="appsStore.all.length > 0" class="app-list">
        <li v-for="app in appsStore.all" :key="app.name" class="app-card">
          <div class="app-head">
            <AppIcon :name="app.icon" :size="18" />
            <RouterLink v-if="app.to" :to="app.to" class="app-name">{{ app.label }}</RouterLink>
            <span v-else class="app-name">{{ app.label }}</span>
            <span v-if="app.version" class="version">{{ app.version }}</span>
          </div>
          <p v-if="app.description" class="muted">{{ app.description }}</p>
          <p v-if="!app.served" class="note">Not enabled on this server.</p>
          <p v-else-if="!app.to" class="note">This build has no interface for this application.</p>
        </li>
      </ul>
    </section>

    <section class="section" aria-labelledby="runs-heading">
      <h2 id="runs-heading">Runs</h2>
      <p class="muted"><RouterLink to="/runs">Browse all runs</RouterLink> and open one to follow it live.</p>
    </section>
  </div>
</template>

<style scoped>
.home {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-6);
}

.section {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
}

h1 {
  font-size: 22px;
}

h2 {
  font-size: 16px;
}

.lead,
.muted {
  margin: 0;
  color: var(--pn-text-muted);
}

.error {
  margin: 0;
  color: var(--pn-danger);
}

.retry {
  margin-left: var(--pn-space-2);
  font: inherit;
  padding: 2px var(--pn-space-3);
  border: 1px solid var(--pn-border-strong);
  border-radius: var(--pn-radius);
  background: var(--pn-surface);
  cursor: pointer;
}

.app-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
  gap: var(--pn-space-4);
}

.app-card {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-2);
  padding: var(--pn-space-4);
  background: var(--pn-surface);
  border: 1px solid var(--pn-border);
  border-radius: var(--pn-radius);
}

.app-card p {
  margin: 0;
}

.app-head {
  display: flex;
  align-items: center;
  gap: var(--pn-space-2);
}

.app-name {
  font-weight: 600;
  color: var(--pn-text);
}

a.app-name {
  color: var(--pn-accent);
  text-decoration: none;
}

.version {
  margin-left: auto;
  font-size: 12px;
  color: var(--pn-text-faint);
}

.note {
  font-size: 13px;
  color: var(--pn-text-faint);
}
</style>
