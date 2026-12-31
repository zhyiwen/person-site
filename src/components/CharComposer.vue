<script setup>
/**
 * 集字创作：输入文字 → 选书体 / 字帖 → 生成一篇竖排习作
 * 纸张统一为 A4（210:297），默认白纸，也可选 assets/ink/paper 下的图纸；
 * 不加红格线，字按列从上到下、列从右到左；没有的字留白。
 * 字库来自 data/chars.js（assets/ink/chars/*.png）
 */
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { CHARS, SCRIPT_STATS } from '../data/chars'

const MAX_CHARS = 120
const PAPER_RATIO = 210 / 297 // A4 纸宽高比（1:√2）
const PUNCT = /[\s，。、；：！？,.!?;:"'“”‘’「」『』（）()《》〈〉—…·]/g
const SOURCES = [...new Set(CHARS.map((c) => c.source))]

/* 图纸：src/assets/ink/paper 下的图片，空字符串 = 默认白纸；扩展名大小写都认（手机照片常是 .JPG） */
const paperFiles = import.meta.glob(
  [
    '../assets/ink/paper/*.{jpg,jpeg,png,webp}',
    '../assets/ink/paper/*.{JPG,JPEG,PNG,WEBP}',
  ],
  {
    eager: true,
    query: '?url',
    import: 'default',
  },
)
const PAPERS = Object.entries(paperFiles)
  .map(([path, url]) => ({
    name: path.split('/').pop().replace(/\.[^.]+$/, ''),
    url,
  }))
  .sort((a, b) => a.name.localeCompare(b.name, 'zh'))

const text = ref('')
const script = ref('')
const sources = ref([])
const paper = ref('')
/* 白纸和图纸统一使用 A4 比例，图纸用 cover 铺满 */
const paperSize = ref({ w: 210, h: 297 })
const paperAspect = computed(() => `${paperSize.value.w} / ${paperSize.value.h}`)
/* 版面微调：CSS 变量实时生效，导出量 DOM rect 自动同步 */
const padTop = ref(8) // 上留白（占纸宽百分比）
const padRight = ref(12)
const padBottom = ref(10)
const padLeft = ref(12)
const gapScale = ref(1) // 字距（行距）倍率
const fontScale = ref(1) // 字号倍率
const sourceOpen = ref(false)
const sourceBox = ref(null)
const exporting = ref(false)

const lines = ref([]) // 每列一个数组，DOM 从左到右，视觉由 row-reverse 变成右起
const generation = ref(0)
const generated = ref(false)

/* 当前书体下每本字帖收录多少字 */
const sourceOptions = computed(() =>
  SOURCES.map((source) => ({
    source,
    count: CHARS.filter(
      (c) => c.source === source && (!script.value || c.script === script.value),
    ).length,
  })).filter((x) => x.count > 0),
)
const sourceLabel = computed(() => {
  if (!sources.value.length) return '全部字帖'
  if (sources.value.length === 1) return sources.value[0]
  return `已选 ${sources.value.length} 本字帖`
})

/* 原字 + 简体双向索引：输入繁体或简体都能找到图 */
const pool = computed(() =>
  CHARS.filter(
    (c) =>
      (!script.value || c.script === script.value) &&
      (!sources.value.length || sources.value.includes(c.source)),
  ),
)
const lookup = computed(() => {
  const map = new Map()
  const add = (key, c) => {
    if (!key) return
    if (!map.has(key)) map.set(key, [])
    if (!map.get(key).includes(c)) map.get(key).push(c)
  }
  for (const c of pool.value) {
    add(c.char, c)
    add(c.modern, c)
  }
  return map
})

function onDocClick(e) {
  if (sourceBox.value && !sourceBox.value.contains(e.target)) sourceOpen.value = false
}
onMounted(() => document.addEventListener('click', onDocClick))
onBeforeUnmount(() => document.removeEventListener('click', onDocClick))

/* 滑块填充百分比：给自定义轨道用，纯色块不用渐变 */
function fillPct(v, min, max) {
  return `${Math.max(0, Math.min(100, ((v - min) / (max - min)) * 100))}%`
}

/* 墨点落纸：从上方偏侧飞入，逐字错峰 */
function cellStyle(seq, empty, step) {
  const dir = seq % 2 ? 1 : -1
  return {
    '--dx': `${dir * (24 + (seq % 4) * 12)}px`,
    '--dy': `-${36 + (seq % 5) * 14}px`,
    '--rot': `${dir * (4 + (seq % 5) * 1.6)}deg`,
    '--delay': `${Math.round(seq * step)}ms`,
    '--fade': empty ? '0.55s' : '0.72s',
  }
}

function loadImage(src) {
  return new Promise((resolve, reject) => {
    const img = new Image()
    img.onload = () => resolve(img)
    img.onerror = reject
    img.src = src
  })
}

/* 铺图纸：统一铺满 A4 纸并靠左对齐，尽量保住左侧主体（屋檐/花枝/亭子） */
function drawCover(ctx, img, x, y, w, h) {
  const r = Math.max(w / img.width, h / img.height)
  const dw = img.width * r
  const dh = img.height * r
  ctx.drawImage(img, x, y + (h - dh) / 2, dw, dh)
}

/* 切字 PNG 可能有各种墨色，统一压成墨黑再导出 */
function inkTile(img, size) {
  const c = document.createElement('canvas')
  c.width = c.height = Math.ceil(size)
  const cx = c.getContext('2d')
  cx.drawImage(img, 0, 0, c.width, c.height)
  cx.globalCompositeOperation = 'source-in'
  cx.fillStyle = '#1c1b19'
  cx.fillRect(0, 0, c.width, c.height)
  return c
}

function compose() {
  const raw = text.value
    .split('\n')
    .map((l) => l.trim())
    .filter(Boolean)
    .map((l) => Array.from(l.replace(PUNCT, '')))
  if (!raw.length) return

  // 每列字数按纸的书写区比例算：让 N 个字排成接近正方形的字格，
  // 文字块刚好填满纸高。固定 8 字/列会让长篇列数暴增、列宽变窄、上下空一大片。
  const total = raw.reduce((n, l) => n + l.length, 0)
  const writeW = Math.max(20, 100 - padLeft.value - padRight.value)
  // 纸高 = 纸宽 / 宽高比（以纸宽为 100 单位）；比例跟随所选图纸
  const paperRatio = paperSize.value.w / paperSize.value.h
  const writeH = Math.max(20, 100 / paperRatio - padTop.value - padBottom.value)
  const idealCols = Math.sqrt((total * writeW) / writeH)
  const colCap = Math.max(4, Math.ceil(total / idealCols))

  // 一行一句；过长的句子按 colCap 拆成多列
  const columns = []
  for (const line of raw) {
    for (let i = 0; i < line.length; i += colCap) columns.push(line.slice(i, i + colCap))
  }

  // 长篇时压缩错峰间隔，整篇飞入控制在 2 秒左右，不要等 5 秒
  const step = Math.min(52, 1800 / Math.max(total, 1))
  const times = new Map()
  let seq = 0
  // DOM 保持输入顺序：CSS 的 row-reverse 会把第一列放到最右，
  // 于是 DOM 顺序本身就是「从右到左」的阅读顺序，seq 也从右往左推进动画。
  // 注意别在这里再 reverse，否则和 row-reverse 抵消，变成左起。
  const built = columns.map((col) =>
    col.map((target) => {
      const list = lookup.value.get(target) || []
      const n = times.get(target) || 0
      times.set(target, n + 1)
      const match = list.length ? list[n % list.length] : null
      const s = seq++
      return { key: s, target, match, style: cellStyle(s, !match, step) }
    }),
  )

  lines.value = built
  generated.value = true
  generation.value++
  requestAnimationFrame(() => {
    document.getElementById('compose-paper')?.scrollIntoView({
      behavior: 'smooth',
      block: 'nearest',
    })
  })
}

/**
 * 导出 PNG：直接用 canvas 重画一遍纸和字，
 * 不依赖 html2canvas，也不会把页面 UI 拍进去。
 */
async function exportImage() {
  if (!lines.value.length || exporting.value) return
  exporting.value = true
  try {
    const cols = lines.value.length
    // 直接量页面上的纸和每个格子，导出比例、留白、字距与屏幕所见完全一致
    const paperEl = document.querySelector('#compose-paper .paper')
    const paperRect = paperEl.getBoundingClientRect()
    const ruleEls = [...paperEl.querySelectorAll('.rule')]
    const ruleRects = ruleEls.map((el) => el.getBoundingClientRect())
    const W = paperRect.width
    const H = paperRect.height
    // 列不再等宽铺满，逐列量实际 left / width / 首格 top
    const colX = ruleRects.map((r) => r.left - paperRect.left)
    const colWList = ruleRects.map((r) => r.width)
    const colTops = ruleEls.map((el) => {
      const s = el.querySelector('.slot')
      return s ? s.getBoundingClientRect().top - paperRect.top : 0
    })
    const slotList = ruleEls.map((el) => {
      const s = el.querySelector('.slot')
      return s ? s.getBoundingClientRect().height : 0
    })
    const colW = Math.max(...colWList)
    const slot = Math.max(...slotList, H / maxRows.value)
    const scale = 2

    const canvas = document.createElement('canvas')
    canvas.width = W * scale
    canvas.height = H * scale
    const ctx = canvas.getContext('2d')
    ctx.scale(scale, scale)

    // 纸：选了图纸就铺图纸，否则纯白，不加任何格线
    if (paper.value) {
      const bg = await loadImage(paper.value)
      drawCover(ctx, bg, 0, 0, W, H)
    } else {
      ctx.fillStyle = '#ffffff'
      ctx.fillRect(0, 0, W, H)
    }

    // 字形图：一次加载去重后的 URL
    const urls = [...new Set(lines.value.flat().filter((c) => c.match).map((c) => c.match.url))]
    const loaded = await Promise.all(
      urls.map((u) => loadImage(u).then((img) => [u, img]).catch(() => [u, null])),
    )
    const imgs = new Map(loaded)
    const size = Math.min(Math.min(colW, slot) * 0.92 * fontScale.value, 104 * fontScale.value)

    // DOM 第一列在视觉最右：canvas 直接用该列实际 left/width/top，不再等分推算
    lines.value.forEach((col, domCi) => {
      const x0 = colX[domCi] || 0
      const cw = colWList[domCi] || colW
      const gy = colTops[domCi] || 0
      const sh = slotList[domCi] || slot
      col.forEach((c, ri) => {
        const y0 = gy + ri * sh
        if (c.match && imgs.get(c.match.url)) {
          ctx.drawImage(inkTile(imgs.get(c.match.url), size), x0 + (cw - size) / 2, y0 + (sh - size) / 2)
        } else if (c.target) {
          // 双钩空心字：只描边不填墨，略小于真字（0.88），和页面占位一致
          ctx.strokeStyle = 'rgba(183,166,143,.55)'
          ctx.lineWidth = 1
          ctx.font = `${Math.round(size * 0.88)}px "Kaiti SC", "STKaiti", "KaiTi", "楷体", serif`
          ctx.textAlign = 'center'
          ctx.textBaseline = 'middle'
          ctx.strokeText(c.target, x0 + cw / 2, y0 + sh / 2)
        }
      })
    })

    // 右下角朱砂小印（与页面上的 .seal 位置一致）
    const sx = W - 58
    const sy = H - 50
    ctx.strokeStyle = '#b23b2e'
    ctx.lineWidth = 2
    ctx.strokeRect(sx, sy, 30, 30)
    ctx.fillStyle = '#b23b2e'
    ctx.font = '11px serif'
    ctx.textAlign = 'center'
    ctx.textBaseline = 'middle'
    ctx.fillText('集', sx + 15, sy + 10)
    ctx.fillText('字', sx + 15, sy + 22)

    // 左下角网址水印：淡墨小字 + 极浅底衬，深浅图纸上都看得清
    const wm = 'www.zhyiwen.com'
    const wx = 22
    const wy = H - 34
    ctx.font = '12px -apple-system, "PingFang SC", sans-serif'
    const tw = ctx.measureText(wm).width
    ctx.fillStyle = 'rgba(255,255,255,.62)'
    ctx.fillRect(wx - 7, wy - 12, tw + 14, 22)
    ctx.fillStyle = 'rgba(74,66,56,.72)'
    ctx.textAlign = 'left'
    ctx.textBaseline = 'middle'
    ctx.fillText(wm, wx, wy - 1)

    const blob = await new Promise((resolve) => canvas.toBlob(resolve, 'image/png'))
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `集字习作-${new Date().toISOString().slice(0, 10)}.png`
    document.body.appendChild(a)
    a.click()
    a.remove()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
  } finally {
    exporting.value = false
  }
}

const writtenCount = computed(() => text.value.replace(PUNCT, '').length)
const allCells = computed(() => lines.value.flat())
const found = computed(() => allCells.value.filter((c) => c.match).length)
const missing = computed(() => allCells.value.filter((c) => c.target && !c.match).length)
const columnCount = computed(() => lines.value.length || 5)
const maxRows = computed(() => Math.max(1, ...lines.value.map((c) => c.length)))
</script>

<template>
  <section class="studio" v-reveal="40">
    <!-- 左：控制台。所有控件纵向排列，两个下拉同高，不再出现并排高度参差 -->
    <div class="panel">
      <div class="panel-head">
        <span class="eyebrow mono">COMPOSE / 集字创作</span>
        <h2>写一幅自己的</h2>
        <p>从已收录的单字里挑字，拼成一篇习作。</p>
      </div>

      <label class="ctl">
        <span class="ctl-label mono">文字内容 <em>回车换行 · 一行一列</em></span>
        <span class="input-shell">
          <textarea
            v-model="text"
            rows="3"
            placeholder="永和九年，岁在癸丑&#10;暮春之初，会于会稽"
            :maxlength="MAX_CHARS"
          ></textarea>
          <span class="counter mono">{{ writtenCount }}/{{ MAX_CHARS }}</span>
        </span>
      </label>

      <label class="ctl">
        <span class="ctl-label mono">书体</span>
        <span class="select-shell">
          <select v-model="script">
            <option value="">全部书体</option>
            <option v-for="s in SCRIPT_STATS" :key="s.script" :value="s.script">
              {{ s.script }} · {{ s.count }} 字
            </option>
          </select>
          <span class="chevron">⌄</span>
        </span>
      </label>

      <div class="ctl ctl-source" ref="sourceBox">
        <span class="ctl-label mono">字帖 <em>可多选</em></span>
        <button
          type="button"
          class="select-shell trigger"
          :class="{ open: sourceOpen }"
          @click="sourceOpen = !sourceOpen"
        >
          <span class="trigger-label">{{ sourceLabel }}</span>
          <span class="chevron">⌄</span>
        </button>
        <div v-if="sourceOpen" class="select-panel">
          <div class="panel-actions mono">
            <button type="button" @click="sources = []">全部</button>
            <button type="button" @click="sources = sourceOptions.map((x) => x.source)">全选</button>
          </div>
          <label v-for="o in sourceOptions" :key="o.source" class="option">
            <input type="checkbox" :value="o.source" v-model="sources" />
            <span class="option-name">{{ o.source }}</span>
            <span class="option-n mono">{{ o.count }}</span>
          </label>
          <p v-if="!sourceOptions.length" class="option-empty mono">// 该书体暂无收录</p>
        </div>
      </div>

      <div class="ctl">
        <span class="ctl-label mono">图纸 <em>不选 = 白纸</em></span>
        <div class="paper-picker">
          <button
            type="button"
            class="paper-option"
            :class="{ active: paper === '' }"
            @click="paper = ''"
          >
            <span class="paper-thumb default"></span>
            <span class="paper-name mono">白纸</span>
          </button>
          <button
            v-for="p in PAPERS"
            :key="p.url"
            type="button"
            class="paper-option"
            :class="{ active: paper === p.url }"
            :title="p.name"
            @click="paper = p.url"
          >
            <span class="paper-thumb" :style="{ backgroundImage: `url(${p.url})` }"></span>
            <span class="paper-name mono">{{ p.name }}</span>
          </button>
        </div>
      </div>

      <!-- 版面微调：滑块实时作用在纸上 -->
      <div class="ctl ctl-tune">
        <div class="tune-head">
          <span class="ctl-label mono">版面微调</span>
          <button
            type="button"
            class="tune-reset"
            @click="padTop = 8; padRight = 12; padBottom = 10; padLeft = 12; gapScale = 1; fontScale = 1"
          >↺ 重置</button>
        </div>
        <div class="tune-sub mono">边框留白</div>
        <div class="tune-row">
          <span class="tune-name">上</span>
          <input v-model.number="padTop" type="range" min="2" max="20" step="0.5" :style="{ '--fill': fillPct(padTop, 2, 20) }" />
          <span class="tune-val mono">{{ padTop }}%</span>
        </div>
        <div class="tune-row">
          <span class="tune-name">右</span>
          <input v-model.number="padRight" type="range" min="2" max="20" step="0.5" :style="{ '--fill': fillPct(padRight, 2, 20) }" />
          <span class="tune-val mono">{{ padRight }}%</span>
        </div>
        <div class="tune-row">
          <span class="tune-name">下</span>
          <input v-model.number="padBottom" type="range" min="2" max="20" step="0.5" :style="{ '--fill': fillPct(padBottom, 2, 20) }" />
          <span class="tune-val mono">{{ padBottom }}%</span>
        </div>
        <div class="tune-row">
          <span class="tune-name">左</span>
          <input v-model.number="padLeft" type="range" min="2" max="20" step="0.5" :style="{ '--fill': fillPct(padLeft, 2, 20) }" />
          <span class="tune-val mono">{{ padLeft }}%</span>
        </div>
        <div class="tune-sub mono tune-sub-gap">字与字</div>
        <div class="tune-row">
          <span class="tune-name">字间距</span>
          <input v-model.number="gapScale" type="range" min="0.7" max="1.5" step="0.05" :style="{ '--fill': fillPct(gapScale, 0.7, 1.5) }" />
          <span class="tune-val mono">{{ Math.round(gapScale * 100) }}%</span>
        </div>
        <div class="tune-row">
          <span class="tune-name">字体大小</span>
          <input v-model.number="fontScale" type="range" min="0.7" max="1.4" step="0.05" :style="{ '--fill': fillPct(fontScale, 0.7, 1.4) }" />
          <span class="tune-val mono">{{ Math.round(fontScale * 100) }}%</span>
        </div>
      </div>

      <button class="gen-btn" type="button" @click="compose">
        生成习作 <span class="arrow">↗</span>
      </button>
      <p class="panel-note mono">// 繁简通吃 · 同一字有多帖时轮流取用</p>
    </div>

    <!-- 右：纸张。竖排右起，白纸或图纸背景，无格线，缺字留白 -->
    <div class="stage">
      <div class="stage-bar mono">
        <span v-if="generated" class="stats">
          已集 <b>{{ found }}</b> / {{ allCells.length }} 字
          <span v-if="missing" class="miss">· 缺 {{ missing }} 字待补</span>
        </span>
        <span v-else class="hint">// 竖排右起 · 白纸或图纸 · 未收录的字留白</span>
        <div v-if="generated" class="stage-actions">
          <button type="button" class="replay" @click="generation++">↻ 再飞一次</button>
          <button type="button" class="export-btn" :disabled="exporting" @click="exportImage">
            ⤓ {{ exporting ? '导出中…' : '导出图片' }}
          </button>
        </div>
      </div>

      <div class="paper-shell" id="compose-paper">
        <div
          class="paper"
          :class="{ blank: !generated, photo: !!paper }"
          :key="generation"
          :style="{
            '--cols': columnCount,
            '--rows': maxRows,
            '--pad-top': padTop + '%',
            '--pad-right': padRight + '%',
            '--pad-bottom': padBottom + '%',
            '--pad-left': padLeft + '%',
            '--gap-scale': gapScale,
            '--font-scale': fontScale,
            '--paper-url': paper ? `url(${paper})` : 'none',
            '--paper-aspect': paperAspect,
          }"
        >
          <div class="rules">
            <div v-for="(col, ci) in lines" :key="ci" class="rule">
              <div
                v-for="c in col"
                :key="c.key"
                class="slot"
                :style="c.style"
                :title="c.match ? `${c.target} · ${c.match.script} · ${c.match.source}` : `${c.target} · 尚未收录，待补`"
              >
                <span
                  v-if="c.match"
                  class="glyph"
                  :style="{ '--mask': `url(${c.match.url})` }"
                ></span>
                <span v-else class="ghost">{{ c.target }}</span>
              </div>
            </div>
            <!-- 未生成时给几栏空纸，先有氛围 -->
            <template v-if="!generated">
              <div v-for="n in 5" :key="'e' + n" class="rule"></div>
            </template>
          </div>
          <div v-if="!generated" class="paper-hint mono">
            <span>输入文字，点「生成习作」</span>
          </div>
          <span class="seal mono">集字</span>
        </div>
      </div>
    </div>
  </section>
</template>

<style scoped>
/* ---------- 整体：左控制台 + 右宣纸 ---------- */
.studio {
  display: grid;
  grid-template-columns: 296px minmax(0, 1fr);
  gap: 22px;
  align-items: start;
  margin-bottom: 38px;
}
.panel {
  padding: 22px;
  border: 1px solid var(--line);
  border-radius: 16px;
  background: var(--surface);
  box-shadow: var(--shadow-sm);
}
.panel-head {
  margin-bottom: 22px;
}
.eyebrow {
  display: block;
  font-size: 10px;
  letter-spacing: 1.6px;
  color: var(--calligraphy-text);
  margin-bottom: 9px;
}
.panel-head h2 {
  font-size: 18px;
  font-weight: 600;
  letter-spacing: 0.5px;
  line-height: 1.4;
  color: var(--text);
}
.panel-head p {
  margin-top: 5px;
  font-size: 12px;
  color: var(--muted);
}

/* 控件统一行高，纵向排布 */
.ctl {
  display: block;
  margin-bottom: 16px;
}
.ctl-label {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
  font-size: 11px;
  letter-spacing: 0.5px;
  color: var(--muted);
  margin-bottom: 7px;
}
.ctl-label em {
  font-size: 10px;
  font-style: normal;
  letter-spacing: 0;
  color: var(--faint);
}
.input-shell,
.select-shell {
  display: block;
  position: relative;
  width: 100%;
  border: 1px solid var(--line);
  border-radius: 10px;
  background: color-mix(in srgb, var(--surface-2) 42%, var(--surface));
  transition: border-color 0.2s ease, box-shadow 0.2s ease;
}
.input-shell:focus-within,
.select-shell:focus-within,
.select-shell.open {
  border-color: var(--calligraphy);
  box-shadow: 0 0 0 3px color-mix(in srgb, var(--calligraphy) 12%, transparent);
}
textarea,
select {
  display: block;
  width: 100%;
  font-family: inherit;
  font-size: 13px;
  line-height: 1.6;
  color: var(--text);
  background: transparent;
  border: none;
  outline: none;
}
textarea {
  height: 88px;
  padding: 10px 12px 20px;
  resize: none;
}
textarea::placeholder {
  color: var(--faint);
  opacity: 0.7;
}
.counter {
  position: absolute;
  right: 10px;
  bottom: 5px;
  font-size: 10px;
  color: var(--faint);
}
select {
  height: 42px;
  padding: 0 34px 0 12px;
  appearance: none;
  cursor: pointer;
}
.chevron {
  position: absolute;
  right: 12px;
  top: 50%;
  transform: translateY(-55%);
  font-size: 13px;
  color: var(--faint);
  pointer-events: none;
}
.ctl-source {
  position: relative;
}
.trigger {
  display: flex;
  align-items: center;
  height: 42px;
  padding: 0 34px 0 12px;
  text-align: left;
  font-size: 13px;
  color: var(--text);
  cursor: pointer;
}
.trigger-label {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.select-panel {
  position: absolute;
  z-index: 20;
  top: calc(100% + 6px);
  left: 0;
  width: 100%;
  max-height: 268px;
  overflow-y: auto;
  padding: 8px;
  border: 1px solid var(--line);
  border-radius: 10px;
  background: var(--surface);
  box-shadow: var(--shadow-md);
}
.panel-actions {
  display: flex;
  gap: 10px;
  padding: 2px 4px 8px;
  border-bottom: 1px solid var(--line);
  margin-bottom: 4px;
}
.panel-actions button {
  font-family: var(--mono);
  font-size: 11px;
  color: var(--calligraphy-text);
  background: none;
  border: none;
  cursor: pointer;
}
.panel-actions button:hover {
  text-decoration: underline;
}
.option {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 7px 6px;
  border-radius: 6px;
  cursor: pointer;
  font-size: 13px;
}
.option:hover {
  background: color-mix(in srgb, var(--calligraphy) 8%, transparent);
}
.option input {
  accent-color: var(--calligraphy);
  cursor: pointer;
}
.option-name {
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.option-n,
.option-empty {
  font-size: 11px;
  color: var(--faint);
}
.option-empty {
  padding: 12px 6px;
}

/* 图纸缩略图选择 */
.paper-picker {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 8px;
  /* 图纸多时在内部滚动，别把下面的版面微调和生成按钮挤走 */
  max-height: 264px;
  overflow-y: auto;
  padding-right: 4px;
  scrollbar-width: thin;
  scrollbar-color: var(--line) transparent;
}
.paper-option {
  min-width: 0;
  padding: 6px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 5px;
  cursor: pointer;
  border: 1px solid var(--line);
  border-radius: 9px;
  background: transparent;
  transition: border-color 0.2s ease, background 0.2s ease;
}
.paper-option:hover {
  border-color: color-mix(in srgb, var(--calligraphy) 45%, var(--line));
}
.paper-option.active {
  border-color: var(--calligraphy);
  background: color-mix(in srgb, var(--calligraphy) 8%, transparent);
}
.paper-thumb {
  display: block;
  width: 100%;
  height: 46px;
  border-radius: 4px;
  background-color: #fbf8f1;
  background-size: cover;
  background-position: center;
  border: 1px solid rgba(191, 59, 47, 0.35);
}
.paper-thumb.default {
  background-color: #ffffff;
}
.paper-name {
  font-size: 10px;
  color: var(--muted);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  max-width: 100%;
}

/* 版面微调：扁平纯色滑块，无渐变无拟物 */
.ctl-tune {
  padding: 12px 13px 14px;
  border: 1px solid var(--line);
  border-radius: 10px;
  background: color-mix(in srgb, var(--surface-2) 30%, var(--surface));
}
.tune-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.tune-reset {
  font-family: var(--mono);
  font-size: 10px;
  letter-spacing: 0;
  color: var(--muted);
  background: none;
  border: none;
  padding: 2px 0;
  cursor: pointer;
  transition: color 0.18s ease;
}
.tune-reset:hover {
  color: var(--calligraphy-text);
}
.tune-sub {
  margin: 14px 0 8px;
  padding-bottom: 5px;
  border-bottom: 1px solid var(--line);
  font-size: 10px;
  letter-spacing: 1px;
  color: var(--faint);
}
.tune-sub-gap {
  margin-top: 16px;
}
.tune-row {
  display: flex;
  align-items: center;
  gap: 9px;
  margin-top: 7px;
}
.tune-name {
  flex: 0 0 48px;
  font-size: 11px;
  color: var(--muted);
}
.tune-row input[type='range'] {
  flex: 1 1 auto;
  min-width: 0;
  height: 4px;
  margin: 0;
  border-radius: 2px;
  background: linear-gradient(
    to right,
    var(--calligraphy) 0 var(--fill, 50%),
    color-mix(in srgb, var(--line) 80%, transparent) var(--fill, 50%) 100%
  );
  -webkit-appearance: none;
  appearance: none;
  cursor: pointer;
}
.tune-row input[type='range']::-webkit-slider-thumb {
  -webkit-appearance: none;
  appearance: none;
  width: 13px;
  height: 13px;
  border-radius: 50%;
  background: var(--calligraphy);
  border: 2px solid var(--surface);
  box-shadow: 0 0 0 1px var(--calligraphy);
}
.tune-row input[type='range']::-moz-range-thumb {
  width: 11px;
  height: 11px;
  border-radius: 50%;
  background: var(--calligraphy);
  border: 2px solid var(--surface);
  box-shadow: 0 0 0 1px var(--calligraphy);
}
.tune-val {
  flex: 0 0 34px;
  text-align: right;
  font-size: 11px;
  color: var(--muted);
  font-variant-numeric: tabular-nums;
}

.gen-btn {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 10px;
  width: 100%;
  height: 44px;
  font-size: 13px;
  font-weight: 600;
  letter-spacing: 1px;
  color: #fff;
  background: #b23b2e;
  border: 1px solid #a43327;
  border-radius: 10px;
  cursor: pointer;
  transition: background 0.2s ease, transform 0.2s ease;
}
.gen-btn:hover {
  background: #9d3025;
  transform: translateY(-2px);
}
.gen-btn .arrow {
  font-size: 15px;
  transition: transform 0.2s ease;
}
.gen-btn:hover .arrow {
  transform: translate(3px, -3px);
}
.panel-note {
  margin-top: 12px;
  font-size: 10px;
  color: var(--faint);
  line-height: 1.6;
}

/* ---------- 右：纸张舞台 ---------- */
.stage {
  min-width: 0;
}
.stage-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  min-height: 20px;
  margin-bottom: 12px;
  font-size: 12px;
  color: var(--muted);
}
.stats b {
  color: var(--calligraphy-text);
  font-size: 15px;
}
.miss,
.hint {
  color: var(--faint);
}
.replay {
  font-family: var(--mono);
  font-size: 11px;
  color: var(--faint);
  background: none;
  border: none;
  cursor: pointer;
}
.replay:hover {
  color: var(--calligraphy-text);
}
.stage-actions {
  display: flex;
  align-items: center;
  gap: 14px;
}
.export-btn {
  font-family: var(--mono);
  font-size: 11px;
  letter-spacing: 0.3px;
  padding: 5px 12px;
  border-radius: 999px;
  cursor: pointer;
  color: var(--calligraphy-text);
  border: 1px solid color-mix(in srgb, var(--calligraphy) 45%, var(--line));
  background: color-mix(in srgb, var(--calligraphy) 8%, transparent);
  transition: background 0.2s ease, border-color 0.2s ease;
}
.export-btn:hover:not(:disabled) {
  background: color-mix(in srgb, var(--calligraphy) 18%, transparent);
  border-color: var(--calligraphy);
}
.export-btn:disabled {
  opacity: 0.6;
  cursor: wait;
}
.paper-shell {
  display: flex;
  justify-content: center;
  padding: 22px;
  border: 1px solid var(--line);
  border-radius: 16px;
  background: color-mix(in srgb, var(--surface-2) 55%, var(--surface));
}
/* 纸：固定参考图的 942:1072 比例，白纸不随主题变色 */
.paper {
  position: relative;
  display: flex;
  flex-direction: column;
  width: 100%;
  min-width: min(100%, 620px);
  max-width: calc(var(--cols) * 100px + 80px);
  aspect-ratio: var(--paper-aspect, 210 / 297);
  /* 四边留白各自可调，按纸宽百分比；给图纸插画透气 */
  padding: var(--pad-top, 8%) var(--pad-right, 12%) var(--pad-bottom, 10%) var(--pad-left, 12%);
  background-color: #ffffff;
  box-shadow:
    0 2px 3px rgba(58, 40, 22, 0.06),
    0 18px 40px rgba(50, 34, 18, 0.16);
}
/* 选了图纸：铺满图片，不加任何格线 */
.paper.photo {
  background-image: var(--paper-url);
  background-size: cover;
  background-position: left center; /* 主体在左侧，多出的宽度切右边空白 */
  background-repeat: no-repeat;
}
.rules {
  display: flex;
  flex-direction: row-reverse; /* 右起第一列写在最右 */
  justify-content: flex-start; /* row-reverse 下起点在右：列从右往左排，剩余空间留在左边 */
  align-items: stretch;
  flex: 1 1 auto;
  min-height: 0;
  container-type: inline-size; /* 让列宽能用 cqw 按书写区宽度算 */
}
.rule {
  /* 列保持自然宽度，不强撑满纸：理想字格 112px，列多时缩到书写区均分宽度 */
  --cell-w: min(calc(112px * var(--font-scale, 1)), calc(100cqw / var(--cols, 8)));
  flex: 0 0 var(--cell-w);
  width: var(--cell-w);
  min-width: 0;
  display: flex;
  flex-direction: column;
  justify-content: flex-start; /* 每列从顶部起写，换行另起一列也顶格，不做垂直居中 */
}
/* 未生成时的空纸占位列仍铺满，保持空白宣纸的样子 */
.paper.blank .rule {
  flex: 1 1 0;
  width: auto;
}
.slot {
  /* 高度 = 列宽 与 书写区均分行高 取小，再乘字距倍率：
     长篇时列窄→行距自动紧；短句时列宽→但不撑破固定比例的纸 */
  flex: 0 0 auto;
  width: 100%;
  height: min(calc(var(--cell-w) * var(--gap-scale, 1)), calc(100% / var(--rows, 8) * var(--gap-scale, 1)));
  display: grid;
  place-items: center;
  animation: inkFly var(--fade) cubic-bezier(0.22, 1, 0.36, 1) both;
  animation-delay: var(--delay);
}
.glyph {
  width: min(calc(92% * var(--font-scale, 1)), calc(104px * var(--font-scale, 1)));
  height: min(calc(92% * var(--font-scale, 1)), calc(104px * var(--font-scale, 1)));
  background: #1c1b19;
  -webkit-mask-image: var(--mask);
  mask-image: var(--mask);
  -webkit-mask-size: contain;
  mask-size: contain;
  -webkit-mask-repeat: no-repeat;
  mask-repeat: no-repeat;
  -webkit-mask-position: center;
  mask-position: center;
}
/* 缺字：双钩空心字，像字帖描红格里的字样——和真字等大撑住版面，只有细边不上墨 */
.ghost {
  font-family: "Kaiti SC", "STKaiti", "KaiTi", "楷体", serif;
  /* 与真字同倍率：列宽×字号倍率，略小一线（0.88）以区分墨迹与占位 */
  font-size: min(calc(var(--cell-w) * 0.92 * var(--font-scale, 1) * 0.88), calc(104px * var(--font-scale, 1) * 0.88));
  line-height: 1;
  color: transparent;
  -webkit-text-stroke: 1px rgba(183, 166, 143, 0.55);
}
.paper-hint {
  position: absolute;
  inset: 0;
  display: grid;
  place-items: center;
  font-size: 12px;
  letter-spacing: 1px;
  color: #a49580;
  pointer-events: none;
}
.seal {
  position: absolute;
  right: 26px;
  bottom: 18px;
  width: 32px;
  height: 32px;
  display: grid;
  place-items: center;
  writing-mode: vertical-rl;
  font-size: 11px;
  letter-spacing: 1px;
  line-height: 1;
  color: #b23b2e;
  border: 2px solid #b23b2e;
  border-radius: 2px;
  opacity: 0.82;
  transform: rotate(-5deg);
}
@keyframes inkFly {
  from {
    opacity: 0;
    transform: translate(var(--dx), var(--dy)) rotate(var(--rot)) scale(0.72);
    filter: blur(2px);
  }
  to {
    opacity: 1;
    transform: none;
    filter: blur(0);
  }
}
@media (prefers-reduced-motion: reduce) {
  .slot {
    animation: none;
  }
}

@media (max-width: 1000px) {
  .studio {
    grid-template-columns: 1fr;
  }
  .panel {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 0 16px;
  }
  .panel-head,
  .panel-note {
    grid-column: 1 / -1;
  }
  .gen-btn {
    grid-column: 1 / -1;
  }
}
@media (max-width: 620px) {
  .panel {
    display: block;
  }
  .paper-shell {
    padding: 12px;
  }
}
</style>
