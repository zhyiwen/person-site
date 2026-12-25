---
title: 爱山东轻应用附件下载：API 与判断逻辑
date: 2026-12-25
category: tech
tags: [爱山东, 鸿蒙, JSSDK, 文件下载, 附件下载]
excerpt: 通用技术笔记，适用于爱山东 H5 轻应用在 iOS / Android / 鸿蒙上的文件下载实现。依据：爱山东 5.0 开放平台文档 + 鸿蒙专用 JSSDK 源码 + 真机实测。
---

> 通用技术笔记，适用于爱山东 H5 轻应用在 iOS / Android / 鸿蒙上的文件下载实现。
> 依据：爱山东 5.0 开放平台文档 + 鸿蒙专用 JSSDK 源码 + 真机实测。

---

## 一、可用 API 清单

### 1.1 爱山东 JSSDK（通用）

| API | 参数 | 说明 |
|---|---|---|
| `lightAppJssdk.download.downloadFiles` | `{ filePath, success, fail }` | APP 端私有。原生下载，**`filePath` 必须是公网真实互联网地址，证书必须安全**，不能带 `?` 参数、不能含中文 |
| `lightAppJssdk.download.downloadBase64Files` | `{ fileData, fileName, success, fail }` | APP 端私有。传**纯 base64**（不含 `data:...;base64,` 前缀）由原生保存，**不传 URL**，不受公网地址/证书限制 |

### 1.2 鸿蒙专用 JSSDK

鸿蒙加载独立的 `jssdk/harmonyjs/indexnew.js` + `harmonyOS.js`，除上述两个外还提供：

| API | 底层插件 | 参数 | 通信方式 |
|---|---|---|---|
| `download.downloadFiles` | `DownloadPlugin` | `{ filePath }` | `hmosHandler.runCommand()` → `messagePort.postMessage()` |
| `download.downloadBase64Files` | `CDVDownload` | `{ fileData, fileName }` | 同上 |
| `fileCenterDownload.download` | `FileCenterDownloadPlugin` | `{ url, saveas }` | 同上 |

原生回执格式为 `收到回调`（JSON 字符串含 `callbackId` / `result` / `data`）。若 `messagePort` 已建立但无回执，原生层既不 `success` 也不 `fail`，`runCommand` 每 100ms 无限重试 → 调用表现为「点了没反应」。

### 1.3 Web 标准 API

| API | 前提 | 说明 |
|---|---|---|
| `window.showSaveFilePicker({ suggestedName })` | **HTTPS 安全上下文**（`isSecureContext === true`） | File System Access API，可拉起系统文件管理「选择路径」面板；`handle.createWritable()` → `write(blob)` → `close()`。用户取消抛 `AbortError`。**注意**：鸿蒙 ArkWeb 若未把该调用映射到 `documentViewPicker.save()`，会先弹默认的「选择上传（图库/拍照或录像/文件）」弹窗，点「文件」后才进入「选择路径」 |
| `<a download>` | 无 | Android 正常下载；**iOS 被系统转为附件预览（QuickLook）**；鸿蒙 ArkWeb 可能直接吞掉下载事件 |
| `window.open(url, '_blank')` | 可能被 WebView 拦截 | 打开完整文件 URL，交给系统下载器 |
| `window.location.href = url` | 无 | 当前窗口跳转，覆盖 SPA，仅作最后兜底 |

### 1.4 官方平台约束（原文要点）

- **三端下载方式**：爱山东客户端 — `downloadFiles` / `downloadBase64Files` / `a` 标签（安卓下载，iOS 预览）；微信小程序 — `media.savePhoto`（仅预览 PDF/Word/Excel，需下载域名白名单）；支付宝小程序 — `media.savePhoto`（图片须 https 且证书安全、路径不带参数，或传 base64）。
- **鸿蒙系统判断**：`container = harmony`（官方口径）。
- **鸿蒙安全要求**：鸿蒙对安全要求严格，**报证书错误的不可以，需要 https 的安全的真实互联网地址**。

---

## 二、判断逻辑

### 2.1 决策树

```text
download({ url, name })
 │
 ├─ 1. 是否鸿蒙？  (container === 'harmony' || platform ∈ {ohos, harmony} || UA 含 HarmonyOS/OpenHarmony)
 │     └─ 是 → 1.1 downloadBase64Files(纯base64, name)   1800ms 超时
 │             └─ 1.2 downloadFiles(完整URL)              1800ms 超时
 │             └─ 1.3 showSaveFilePicker 可用？
 │                     ├─ 是 → fetch(url) → Blob → 系统文件管理面板保存
 │                     └─ 否 / 失败（用户取消除外）→ 1.4 window.open(完整URL)
 │                                                   └─ 被拦截 → location.href = 完整URL
 │
 ├─ 2. JSSDK 是否就绪 且 download.downloadFiles 存在 且 非 Android？
 │     └─ 是 → downloadFiles(完整URL)
 │           （不弹 toast；失败绝不回退 a[download]）
 │
 └─ 3. 其他（Android / 普通浏览器 / 无 JSSDK）
       └─ a[download]（href 用完整绝对 URL）
```

### 2.2 判定顺序的四个硬规则

1. **鸿蒙必须排在最前**：纯血鸿蒙 UA 不含 `Android`，若先做「非 Android → 原生」判断，会被当成 iOS 送进 `downloadFiles`，而鸿蒙原生层可能不回调。
2. **鸿蒙分支内原生优先于 `showSaveFilePicker`**：原生接口直调系统 FilePicker.save，一步弹「选择路径」；`showSaveFilePicker` 在当前鸿蒙容器中会先弹 ArkWeb 默认「选择上传」，多一步操作。原生不回调时必须靠超时切下一方案，不能一直等。
3. **不能用编译期环境变量判断「是否在爱山东环境」**：本地起服务、扫码在爱山东客户端调试是常态，环境变量仍为本地值。判断依据必须是**运行时的 JSSDK 实际能力**（`window.lightAppJssdk.download.downloadFiles` 是否为函数）。
4. **iOS 原生分支失败绝不回退 `a[download]`**：一旦回退，WKWebView 会导航到文件地址进入附件预览，顶掉 SPA，退回后路由栈错乱、页面坏掉并自动刷新。

### 2.3 各端行为对照

| 系统 / 上下文 | 命中分支 | 表现 |
|---|---|---|
| 鸿蒙 + `CDVDownload` 插件可用 | 原生 `downloadBase64Files` | 一步弹「选择路径」保存 ✅ |
| 鸿蒙 + 公网安全 HTTPS 地址 | 原生 `downloadFiles` | 一步弹「选择路径」保存 ✅ |
| 鸿蒙 + 原生均不回调 + HTTPS 安全上下文 | `showSaveFilePicker` | 「选择上传」→「选择路径」两屏流程 |
| 鸿蒙 + 以上均不可用 | `window.open` → `location.href` | 跳浏览器下载 |
| iOS + JSSDK 就绪 | 原生 `downloadFiles` | 唤起系统文件选择器保存 |
| Android | `a[download]` | 标准下载 |
| 普通桌面浏览器 / 无 JSSDK | `a[download]` | 浏览器下载 |

---

## 三、可复用实现

```javascript
/** 是否鸿蒙：官方 container 优先，platform / UA 兜底 */
function isHarmony() {
  const q = typeof location !== 'undefined' ? new URLSearchParams(location.search) : null;
  if (q && q.get('container') === 'harmony') return true;
  try {
    const p = uni.getSystemInfoSync().platform;
    if (p === 'ohos' || p === 'harmony') return true;
  } catch (e) {}
  return /HarmonyOS|OpenHarmony/i.test(navigator.userAgent || '');
}

/** 是否 Android */
function isAndroid() {
  try {
    if (uni.getSystemInfoSync().platform === 'android') return true;
  } catch (e) {}
  return /Android/i.test(navigator.userAgent || '');
}

/**
 * 相对路径 → 完整绝对 URL
 * 以当前文档所在目录为基准，不能用 location.origin（子路径部署会 404）
 */
function toAbsoluteUrl(url) {
  if (!url || /^https?:\/\//i.test(url)) return url || '';
  const pageUrl = location.href.split(/[?#]/)[0];
  const base = /\/$/.test(pageUrl) ? pageUrl : pageUrl.replace(/\/[^/]+$/, '/');
  return new URL(url.replace(/^\/+/, ''), base).href;
}

const getDownloadSdk = () => window.lightAppJssdk && window.lightAppJssdk.download;

/** 原生 API Promise 化 */
function callNativeDownload(method, params) {
  return new Promise((resolve, reject) => {
    const dl = getDownloadSdk();
    if (!dl || typeof dl[method] !== 'function') {
      reject(new Error('爱山东 JSSDK 未就绪'));
      return;
    }
    dl[method]({ ...params, success: resolve, fail: reject });
  });
}

/** ArrayBuffer → 纯 base64（分片转换，避免大文件爆栈） */
function arrayBufferToBase64(buffer) {
  const bytes = new Uint8Array(buffer);
  let binary = '';
  for (let i = 0; i < bytes.length; i += 0x8000) {
    binary += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
  }
  return btoa(binary);
}

/** 原生不回调时必须超时切下一方案 */
function withTimeout(promise, ms = 1800) {
  return Promise.race([
    promise,
    new Promise((_, reject) => setTimeout(() => reject(new Error('原生下载无回调')), ms)),
  ]);
}

/** 鸿蒙分支：原生优先（一步保存）→ Web FilePicker → 打开原文件地址 */
async function downloadHarmony(url, name) {
  const fullUrl = toAbsoluteUrl(url);
  const dl = getDownloadSdk();

  // 1. 原生 base64：不依赖公网 URL / 证书
  if (dl && typeof dl.downloadBase64Files === 'function') {
    try {
      const res = await fetch(fullUrl);
      if (!res.ok) throw new Error('HTTP ' + res.status);
      const base64 = arrayBufferToBase64(await res.arrayBuffer());
      await withTimeout(callNativeDownload('downloadBase64Files', { fileData: base64, fileName: name }));
      return;
    } catch (e) {}
  }

  // 2. 原生 URL：需公网安全 HTTPS 地址
  if (dl && typeof dl.downloadFiles === 'function') {
    try {
      await withTimeout(callNativeDownload('downloadFiles', { filePath: fullUrl }));
      return;
    } catch (e) {}
  }

  // 3. Web FilePicker（当前鸿蒙容器会多一步「选择上传」）
  if (typeof window.showSaveFilePicker === 'function') {
    try {
      const res = await fetch(fullUrl);
      if (!res.ok) throw new Error('HTTP ' + res.status);
      const blob = await res.blob();
      const handle = await window.showSaveFilePicker({ suggestedName: name });
      const writable = await handle.createWritable();
      await writable.write(blob);
      await writable.close();
      return;
    } catch (e) {
      if (e && e.name === 'AbortError') return; // 用户主动取消，不做降级
    }
  }

  // 4. 打开完整文件地址
  const win = window.open(fullUrl, '_blank');
  if (!win) window.location.href = fullUrl;
}

/** 统一入口 */
function downloadAttachment({ url, name }) {
  if (!url) return;
  const fullUrl = toAbsoluteUrl(url);

  if (isHarmony()) {
    downloadHarmony(fullUrl, name);
    return;
  }

  if (getDownloadSdk() && typeof getDownloadSdk().downloadFiles === 'function' && !isAndroid()) {
    // 失败静默，绝不回退 a[download]
    callNativeDownload('downloadFiles', { filePath: fullUrl }).catch(() => {});
    return;
  }

  const a = document.createElement('a');
  a.href = fullUrl;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
}
```

---

## 四、关键约束速记

| 约束 | 原因 |
|---|---|
| 文件路径用英文、不带 `?` 参数 | `downloadFiles` 不接受中文格式与问号拼接；原生保存路径中文易出问题 |
| 地址用 `toAbsoluteUrl()` 而非 `origin + path` | 子路径部署时根路径 404，原生会把 404 页面存成目标后缀文件，表现为「下载下来打不开」 |
| 原生分支不回退 `a[download]` | iOS 会进附件预览顶坏 SPA |
| 下载过程不弹业务 toast | 原生 API 自带系统提示 |
| 非安全上下文（HTTP / 证书过期 HTTPS）下 `showSaveFilePicker` 不可用 | `isSecureContext === false`；证书过期时对原生下载同样不合规 |
| 鸿蒙要原生优先于 `showSaveFilePicker` | Web API 可能被 ArkWeb 转成 `onShowFileSelector` 默认「选择上传」弹窗，多一步操作；原生路径直调 FilePicker.save |
| 原生不回调必须加超时 | 鸿蒙 `messagePort` 无回执时 Promise 永远 pending，不加超时会卡死下载链路 |
| 微信小程序只支持预览 Office 附件 | 需申请下载域名白名单，图片才支持网络地址下载 |

---

## 五、无法唤起系统文件管理时的排查顺序

1. **看 `isSecureContext`**：`false` → 证书无效或 HTTP，`showSaveFilePicker` 与原生 `downloadFiles` 均不可用。
2. **看 URL 合规性**：是否公网真实地址、证书是否可信、是否含中文或 `?`。
3. **看 `messagePort` 回执**：`__init_jssdk_port__` 已建立但无「收到回调」→ 原生插件不响应，前端改 JS 无解，需平台侧确认鸿蒙下载权限 / JSBridge 白名单，或确认宿主是原生 App 还是 H5 轻应用。
4. **绕开 URL 限制的方案**：`downloadBase64Files({ fileData, fileName })` 传纯 base64，无需公网地址、无需校验证书；但仍走 `messagePort`，依赖 `CDVDownload` 插件可用。文件较小时也可把 base64 直接内联为 JS 常量，连 fetch 都省掉。
5. **多了「选择上传」弹窗**：说明落到了 `showSaveFilePicker` 兜底分支，原生两步均未成功（看日志有无 `下载Base64Files 保存成功` / `downloadFiles 保存成功`）。要彻底省掉这一步，需宿主 App 在 `onShowFileSelector` 中识别保存请求并直调 `documentViewPicker.save()`（ArkWeb API 23+ 支持 `getSuggestedName()`），H5 侧无法通过 option 参数规避。
