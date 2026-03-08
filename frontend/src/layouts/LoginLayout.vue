<!-- 文件路径: frontend/src/layouts/LoginLayout.vue -->
<template>
  <div class="login-layout">
    <slot />
  </div>
</template>

<script setup>
</script>

<style scoped>
.login-layout {
  min-height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  background: linear-gradient(135deg, #4f46e5 0%, #7c3aed 50%, #a855f7 100%);
}
</style>
