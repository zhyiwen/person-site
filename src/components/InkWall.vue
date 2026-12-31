<script setup>
import { ref, computed, reactive, watch, onMounted, onUnmounted, nextTick } from "vue";

/**
 * 作品墙（瀑布流 + 大图浏览）
 * - works：作品数组（含 url / title / date / copy / note）
 * - limit：最多显示几张，0 = 全部
 * 大图浏览在「当前显示的作品」内部循环
 */
const props = defineProps({
  works: { type: Array, default: () => [] },
  limit: { type: Number, default: 0 },
  /** flow = 按日期横向顺序的最短列瀑布流（全集页）；grid = 等宽等高方块网格（习字页预览）；masonry = CSS 列优先瀑布流 */
  layout: { type: String, default: "flow" },
});

const shown = computed(() =>
  props.limit > 0 ? props.works.slice(0, props.limit) : props.works,
);

/* ---------- 按日期横向顺序的瀑布流（最短列优先，实测高度） ---------- */
const GAP = 16;
const flowRoot = ref(null);
const flowWidth = ref(0);
const flowCols = ref(3);
const flowHeights = reactive({}); // file -> 实测卡片高度
const flowPos = ref({}); // file -> { x, y, w, index }
const flowHeight = ref(0);
const flowReady = ref(false);

function flowStyle(w) {
  const p = flowPos.value[w.file];
  if (!p) return { visibility: "hidden" };
  return {
    visibility: "visible",
    width: `${p.w}px`,
    transform: `translate(${p.x}px, ${p.y}px)`,
  };
}

function syncWidth() {
  if (flowRoot.value) flowWidth.value = flowRoot.value.clientWidth;
  flowCols.value = window.innerWidth <= 860 ? 2 : 3;
}

function relayout() {
  const n = flowCols.value;
  const W = flowWidth.value;
  if (!W || !shown.value.length) return;
  const colW = (W - GAP * (n - 1)) / n;
  const heights = new Array(n).fill(0);
  const pos = {};
  shown.value.forEach((w, i) => {
    /* 并列时取最左列：保证第一行从左到右严格按日期顺序 */
    let min = 0;
    for (let c = 1; c < n; c++) {
      if (heights[c] < heights[min] - 0.5) min = c;
    }
    pos[w.file] = { x: min * (colW + GAP), y: heights[min], w: colW, index: i };
    heights[min] += (flowHeights[w.file] || 360) + GAP;
  });
  flowPos.value = pos;
  flowHeight.value = Math.max(...heights) - GAP;
  if (!flowReady.value) nextTick(() => (flowReady.value = true));
}

function measureFlow() {
  if (!flowRoot.value) return;
  flowRoot.value.querySelectorAll("[data-flow-card]").forEach((el) => {
    const file = el.dataset.flowCard;
    const h = el.offsetHeight;
    if (Math.abs((flowHeights[file] || 0) - h) > 1) flowHeights[file] = h;
  });
  relayout();
}

let ro = null;
function initFlow() {
  if (props.layout !== "flow") return;
  syncWidth();
  nextTick(measureFlow);
  ro = new ResizeObserver(() => {
    syncWidth();
    measureFlow();
  });
  if (flowRoot.value) ro.observe(flowRoot.value);
  flowRoot.value?.querySelectorAll("[data-flow-card]").forEach((el) => ro.observe(el));
}

watch(
  () => shown.value.map((w) => w.file).join("|"),
  () => nextTick(() => {
    if (props.layout === "flow") {
      measureFlow();
      ro?.disconnect();
      ro = new ResizeObserver(() => {
        syncWidth();
        measureFlow();
      });
      if (flowRoot.value) ro.observe(flowRoot.value);
      flowRoot.value?.querySelectorAll("[data-flow-card]").forEach((el) => ro.observe(el));
    }
  }),
);

/* ---------- 大图浏览 ---------- */
const active = ref(-1);
const canNav = computed(() => shown.value.length > 1);

function open(i) {
  active.value = i;
}
function close() {
  active.value = -1;
}
function step(d) {
  const n = shown.value.length;
  if (!n) return;
  active.value = (active.value + d + n) % n;
}

function onKey(e) {
  if (active.value < 0) return;
  if (e.key === "Escape") close();
  if (e.key === "ArrowLeft") step(-1);
  if (e.key === "ArrowRight") step(1);
}

onMounted(() => {
  window.addEventListener("keydown", onKey);
  window.addEventListener("resize", syncWidth);
  initFlow();
});
onUnmounted(() => {
  window.removeEventListener("keydown", onKey);
  window.removeEventListener("resize", syncWidth);
  ro?.disconnect();
  document.body.style.overflow = "";
});

/* 大图打开时锁住背景滚动 */
watch(active, (v) => {
  document.body.style.overflow = v >= 0 ? "hidden" : "";
});
</script>

<template>
  <div class="ink-wall">
    <!-- flow：按日期横向顺序的最短列瀑布流，实测高度绝对定位，无行对齐留白 -->
    <div
      v-if="shown.length && layout === 'flow'"
      ref="flowRoot"
      class="wall-flow"
      :style="{ height: flowHeight + 'px' }"
    >
      <figure
        v-for="w in shown"
        :key="w.file"
        :data-flow-card="w.file"
        :class="['card', 'work', 'flow-card', { 'is-ready': flowReady }]"
        :style="flowStyle(w)"
        @click="open(flowPos[w.file]?.index ?? 0)"
      >
        <div class="ph">
          <img :src="w.url" :alt="w.title" loading="lazy" />
          <span class="zoom mono">查看</span>
        </div>
        <figcaption>
          <p class="w-title">{{ w.title }}</p>
          <p class="w-meta mono">
            <span v-if="w.date">{{ w.date }}</span>
            <span v-if="w.copy"> · {{ w.copy }}</span>
          </p>
          <p v-if="w.note" class="w-note">{{ w.note }}</p>
        </figcaption>
      </figure>
    </div>

    <div
      v-else-if="shown.length"
      :class="['wall-grid', { 'is-grid': layout === 'grid', 'is-rows': layout === 'rows' }]"
    >
      <figure
        v-for="(w, i) in shown"
        :key="w.file"
        class="card work"
        v-reveal="i * 70"
        @click="open(i)"
      >
        <div class="ph">
          <img :src="w.url" :alt="w.title" loading="lazy" />
          <span class="zoom mono">查看</span>
        </div>
        <figcaption>
          <p class="w-title">{{ w.title }}</p>
          <p class="w-meta mono">
            <span v-if="w.date">{{ w.date }}</span>
            <span v-if="w.copy"> · {{ w.copy }}</span>
          </p>
          <p v-if="w.note" class="w-note">{{ w.note }}</p>
        </figcaption>
      </figure>
    </div>

    <slot name="empty" v-if="!shown.length" />

    <!-- 大图：必须 Teleport 到 body。
         祖先若带 transform（v-reveal 动画收尾会留 translateY(0)），
         position:fixed 会以它为包含块，大图就被塞进区块里并被裁掉 -->
    <Teleport to="body">
      <transition name="lb">
        <div v-if="active >= 0" class="lightbox" @click.self="close">
          <button class="lb-close" aria-label="关闭" @click="close">✕</button>
          <button
            v-if="canNav"
            class="lb-nav prev"
            aria-label="上一张"
            @click.stop="step(-1)"
          >
            ‹
          </button>
          <figure class="lb-figure">
            <img :src="shown[active].url" :alt="shown[active].title" />
            <figcaption class="mono">
              {{ shown[active].title }}
              <span v-if="shown[active].date"> · {{ shown[active].date }}</span>
              <span v-if="shown[active].copy"> · {{ shown[active].copy }}</span>
            </figcaption>
          </figure>
          <button
            v-if="canNav"
            class="lb-nav next"
            aria-label="下一张"
            @click.stop="step(1)"
          >
            ›
          </button>
        </div>
      </transition>
    </Teleport>
  </div>
</template>

<style scoped>
/* ---------- 瀑布流 ---------- */
.wall-grid {
  /* 不裁切、不留边带，照片按原比例排 */
  columns: 3;
  column-gap: 16px;
}
/* 等宽等高网格（习字页预览用）：三列方块，封面裁切补满 */
.wall-grid.is-grid {
  columns: auto;
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 16px;
}
.is-grid .work {
  margin: 0;
}
.is-grid .ph {
  aspect-ratio: 1.5;
}
.is-grid .ph img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
/* flow：按日期横向顺序的瀑布流，卡片绝对定位，实测高度排布 */
.wall-flow {
  position: relative;
  width: 100%;
}
.flow-card {
  position: absolute;
  top: 0;
  left: 0;
  margin: 0;
}
.flow-card.is-ready {
  transition: transform 0.35s cubic-bezier(0.22, 1, 0.36, 1);
}
.work {
  display: block;
  padding: 10px;
  margin: 0 0 16px;
  cursor: zoom-in;
  break-inside: avoid;
}
.ph {
  position: relative;
  overflow: hidden;
  border-radius: 10px;
  background: var(--surface-2);
}
.ph img {
  width: 100%;
  height: auto;
  display: block;
  transition: transform 0.5s cubic-bezier(0.22, 1, 0.36, 1);
}
.work:hover .ph img {
  transform: scale(1.04);
}
.zoom {
  position: absolute;
  right: 8px;
  bottom: 8px;
  font-size: 11px;
  letter-spacing: 1px;
  padding: 3px 8px;
  border-radius: 999px;
  color: #041018;
  background: var(--primary);
  opacity: 0;
  transform: translateY(4px);
  transition:
    opacity 0.25s ease,
    transform 0.25s ease;
}
.work:hover .zoom {
  opacity: 1;
  transform: translateY(0);
}
/* 触屏无 hover：放大提示常显（核心入口不靠 hover 门控） */
@media (hover: none) {
  .zoom {
    opacity: 1;
    transform: none;
  }
}

figcaption {
  padding: 12px 6px 4px;
}
.w-title {
  font-size: 14px;
  letter-spacing: 0.5px;
}
.w-meta {
  font-size: 11px;
  color: var(--faint);
  margin-top: 4px;
}
.w-note {
  font-size: 13px;
  color: var(--muted);
  margin-top: 8px;
  line-height: 1.7;
}

/* ---------- 大图浏览 ---------- */
.lightbox {
  position: fixed;
  inset: 0;
  z-index: 200;
  background: rgba(4, 10, 16, 0.9);
  backdrop-filter: blur(6px);
  display: flex;
  overflow: auto; /* 视口太矮时可滚动，不再被裁切 */
  overscroll-behavior: contain;
  padding: 40px 72px;
}
.lb-figure {
  margin: auto; /* 小于视口时居中；超出时自动让位给滚动条，不裁顶部 */
  max-width: 100%;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 14px;
  animation: lbIn 0.32s cubic-bezier(0.22, 1, 0.36, 1);
}
.lb-figure img {
  max-width: min(88vw, 900px);
  max-height: 78vh;
  object-fit: contain;
  border-radius: 10px;
  box-shadow: 0 30px 70px rgba(0, 0, 0, 0.6);
  background: #0b1118;
}
/* 窗口很矮时（横屏手机、小窗）：把高度的决定权交给滚动，图更大更清楚 */
@media (max-height: 560px) {
  .lightbox {
    padding: 24px 16px;
  }
  .lb-figure img {
    max-height: none;
    max-width: min(92vw, 900px);
  }
}
.lb-figure figcaption {
  font-size: 12px;
  color: rgba(221, 231, 242, 0.72);
  letter-spacing: 1px;
  text-align: center;
}
@keyframes lbIn {
  from {
    opacity: 0;
    transform: scale(0.96);
  }
  to {
    opacity: 1;
    transform: none;
  }
}
.lb-close {
  position: absolute;
  top: 22px;
  right: 24px;
  width: 38px;
  height: 38px;
  border-radius: 50%;
  border: 1px solid rgba(255, 255, 255, 0.16);
  background: rgba(255, 255, 255, 0.06);
  color: #dde7f2;
  font-size: 14px;
  cursor: pointer;
  transition:
    transform 0.25s ease,
    background 0.25s ease;
}
.lb-close:hover {
  transform: rotate(90deg);
  background: rgba(255, 255, 255, 0.14);
}
.lb-nav {
  position: absolute;
  top: 50%;
  transform: translateY(-50%);
  width: 46px;
  height: 46px;
  border-radius: 50%;
  border: 1px solid rgba(255, 255, 255, 0.16);
  background: rgba(255, 255, 255, 0.06);
  color: #dde7f2;
  font-size: 24px;
  line-height: 1;
  cursor: pointer;
  transition:
    background 0.25s ease,
    border-color 0.25s ease;
}
.lb-nav:hover {
  background: rgba(255, 255, 255, 0.16);
  border-color: var(--primary);
}
.lb-nav.prev {
  left: 18px;
}
.lb-nav.next {
  right: 18px;
}

.lb-enter-active,
.lb-leave-active {
  transition: opacity 0.25s ease;
}
.lb-enter-from,
.lb-leave-to {
  opacity: 0;
}

@media (max-width: 860px) {
  .wall-grid {
    columns: 2;
  }
  .wall-grid.is-grid {
    grid-template-columns: repeat(2, 1fr);
  }
  .lightbox {
    padding: 24px 12px;
  }
  .lb-nav {
    width: 38px;
    height: 38px;
  }
  .lb-nav.prev {
    left: 8px;
  }
  .lb-nav.next {
    right: 8px;
  }
}
</style>
