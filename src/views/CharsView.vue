<script setup>
import { computed, ref } from "vue";
import { CHARS, SCRIPT_STATS, SOURCE_AUTHOR } from "../data/chars";

const chars = CHARS;
const scriptStats = SCRIPT_STATS;

/* 先按书体筛，筛出来的字再按字帖（出处）分组，同帖的字排在一起 */
const activeScript = ref("");
const glyphGroups = computed(() => {
  const list = activeScript.value
    ? chars.filter((c) => c.script === activeScript.value)
    : chars;
  const map = new Map();
  for (const c of list) {
    if (!map.has(c.source)) map.set(c.source, []);
    map.get(c.source).push(c);
  }
  // Map 保序：书体顺序沿用 篆隶楷行草，组内沿用文件序号
  return Array.from(map, ([source, list]) => ({ source, chars: list }));
});
/* 只做小范围错峰（≤210ms）：别按全库累计延迟，字一多最后几张会等好几秒才归位 */
const revealDelay = (gi, ci) => 30 + Math.min(ci, 6) * 30;
</script>

<template>
  <div>
    <div class="page-head" v-reveal>
      <h1><span class="mono-tag mono">$ ls</span> 集字</h1>
      <p class="sub">// 从各次临帖里挑出来的单字 · 共 {{ chars.length }} 字 · 悬停看出处</p>
      <router-link to="/compose" class="go-compose mono">用这些字创作一篇 →</router-link>
    </div>

    <!-- 书体筛选：全部 / 篆 / 隶 / 楷 / 行 / 草（按书体筛选，再按出处分组） -->
    <div class="script-filter mono" v-reveal>
      <button
        class="chip"
        :class="{ active: activeScript === '' }"
        @click="activeScript = ''"
      >全部</button>
      <button
        v-for="s in scriptStats"
        :key="s.script"
        class="chip"
        :class="{ active: activeScript === s.script }"
        @click="activeScript = s.script"
      >{{ s.script }} <span class="chip-n">{{ s.count }}</span></button>
    </div>

    <!-- 同一本字帖的字排在一起 -->
    <div v-for="(group, gi) in glyphGroups" :key="group.source" class="glyph-group" v-reveal="40 + gi * 70">
      <div class="group-label mono">// {{ group.source }}<span v-if="SOURCE_AUTHOR[group.source]" class="group-author">-{{ SOURCE_AUTHOR[group.source] }}</span> <span class="group-n">({{ group.chars.length }})</span></div>
      <div class="glyph-row">
        <div
          v-for="(c, ci) in group.chars"
          :key="c.source + c.char"
          class="glyph-cell"
          v-reveal="revealDelay(gi, ci)"
        >
          <span class="glyph" :style="{ '--mask': `url(${c.url})` }"></span>
          <span v-if="c.script" class="glyph-script mono">{{ c.script }}</span>
          <span class="glyph-modern mono">{{ c.modern }}</span>
        </div>
      </div>
    </div>

    <router-link to="/calligraphy" class="back mono">← 回到习字</router-link>
  </div>
</template>

<style scoped>
/* 书体筛选条：全部 + 各书体，选中态跟随主题主色 */
.script-filter {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 26px;
}
.script-filter .chip {
  font-family: var(--mono);
  font-size: 12px;
  letter-spacing: 0.5px;
  padding: 6px 16px;
  border-radius: 999px;
  border: 1px solid var(--line);
  background: transparent;
  color: var(--muted);
  cursor: pointer;
  transition:
    background-color 0.2s ease,
    border-color 0.2s ease,
    color 0.2s ease;
}
.script-filter .chip:hover {
  color: var(--text);
  border-color: color-mix(in srgb, var(--primary) 45%, var(--line));
}
.script-filter .chip.active {
  color: var(--primary-text);
  border-color: var(--primary);
  background: color-mix(in srgb, var(--primary) 12%, transparent);
}
.script-filter .chip-n {
  opacity: 0.65;
  margin-left: 3px;
}

/* 每个字帖一组：标签 + 字格 */
.glyph-group + .glyph-group {
  margin-top: 32px;
}
.group-label {
  font-size: 12px;
  color: var(--muted);
  letter-spacing: 0.5px;
  margin-bottom: 12px;
}
.group-author {
  color: var(--text);
}
.group-n {
  color: var(--faint);
}
.glyph-row {
  /* 格数随收集的字数自动换行：最小 96px，宽屏尽量挤进同一行 */
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(96px, 1fr));
  gap: 12px;
}
.glyph-cell {
  position: relative;
  aspect-ratio: 1;
  overflow: hidden;
  display: grid;
  place-items: center;
  border-radius: 12px;
  border: 1px solid var(--line);
  background: color-mix(in srgb, var(--surface) 55%, transparent);
  color: var(--text);
  transition:
    opacity 0.35s ease,
    transform 0.3s cubic-bezier(0.22, 1, 0.36, 1),
    border-color 0.25s ease,
    box-shadow 0.25s ease,
    color 0.25s ease;
}
.glyph-cell:hover {
  transform: translateY(-5px);
  z-index: 3;
  color: var(--primary);
  border-color: color-mix(in srgb, var(--primary) 45%, var(--line));
  box-shadow: var(--glow);
}
/* PNG 的 alpha 当蒙版，颜色跟随主题；下留 8px 给简体角标让位 */
.glyph {
  width: 64%;
  height: 64%;
  margin-bottom: 8px;
  background: currentColor;
  -webkit-mask-image: var(--mask);
  mask-image: var(--mask);
  -webkit-mask-size: contain;
  mask-size: contain;
  -webkit-mask-repeat: no-repeat;
  mask-repeat: no-repeat;
  -webkit-mask-position: center;
  mask-position: center;
}
/* 书体角标：左上角，篆 / 隶 / 楷 / 行 / 草；刻意调淡，不抢字的风头 */
.glyph-script {
  position: absolute;
  top: 7px;
  left: 9px;
  font-size: 11px;
  line-height: 1;
  letter-spacing: 1px;
  color: var(--faint);
  opacity: 0.55;
}
/* 现代写法：右下角斜切角标，简体对照，只作轻提示 */
.glyph-modern {
  position: absolute;
  right: 0;
  bottom: 0;
  width: 36px;
  height: 36px;
  display: flex;
  align-items: flex-end;
  justify-content: flex-end;
  padding: 0 6px 5px 0;
  font-size: 11px;
  line-height: 1;
  color: var(--primary-text);
}
.glyph-modern::before {
  content: "";
  position: absolute;
  inset: 0;
  z-index: -1;
  background: color-mix(in srgb, var(--primary) 22%, transparent);
  clip-path: polygon(100% 0, 100% 100%, 0 100%);
}
.go-compose {
  display: inline-block;
  margin-top: 10px;
  font-size: 12px;
  letter-spacing: 0.5px;
  text-decoration: none;
  color: var(--calligraphy-text);
  border-bottom: 1px solid color-mix(in srgb, var(--calligraphy) 40%, transparent);
  transition: color 0.2s ease, border-color 0.2s ease;
}
.go-compose:hover {
  color: var(--primary);
  border-color: var(--primary);
}

.back {
  display: block;
  width: fit-content;
  margin: 36px auto 0;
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

@media (max-width: 860px) {
  .glyph-row {
    grid-template-columns: repeat(auto-fill, minmax(72px, 1fr));
  }
}
</style>
