<script setup>
import { computed } from "vue";
import { CHARS, SCRIPT_STATS } from "../data/chars";
import { postsByCategory } from "../utils/posts";
import { WORKS } from "../utils/works";
import InkWall from "../components/InkWall.vue";
import ArticleCard from "../components/ArticleCard.vue";

const posts = postsByCategory("calligraphy");
const chars = CHARS;
const scriptStats = SCRIPT_STATS;
const works = WORKS;

/* 集字入口预览：先每本字帖挑一个代表字，不足再补，铺满一行；完整集字在 /chars */
const CHARS_PREVIEW = 6;
const charPreviews = computed(() => {
  const seen = new Set();
  const out = [];
  // 先按字帖去重取代表字
  for (const c of chars) {
    if (seen.has(c.source)) continue;
    seen.add(c.source);
    out.push(c);
  }
  // 不够就按顺序补齐
  for (const c of chars) {
    if (out.length >= CHARS_PREVIEW) break;
    if (out.includes(c)) continue;
    out.push(c);
  }
  return out.slice(0, CHARS_PREVIEW);
});

/**
 * 习字页只露最新 6 件，等宽等高的三列方块（InkWall layout="grid"），
 * 全集保持瀑布流，在 /works
 */
const PREVIEW_SHOW = 6;
const overflow = computed(() => works.length > PREVIEW_SHOW);
</script>

<template>
  <div>
    <div class="page-head" v-reveal>
      <h1><span class="mono-tag mono">$ run</span> 习字</h1>
      <p class="sub">// 主攻篆书 · 临李斯《峄山碑》· 慢功夫，不着急</p>
    </div>

    <!-- 集字入口：完整集字页在 /chars（不占导航位），创作入口 /compose 就在标题栏右侧 -->
    <div v-if="chars.length" class="chars-section" v-reveal="40">
      <div class="wall-head">
        <router-link to="/chars" class="chars-title-link">
          <h2 class="sec-title mono">🖌️ ink_tiles/ — 集字</h2>
        </router-link>
        <div class="chars-actions">
          <router-link to="/compose" class="compose-link mono">✍️ 去集字创作 →</router-link>
          <router-link to="/chars" class="chars-more mono">{{ chars.length }} 字 <span class="arrow">→</span></router-link>
        </div>
      </div>
      <router-link to="/chars" class="glyph-strip-link">
        <div class="glyph-strip">
          <span
            v-for="c in charPreviews"
            :key="c.source + c.char"
            class="glyph-mini"
            :style="{ '--mask': `url(${c.url})` }"
            :title="c.char + ' · ' + c.source"
          ></span>
        </div>
      </router-link>
    </div>

    <section class="wall" v-reveal="60">
      <div class="wall-head">
        <h2 class="sec-title mono">🖼️ ink_wall/ — 整篇习作</h2>
        <span class="count mono">{{
          works.length ? works.length + " pieces" : "empty"
        }}</span>
      </div>

      <!-- 最新 6 件，等宽等高；全集（瀑布流）在 /works -->
      <InkWall
        v-if="works.length"
        :works="works"
        :limit="PREVIEW_SHOW"
        layout="grid"
      />

      <!-- 没照片：空状态 -->
      <div v-else class="card wall-empty" v-reveal>
        <span class="empty-plus mono">+</span>
        <p class="empty-line mono">&gt; ink_wall/ is empty</p>
        <p class="empty-hint">
          整篇临帖照片放进 <code>src/assets/ink/</code>，命名
          <code>日期-标题.jpg</code>，这里会自动排成作品墙。
        </p>
      </div>

      <!-- 入口常在：不收起时也不让 /works 变成无 UI 入口的幽灵页 -->
      <router-link v-if="works.length" to="/works" class="wall-more mono">
        {{ overflow ? `全部 ${works.length} 张作品 →` : "作品全集 →" }}
      </router-link>
    </section>

    <section class="posts">
      <h2 class="sec-title mono" v-reveal>✍️ ink_log/*.md</h2>

      <div v-if="posts.length" class="grid">
        <ArticleCard
          v-for="(p, i) in posts"
          :key="p.slug"
          :post="p"
          :delay="i * 80"
        />
      </div>

      <div v-else class="card empty" v-reveal>
        <p class="empty-line mono">&gt; ink_log/ is empty</p>
        <p class="empty-hint">
          习字记录还没开始写 ——
          哪一遍临得最有感觉，或者卡在哪一笔，写下来就是一篇。
        </p>
      </div>
    </section>
  </div>
</template>

<style scoped>
.sec-title {
  font-size: 14px;
  margin-bottom: 16px;
  color: var(--muted);
  font-weight: 600;
}

/* ---------- 集字入口（完整集字页在 /chars） ---------- */
/* 与「整篇习作」同一套标题栏；下面是可点的一行字格条带 */
.chars-section {
  display: block;
  margin-bottom: 44px;
}
.chars-section .wall-head {
  margin-bottom: 16px;
}
.chars-title-link {
  text-decoration: none;
}
.chars-section .sec-title {
  margin-bottom: 0;
  transition: color 0.2s ease;
}
.chars-title-link:hover .sec-title {
  color: var(--primary-text);
}
.chars-actions {
  display: flex;
  align-items: center;
  gap: 16px;
}
.chars-more {
  font-size: 12px;
  color: var(--faint);
  letter-spacing: 0.5px;
  text-decoration: none;
  transition: color 0.2s ease;
}
.chars-more .arrow {
  display: inline-block;
  transition: transform 0.2s ease;
}
.chars-more:hover {
  color: var(--primary-text);
}
.chars-more:hover .arrow {
  transform: translateX(4px);
}
.glyph-strip-link {
  display: block;
  text-decoration: none;
}
/* 一行字格：与集字页卡片同一视觉语言，hover 上浮 */
.glyph-strip {
  display: grid;
  grid-template-columns: repeat(6, 1fr);
  gap: 10px;
}
.glyph-mini {
  position: relative;
  display: block;
  aspect-ratio: 1;
  border-radius: 10px;
  border: 1px solid var(--line);
  background: color-mix(in srgb, var(--surface) 55%, transparent);
  overflow: hidden;
  transition:
    transform 0.3s cubic-bezier(0.22, 1, 0.36, 1),
    border-color 0.25s ease,
    box-shadow 0.25s ease;
}
.glyph-mini::after {
  content: "";
  position: absolute;
  inset: 22%;
  background: color-mix(in srgb, var(--text) 85%, transparent);
  -webkit-mask-image: var(--mask);
  mask-image: var(--mask);
  -webkit-mask-size: contain;
  mask-size: contain;
  -webkit-mask-repeat: no-repeat;
  mask-repeat: no-repeat;
  -webkit-mask-position: center;
  mask-position: center;
  transition: background 0.25s ease;
}
.glyph-strip-link:hover .glyph-mini {
  transform: translateY(-4px);
  border-color: color-mix(in srgb, var(--primary) 45%, var(--line));
  box-shadow: var(--glow);
}
.glyph-strip-link:hover .glyph-mini::after {
  background: var(--primary);
}

/* ---------- 作品墙 ---------- */
.wall-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
}
.count {
  font-size: 12px;
  color: var(--faint);
  letter-spacing: 1px;
}
.compose-link {
  font-size: 12px;
  letter-spacing: 0.5px;
  text-decoration: none;
  color: var(--calligraphy-text);
  padding: 5px 12px;
  border: 1px solid color-mix(in srgb, var(--calligraphy) 45%, var(--line));
  border-radius: 999px;
  background: color-mix(in srgb, var(--calligraphy) 8%, transparent);
  transition: background 0.2s ease, border-color 0.2s ease;
}
.compose-link:hover {
  background: color-mix(in srgb, var(--calligraphy) 18%, transparent);
  border-color: var(--calligraphy);
}

.wall-more {
  display: block;
  width: fit-content;
  margin: 8px auto 0;
  padding: 9px 18px;
  font-size: 12px;
  letter-spacing: 1px;
  text-decoration: none;
  color: var(--primary-text);
  border: 1px solid color-mix(in srgb, var(--primary) 35%, var(--line));
  border-radius: 999px;
  background: color-mix(in srgb, var(--primary) 7%, transparent);
  transition:
    background-color 0.25s ease,
    border-color 0.25s ease,
    transform 0.25s ease;
}
.wall-more:hover {
  background: color-mix(in srgb, var(--primary) 14%, transparent);
  border-color: var(--primary);
  transform: translateY(-2px);
}

/* ---------- 空状态占位槽 ---------- */
.wall-empty {
  padding: 36px 28px;
  text-align: center;
  border-style: dashed;
  box-shadow: none;
  animation: slotIn 0.5s cubic-bezier(0.22, 1, 0.36, 1) both;
}
.wall-empty:hover {
  transform: none;
  box-shadow: none;
}
.empty-plus {
  display: inline-grid;
  place-items: center;
  width: 34px;
  height: 34px;
  border-radius: 50%;
  border: 1px dashed color-mix(in srgb, var(--primary) 40%, var(--line));
  color: var(--primary-text);
  font-size: 18px;
  margin-bottom: 12px;
}
@keyframes slotIn {
  from {
    opacity: 0;
    transform: translateY(8px);
  }
  to {
    opacity: 1;
    transform: none;
  }
}
code {
  font-family: var(--mono);
  font-size: 12px;
  padding: 1px 5px;
  border-radius: 4px;
  color: var(--primary-text);
  background: color-mix(in srgb, var(--primary) 10%, transparent);
}

/* ---------- 文章列表 ---------- */
.posts {
  margin-top: 40px;
}
.posts .grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 16px;
}
.empty {
  padding: 40px 28px;
  text-align: center;
  box-shadow: none;
  border-style: dashed;
}
.empty:hover {
  transform: none;
  box-shadow: none;
}
.empty-line {
  font-size: 13px;
  color: var(--primary-text);
  margin-bottom: 8px;
}
.empty-hint {
  font-size: 14px;
  color: var(--muted);
}

@media (max-width: 860px) {
  .glyph-strip {
    grid-template-columns: repeat(3, 1fr);
  }
  .posts .grid {
    grid-template-columns: 1fr;
  }
}
</style>
