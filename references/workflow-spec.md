# fesilent科研skill 权威工作流规范

## 1. 端到端保真链

唯一正式链路为：

`输入与去字保真 → 追踪与原生样式保真 → Illustrator 播放与导出保真 → Canonical Canvas 自动验收`

最终对象必须可编辑，普通文字必须保持 live text。不得以 SVG raster wrapper、base64 图片或隐藏整图冒充矢量结果。任何模式均不得使用第三方 OCR/矢量化服务。

## 2. Canonical Canvas

第一次解码立即固化：原始宽高、EXIF 方向、DPI、ICC 配置及哈希、文件 SHA-256、解码后 canonical RGBA pixel hash、文字清单版本及哈希。后续去字、追踪、AI 坐标和 QA 全部映射回该画布；禁止重裁切、拉伸或更改长宽比。

像素不变量比较解码后的 canonical RGBA，而非 PNG 压缩字节。

## 3. 四种核心模式

- `flat-science`：纯色路径、线稿和扁平科研图，使用现有本地颜色区域追踪器及 JSON geometry cache。
- `native-illustrator`：先按语义对象生成轮廓、结构线、颜色区域、阴影、高光和细节，再用 Illustrator 原生 `PathItem`、`CompoundPathItem`、贝塞尔控制柄、渐变、透明度和混合模式绘制。最终场景与草稿/播放过程严格分离。
- `reference-fidelity`：允许并尽量保留渐变、透明度、纹理、细线、复杂颜色与分组，使用 Illustrator High Fidelity Photo Image Trace、Expand 和 native AI cache。
- `auto`：根据色彩基数、渐变面积、局部方差、纹理、alpha 和半透明证据路由；不确定时选忠实模式。

只有 `flat-science` 受纯白背景、纯色填充和避免纹理等风格约束。复刻参考图时不得用这些规则覆盖原图风格。

`native-illustrator` 只借鉴“先轮廓和结构线、再分层填色”的绘图方法，不得引入 PowerPoint COM、`BuildFreeform`、PPTX 对象或 Office 审计合同。照片、显微图和连续纹理不得强制进入该模式。

### 3.1 native-illustrator 场景

生产器输出 `illustrator-semantic-paths-1.0`，只包含最终对象：稳定 ID、semantic ID、role、唯一 paint order、`M/L/C/Z` 绝对路径、填充/描边、渐变、透明度、混合模式和推断来源。普通文字只来自本次文字清单。

编译器生成互相独立的 `illustrator-scene.json` 与 `illustrator-playback-plan.json`。前者不得包含草稿线；后者按“草稿轮廓 → 隐藏物化 → paint order → 轮廓 → 结构线 → 基础填色 → 阴影/高光 → 细节 → 清草稿 → 安全分组 → live text → audit”执行。物理分组仍须满足 paint order 连续、显式安全和 canonical 重绘不变。

## 4. 确定性去字

固定流程：`源图 → 逐个可见文字实例清单（重复文字也分别记录）→ glyph 蒙版/估算 glyph 蒙版 → 邻近漏字连通域补全 → 蒙版内本地修复 → cleaned.png 可读残字复核 → 蒙版外 canonical RGBA 不变量检查`。

候选去字图只能提供蒙版内像素，不能修改整图，且尺寸必须与 canonical canvas 完全一致；不允许通过缩放或拉伸对齐。文字清单只来自当前目标；无文字时必须为空。若文字遮住化学键或连接线，被遮挡真实像素在栅格图中不可恢复，必须用明确的结构规则或人工确认重建，并标记为推断。

## 5. flat-science 缓存

将完整去字图一次性送入 `vectorize_local.py`，恢复 live `<text>/<tspan>`，生成 Master SVG 并检查无 raster node。`prepare_geometry_cache.py` 只解析一次。geometry cache schema 4 只保存 render node 与 paint order，playback state schema 5 固化首批开始前的 artboard index/rect、scale 和 origin，独立 `playback-plan.json` 保存 20–50 个连续 atom 的技术批次；只有超复杂 atom 可单独处理。禁止按面积排序。断点续跑时画板变化必须报错，不能重新缩放后继续。

## 6. reference-fidelity 缓存

在临时 canonical-size Illustrator 文档中：

1. 放置去字图；
2. 使用本地化 High Fidelity Photo 预设；
3. Expand；
4. 断言无 raster、placed 或 plugin item；
5. 保存不可变临时 `.ai` native cache；
6. 生成轻量索引，记录对象/分组 ID、层级路径、bounds、checksum、批次与完成状态；
7. 从 native cache 把原生对象复制到目标文档；
8. 恢复 live text。

不得把忠实模式对象重新压成普通 JSON geometry cache。Image Trace 的 Transparency 主要处理透明背景；它不承诺完整恢复任意内部透明叠加、透明蒙版、水彩混合、mesh、pattern 或 live effect。最终是否合格由 canonical raster QA 判断。

技术播放批次、语义对象和 paint order 必须是三个独立维度。native index schema 2.0 在技术分批前记录每个 appearance-atomic render node；`semantic-scene.json` 记录逻辑对象、关系、成员和连续片段；`playback-plan.json` 只记录传输与恢复。技术批次不得成为最终用户看到的 Illustrator 分组。

## 7. 分层与合成

需要增强时按通道处理：黑色化学结构、连续色/水彩组织、箭头和边框、小颗粒、文字。每个对象或像素必须属于独占通道，或声明透明重叠，并记录 channel mask、z-order policy、overlap policy、seam tolerance、blend mode 和 opacity。合成顺序通过 canonical raster 误差校验，不假装从单张栅格图恢复真实原始图层。

语义归属综合 mask/边框包含率、质心、颜色或类型证据、邻近路径、paint-order 邻接及 appearance unit。所有 render node 必须唯一归属，或进入 `Shared_Elements` / 区域化 `Uncertain`。逻辑上同属一物体但 paint order 不连续时，仅通过 stable ID、note、tag 和语义编辑器关联；只有连续、无 appearance 风险且 canonical 重绘不变的片段才能物理成组。

## 8. 文字模型

文字清单 schema 2.0 使用 `TextFrame → runs[]`，并强制每个文字项声明 `coordinate_space`；旧 1.0 清单缺省按 pixel 解释。run 可记录 content、font/style、size、baselineShift、horizontalScale、verticalScale、fill、opacity 和 tracking。每个清单项（包括多行文字）必须只生成一个 live `TextFrame`。恢复前严格检查文字数量、内容、坐标、font/glyph；缓存验收必须拒绝缺失、重复、清单外文字框或内容不一致。文件系统只做 glyph 快速预检，Illustrator `app.textFonts` 是字体可用性的最终裁决。缺字或缺字体立即失败，禁止方框字符或静默字体回退。化学上下标、希腊字母和特殊符号逐项验证。

## 9. Illustrator 与署名

按照 SKILL.md 的启动规则自动准备可见的 Illustrator 和安全目标文档：未运行时自行启动；优先使用用户明确指定的目标，复刻测试未指定目标或没有文档时新建源图尺寸的独立 RGB 文档。保持一个 COM 连接，不得强制重启、关闭未保存文档或删除、隐藏、移动、覆盖已有对象。内容绘制前必须先在当前画板右下角创建可编辑文字 `小红书：费思量`；断点恢复按稳定对象名复用，且最终只出现一次。

## 10. QA

QA 与目标画板解耦：在临时文档/画板中以 canonical 尺寸和坐标复制生成组，用 Illustrator 自身渲染，导出后关闭临时文档。验收至少包含：

- canonical 尺寸完全一致；
- 无非预期 raster node；
- 文字、字体、glyph 和 runs 全部一致；
- 蒙版外 canonical RGBA 不变；
- 灰度/RGB SSIM、边缘召回率/精确率/F1、CIEDE2000 与可用时的 LPIPS；
- 使用 semantic scene 的 mask/bbox 分区域输出化学结构、箭头、膜、颗粒和文字指标；
- 语义路径覆盖率、唯一性、物理分组视觉不变量和隐藏/移动对象的区域外误伤率。

阈值分别使用扁平图、线稿图和水彩图基准校准。未指定已校准 profile 时，只对尺寸、像素不变量、文字和 raster contamination 等硬条件作强制判定。未达标必须明确失败，不得把忠实模式静默降级后仍声称通过。
