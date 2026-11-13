<template>
  <span class="pn-wordmark"><span class="proto">Proto</span><span class="neo">Neo</span></span>
</template>

<style scoped>
/* "Proto" is the first draft, in graphite; "Neo" is what you make of it, in ink. */
.pn-wordmark {
  font-family: var(--pn-font-display);
  font-size: var(--pn-wordmark-size, 19px);
  line-height: 1;
  letter-spacing: -0.02em;
  white-space: nowrap;
}

.proto {
  font-weight: 550;
  color: var(--pn-text-faint);
}

.neo {
  font-weight: 700;
  color: var(--pn-ink);
}
</style>
