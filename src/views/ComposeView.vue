<script setup>
import CharComposer from '../components/CharComposer.vue'
import { CHARS } from '../data/chars'
</script>

<template>
  <div>
    <div class="page-head" v-reveal>
      <h1><span class="mono-tag mono">$ write</span> 集字创作</h1>
      <p class="sub">
        // 从 {{ CHARS.length }} 个已收录的单字里挑字 · 竖排右起 · 缺的字留白
      </p>
    </div>

    <CharComposer />

    <router-link to="/calligraphy" class="back mono">← 回到习字</router-link>
  </div>
</template>

<style scoped>
.back {
  display: block;
  width: fit-content;
  margin: 8px auto 0;
  font-size: 12px;
  letter-spacing: 1px;
  text-decoration: none;
  color: var(--faint);
  transition: color 0.2s ease, transform 0.2s ease;
}
.back:hover {
  color: var(--primary);
  transform: translateX(-3px);
}
</style>
