<script setup lang="ts">
// The door (spec 09, honest states): this server wants the startup token. It
// stands outside the shell, so it carries the mark itself, says what happened in
// people words, and gives the three steps back in, in order.
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import PButton from '../ui/PButton.vue'
import PDecision from '../ui/PDecision.vue'
import ProtoNeoMark from './ProtoNeoMark.vue'
import ProtoNeoWordmark from './ProtoNeoWordmark.vue'

const route = useRoute()
// Only same-app paths are followed, so the query cannot redirect elsewhere.
const retryPath = computed(() => {
  const from = route.query.from
  return typeof from === 'string' && from.startsWith('/') && !from.startsWith('//') ? from : '/'
})
</script>

<template>
  <main class="door">
    <header class="brand">
      <ProtoNeoMark />
      <ProtoNeoWordmark />
    </header>

    <article class="sheet">
      <PDecision state="blocked" eyebrow="Locked" title="Open ProtoNeo from the link the terminal printed">
        This server only lets in a browser that brings its startup token. Yours has none, or an old one.
      </PDecision>

      <ol class="steps">
        <li>
          <span class="n" aria-hidden="true">1</span>
          <div>
            <p class="say">Find the terminal running <code>protoneo serve</code>.</p>
            <p class="aside">It printed an address when it started.</p>
          </div>
        </li>
        <li>
          <span class="n" aria-hidden="true">2</span>
          <div>
            <p class="say">Open that full address here, token and all.</p>
            <p class="addr"><code>http://127.0.0.1:5002/?token=<span class="redacted">••••••••</span></code></p>
          </div>
        </li>
        <li>
          <span class="n" aria-hidden="true">3</span>
          <div>
            <p class="say">That is all. This browser remembers you from then on.</p>
            <p class="aside">Lost the terminal? The token is also in <code>$PROTONEO_HOME/token</code>.</p>
          </div>
        </li>
      </ol>

      <footer class="acts">
        <span class="hint">Already opened the link in this browser?</span>
        <PButton variant="primary" :href="retryPath">Try again</PButton>
      </footer>
    </article>
  </main>
</template>

<style scoped>
.door {
  min-height: 100dvh;
  display: grid;
  align-content: start;
  justify-items: center;
  gap: var(--pn-space-6);
  padding: clamp(var(--pn-space-6), 10vh, 120px) var(--pn-gutter) var(--pn-space-7);
}

.brand {
  display: inline-flex;
  align-items: center;
  gap: var(--pn-space-2);
  --pn-mark-size: 32px;
  --pn-wordmark-size: 22px;
  animation: pn-rise var(--pn-dur-3) var(--pn-ease-out) backwards;
}

.sheet {
  width: min(640px, 100%);
  display: grid;
  gap: var(--pn-space-6);
  padding: var(--pn-space-6);
  border-radius: var(--pn-radius-md);
  background: var(--pn-bg);
  box-shadow: var(--pn-shadow-sheet);
  animation: pn-rise var(--pn-dur-3) var(--pn-ease-out) 60ms backwards;
}

.steps {
  margin: 0;
  padding: 0;
  list-style: none;
  display: grid;
}

.steps li {
  position: relative;
  display: grid;
  grid-template-columns: 32px 1fr;
  gap: var(--pn-space-4);
  padding-bottom: var(--pn-space-5);
}

/* The spine joins the steps, like the route's track. */
.steps li:not(:last-child)::before {
  content: '';
  position: absolute;
  left: 15px;
  top: 34px;
  bottom: 2px;
  border-left: 2px solid var(--pn-border);
}

.n {
  display: grid;
  place-items: center;
  width: 32px;
  height: 32px;
  border: 2px solid var(--pn-ink);
  border-radius: 50%;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  color: var(--pn-ink);
}

.say {
  margin: 5px 0 0;
  font-size: var(--pn-text-md);
  font-weight: 550;
}

.aside {
  margin: var(--pn-space-1) 0 0;
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
}

code {
  font-family: var(--pn-font-mono);
  font-size: 0.92em;
}

.addr {
  margin: var(--pn-space-2) 0 0;
}

.addr code {
  display: inline-block;
  max-width: 100%;
  padding: var(--pn-space-2) var(--pn-space-3);
  border: 1px dashed var(--pn-pencil-line);
  border-radius: var(--pn-radius-sm);
  background: var(--pn-surface-muted);
  overflow-wrap: anywhere;
}

.redacted {
  color: var(--pn-text-faint);
  letter-spacing: 0.1em;
}

.acts {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: flex-end;
  gap: var(--pn-space-3) var(--pn-space-4);
  padding-top: var(--pn-space-4);
  border-top: 1px solid var(--pn-border);
}

.hint {
  font-size: var(--pn-text-sm);
  color: var(--pn-text-muted);
}

@media (max-width: 560px) {
  .sheet {
    padding: var(--pn-space-4);
  }

  .acts {
    justify-content: stretch;
  }

  .acts :deep(.pn-btn) {
    flex: 1;
  }
}

@media (prefers-reduced-motion: reduce) {
  .brand,
  .sheet {
    animation: none;
  }
}
</style>
