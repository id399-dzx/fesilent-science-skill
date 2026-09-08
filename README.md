科研绘图不再是高高在上。

# fesilent科研skill

一个面向 Adobe Illustrator 的本地科研绘图 Skill。它可以把参考图片重绘为可编辑的矢量图，在保留文字可编辑性的同时，提供高保真追踪、语义对象分组和 Canonical Canvas 自动验收。

## 主要能力

本地 `3.5.1-local-preview` 增加语义对象渐进播放，以及已绘制 SVG/原生 AI 的实验性缓存播放入口。符合条件的 SVG 单路径可先显示轮廓，再在同一对象上恢复填充；文字最后出现，复杂外观单元保持整体显示。离线测试通过，新增阶段仍待 Illustrator 实机渲染验收；不代表实现任意图片的自动语义重建或 1:1 材质复刻。
详见 [使用说明与边界](references/semantic-progressive-playback.md)。该入口不是 JPG 自动矢量化器；
传输保真不等于原图材质保真。当前真实 Illustrator 缓存播放验证尚未完成，不宣称 1:1。

- 在当前打开的 Illustrator 文档中绘制，不覆盖已有内容。
- 支持扁平科研图、线稿以及水彩、渐变、透明叠加等复杂参考图。
- 文字保持为 Illustrator Live Text，支持上下标、希腊字母、混合字号和基线偏移。
- 根据目标图的语义标注组织面板、细胞、组织、箭头等对象，方便选择、隐藏、移动和继续编辑；标注仍需要视觉识别与复核，不是无需检查的全自动分割。
- 支持“像人工绘图一样”的 Illustrator 原生生产方式：先呈现物体轮廓和结构线，再对同一批语义路径分层填色、添加渐变、阴影、高光和细节。
- 使用独立 Canonical Canvas 做尺寸、文字、边缘、色差和结构一致性检查。
- 支持显式开启的安全混合模式：纹理底图使用高保真描摹，规则前景使用透明矢量覆盖，文字保持 Live Text。
- 为每个语义对象生成组件渲染计划，并输出不会自动执行的局部纠偏建议。
- 使用统一任务状态与 SHA-256 工件账本绑定输入、最终 AI、QA 渲染和报告，支持失败恢复。
- 图片处理、追踪、缓存与 QA 全程在本地完成，不上传第三方矢量化或 OCR 服务。

## 运行环境

### 人工式绘制：当前能力边界

新增“已复核的结构标注 → 平滑贝塞尔路径 → Illustrator 原生描线、填色与分层高光”生产器。
它不按颜色拆碎片，膜、嵴线和颗粒可作为有意义的对象编辑。可在提示中明确：

> 使用 native-illustrator，先分析物体轮廓和内部结构线，再分层填色；保留原始画布，验证局部隐藏、移动和改色。

目前不能承诺自动 1:1 还原水彩、透明玻璃或三维渲染质感。少量可编辑路径的精修重绘，
与像素级参考图保真是两个不同目标。结构/编辑测试通过，不等于视觉相似度通过。
完整使用流程见 [原生绘制说明](references/native-illustrator.md)。

材质取色现在支持可选 `-MaterialPlan`：在复核过的局部区域中采样原图颜色，生成按原图坐标放置的 Illustrator 原生渐变，而不是凭空挑选填充色。轮廓和叠放顺序保持不变，无需商业插件授权。当前只支持局部一维颜色变化，不等于恢复玻璃折射、水彩纹理或真实透明材质；详细边界与参数见 [材质取样说明](references/material-fidelity.md)。

### 环境要求

- Windows 10/11 x64
- PowerShell 5.1 或更高版本
- Python 3.11–3.14
- Adobe Illustrator 2026（30.x，推荐）
- Adobe Illustrator 2023（27.x，仅作为 `flat-science` 模式的兼容回退）

## 安装

### 方法一：Git 克隆

将仓库克隆到 Codex 的 Skills 目录：

```powershell
git clone https://github.com/id399-dzx/fesilent-science-skill.git "$env:USERPROFILE\.codex\skills\fesilent-science-skill"
```

### 方法二：下载 ZIP

1. 点击仓库页面的 `Code` → `Download ZIP`。
2. 解压后，将文件夹命名为 `fesilent-science-skill`。
3. 把该文件夹放入 `%USERPROFILE%\.codex\skills\`。
4. 重新打开 Codex，使 Skill 被发现。

首次使用前安装本地依赖：

```powershell
cd "$env:USERPROFILE\.codex\skills\fesilent-science-skill"
powershell -ExecutionPolicy Bypass -File .\scripts\setup_local.ps1
```

检查运行环境：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\doctor-local.ps1 -RequireIllustratorOpen
```

高保真任务可追加 `-RequireReferenceFidelity`。

Illustrator 或运行脚本升级后，可显式运行临时文档 canary：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\doctor-local.ps1 -RequireIllustratorOpen -RunProductionCanary
```

## 快速使用

1. 打开 Adobe Illustrator 2026，并打开需要接收图稿的目标文档。
2. 在 Codex 中上传或指定参考图片。
3. 直接输入：

```text
调用 fesilent科研skill 绘制这张图
```

4. 绘制过程中保持 Illustrator 和目标文档打开。
5. 完成后检查生成的 `.ai`、预览图、语义场景文件和 QA 报告。

每次绘制开始时，Skill 会先在右下角创建可编辑文字 `小红书：费思量`，再绘制正文内容。

## 五种绘制模式

| 模式 | 适用内容 | 处理方式 |
| --- | --- | --- |
| `auto` | 不确定参考图类型时 | 自动检测颜色、渐变、纹理、透明度和细线；不确定时优先高保真模式 |
| `flat-science` | 扁平科研图、纯色图标、规则线稿 | 本地矢量化并生成 JSON geometry cache |
| `native-illustrator` | 动物、细胞、组织、器官和机制图，需要对象级编辑 | 语义轮廓与结构线 → Illustrator 贝塞尔路径 → 分层填色、渐变、阴影、高光和安全分组 |
| `reference-fidelity` | 水彩、渐变、半透明、纹理、密集颗粒 | Illustrator 高保真 Image Trace、Expand 和原生 `.ai` 缓存 |
| `hybrid-overlay` | 纹理背景之上叠加规则矢量与文字 | 显式 `-EnableHybrid`，互斥遮罩、双引擎同坐标合成和联合 QA |

一般使用 `auto` 即可。复刻水彩、半透明或复杂科研插图时，也可以明确要求：

```text
调用 fesilent科研skill，以 reference-fidelity 模式重绘这张参考图。
```

如果希望获得真正按图意拆分的原生对象，可以要求：

```text
调用 fesilent科研skill，以 native-illustrator 模式按“轮廓、结构线、填色、阴影和细节”重绘这张图。
```

该模式借鉴人工分阶段绘图的方法，但底层完全使用 Adobe Illustrator 的 `PathItem`、`CompoundPathItem`、贝塞尔控制柄、渐变和 Live Text；不包含 PowerPoint COM、`BuildFreeform` 或 PPTX 运行代码。照片、显微图和连续纹理仍会保留在 `reference-fidelity` 路线。

## 语义对象编辑

高保真模式会生成 `semantic-scene.json`，把技术播放批次与用户可编辑对象分离。可以通过稳定的语义 ID 操作同一对象的全部安全片段：

```powershell
.\scripts\semantic-editor.ps1 -Action List
.\scripts\semantic-editor.ps1 -Action Select -SemanticObjectId panel_b.main_cell
.\scripts\semantic-editor.ps1 -Action Hide -SemanticObjectId panel_a.mouse
.\scripts\semantic-editor.ps1 -Action Move -SemanticObjectId panel_b.main_cell -Dx 20 -Dy 0
```

支持 `List`、`Select`、`Hide`、`Show`、`Lock`、`Unlock` 和 `Move`。

## 本地脚本运行

需要手动调用完整流程时：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\run_from_image.ps1 `
  -InputImage "参考图路径" `
  -OutputRoot "输出目录" `
  -TextManifest "文字清单.json" `
  -SemanticManifest "语义对象清单.json" `
  -Mode auto
```

`native-illustrator` 需要由本次参考图生成的语义路径生产清单：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\run_from_image.ps1 `
  -InputImage "参考图路径" -OutputRoot "输出目录" `
  -TextManifest "文字清单.json" -SemanticManifest "语义对象清单.json" `
  -NativeSceneManifest "producer-paths.json" -Mode native-illustrator
```

生产清单只描述最终路径，草稿轮廓和“先线后色”的播放过程由编译器单独生成，避免最终场景混入辅助线。详细合同见 `references/native-illustrator.md`。

只有语义清单明确提供 renderer、paint_order 和 mask 时才能开启混合执行：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\run_from_image.ps1 `
  -InputImage "参考图路径" -OutputRoot "输出目录" `
  -SemanticManifest "语义对象清单.json" -Mode auto -EnableHybrid
```

失败后用相同源图、模式、混合开关和原任务目录追加 `-ResumeJob "输出目录\shibielujingN"`。

文字清单和语义对象清单必须来自本次目标图。没有文字时应使用空文字清单，不能复用其他图片的标签。相同文字在不同位置出现时也必须分别记录。schema 2.0 的每个文字项必须明确填写 `coordinate_space`；候选去字图必须与原图尺寸完全一致。

文字不会参与 Image Trace。程序先生成 glyph 级文字排除蒙版（只有 bbox 时会估算逐字 glyph 区域并补捉邻近漏字），再对去字图追踪，最后用 Illustrator 实时文字恢复。每个清单项，包括多行标签，只允许生成一个 `TextFrame`；缺失、重复、清单外文字框或内容不一致都会直接失败。正式追踪前仍需按原始尺寸检查 `cleaned.png`，任何可读残字都表示文字清单或蒙版不完整。

## 输出与验收

典型输出包括：

- 可编辑 Illustrator `.ai` 文件
- Canonical 尺寸预览 PNG
- `semantic-scene.json`
- `playback-plan.json`
- `channel-plan.json`、`job-state.json`、`artifact-ledger.json` 和 `correction-plan.json`
- `text-core-mask.png`、`text-knockout-report.json` 和 `live-text-report.json`
- 文字、glyph 预检和 Illustrator `app.textFonts` 最终字体校验结果
- 灰度/RGB SSIM、边缘召回率/精确率/F1、CIEDE2000、语义分区和可选 LPIPS 报告
- 代表性语义对象隐藏测试及区域外误伤报告

Skill 会保持源图宽高、长宽比和坐标系，不重新裁切。若硬性不变量或设定的质量阈值未通过，任务会明确返回失败，不会静默降级。

## 使用边界

- Image Trace 能保留大量原生样式，但不能保证从单张栅格图恢复真实原始图层。
- `native-illustrator` 的质量取决于语义分割、轮廓补全和贝塞尔拟合；无法可靠路径化的照片或连续纹理不会被伪装成手绘语义对象。
- 被文字遮挡的化学键、连接线或结构像素已经丢失时，只能通过结构规则或人工判断重建。
- 高保真结果以 Canonical Raster QA 为准，不能仅凭“已转为路径”判断成功。
- 公开使用或二次发布参考图片前，请自行确认图片版权和授权范围。

## 联系方式

- 联系人：费思量
- 小红书号：`303191645`
- 扫描下方二维码，可在小红书找到我。

![费思量的小红书二维码](assets/xiaohongshu-contact.jpg)
