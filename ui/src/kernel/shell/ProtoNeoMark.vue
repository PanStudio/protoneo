<template>
  <span class="protoneo-mark" aria-hidden="true" />
</template>

<style scoped>
.protoneo-mark {
  display: inline-block;
  flex: none;
  width: var(--pn-mark-size, 28px);
  height: var(--pn-mark-size, 28px);
  background: var(--pn-accent);
  mask: url('/logo.svg') center / contain no-repeat;
}
</style>
