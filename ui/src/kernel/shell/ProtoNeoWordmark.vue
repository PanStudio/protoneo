<template>
  <span class="pn-wordmark"><span class="proto">Proto</span><span class="neo">Neo</span></span>
</template>

<style scoped>
/* "Proto" is the first draft, in lead; "Neo" is what you make of it, in ink. */
.pn-wordmark {
  font-family: var(--pn-font-display);
  font-size: var(--pn-wordmark-size, 19px);
  font-optical-sizing: auto;
  line-height: 1;
  letter-spacing: -0.025em;
  white-space: nowrap;
}

.proto {
  font-weight: 450;
  color: var(--pn-graphite);
}

.neo {
  font-weight: 650;
  color: var(--pn-ink);
}
</style>
