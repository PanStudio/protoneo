<template>
  <section class="not-found">
    <h1>Page not found</h1>
    <p>
      No page matches this address. <RouterLink to="/">Go to the start page</RouterLink>.
    </p>
  </section>
</template>

<style scoped>
.not-found {
  display: flex;
  flex-direction: column;
  gap: var(--pn-space-3);
}

h1 {
  font-size: 18px;
}

p {
  margin: 0;
  color: var(--pn-text-muted);
}
</style>
