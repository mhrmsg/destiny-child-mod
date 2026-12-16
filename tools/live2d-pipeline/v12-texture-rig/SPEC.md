# 性转 Live2D 执行规格书 v1（贴图空间重绘路线）

> **给执行 Agent：** 这是一份可以直接执行的规格书。请严格按 Phase 顺序推进，每个 Phase 结束时停下来，向用户提交「交付物 + 验收报告」，用户确认后才能进入下一个 Phase。
> 标杆模型：`c132_02`（唯美_麦道斯）
> 原模：`d:\code\workspace\gemini\dc_client_files\com.NextFloor.DestinyChild\files\asset\character\c132_02.pck.orig`（**只读，永远不改**）
> 工作目录：`d:\code\workspace\gemini\dc_bespoke_workshop\06_贴图空间重绘方案\`
> 已有可复用代码：
> - `dc_model_viewer\moc_renderer.py`：`read_pck_entries`、`pack_pck_uncompressed`、`parse_moc_drawables`（tris/uvs/关键帧），以及 `_render_via_cubism21_webgl`（真 Cubism 2.1 运行时 + `getTransformedPoints()`）
> - `05_...\nativerig_v5_rebinder.py`：`pack_ddtexture_v10`（新增 drawable，**只在 Phase 5 用**）

---

## 0. 总原则（违反任何一条，当前产出作废）

1. **网格拓扑、UV、变形器、层序、参数、`.mtn` 一律不改**（Phase 5 胸部除外）。所有外观变化都只发生在**贴图**里。
2. **禁止**：从整张 AI 图上用多边形或阈值切部件；用 `x <= 某值`、`y >= 某值` 这类硬编码坐标裁剪；把多个原版部件合并成一张大网格；借用 `PARAM_BODY_FALL` 或其他已有参数做胸部弹动；借用其他角色的贴图。
3. **收缩改贴图，扩张改网格**。任何一个图层的新 alpha 都必须 ⊆ 该图层的「网格覆盖 mask」，超出部分统一列入"孤儿像素报告"，不准悄悄丢弃，也不准悄悄挪网格。
4. **AI 每次只处理一个图层**，或者处理一张与图层像素对齐的整图（见 Phase 3 的"可见区回填法"）。
5. **一个 Phase 只改一类东西**。Phase 2 只改体型，Phase 3 只改画面细节，Phase 5 只改胸部。
6. **报告里禁止出现"100%"、"完美"、"彻底根治"之类的词**。每份报告必须附上指标 JSON 和对比拼图，并如实列出残留问题。
7. 后台进程最多 2 个，优先级设为低（用户在打游戏）。
8. 每个 Phase 开始前先 git commit 一次；产物按下文的目录结构存放。

```
06_贴图空间重绘方案/
  SPEC.md
  tools/            # 通用脚本（unwrap.py, reproject.py, warp.py, harness.py, ...）
  c132_02/
    p0_baseline/  p1_psd/  p2_slim/  p3_repaint/  p4_atlas/  p5_bust/  reports/
```

---

## Phase 0　冻结与基线

**步骤**
1. 停掉所有 v4~v8 后台任务；把当前游戏目录里的 `c132_02.pck` 备份为 `c132_02.pck.v8_backup`，然后用 `.orig` 覆盖回去。
2. 用 `read_pck_entries` 解包 `.orig` → 不做任何修改 → `pack_pck_uncompressed` 重新打包为 `p0_baseline/c132_02_roundtrip.pck`。
3. 写 `tools/harness.py`（规格见 Phase 6），先只实现"渲染指定参数的姿态"。
4. 用 harness 分别渲染 `.orig` 和 roundtrip 的 20 个姿态。

**验收**：20 个姿态逐像素差异的最大值 ≤ 1（RGBA 0~255）。
**交付**：`reports/p0.json` + 一张对比拼图。

**同时给 `127.0.0.1:18765` 预览器加上诊断台（工作量小，收益大）**
- 单部件开关：可以单独显示（Solo）或隐藏（Hide）任意一个 drawable，用来一眼看出黑线、漏洞到底在哪一层。
- 参数滑块：列出 `.moc` 中全部参数，每个参数一个滑块，可以手动拖到任意姿态。
- 背景切换：品红、白、黑三种底色。
- 原版与新版左右同步对比：两边共用同一组参数和同一个动作。

---

## Phase 1　把图集展开成分层 PSD（整个方案的枢纽）

### 1.1 准备数据
- 在 Cubism 2.1 运行时里加载 `.orig`，**所有参数取 default**，不加载任何 motion，调用 `m.update()`。
- 对每个 drawable 记录：`id`、draw order、opacity（只做记录，展开时**忽略 opacity**）、`getTransformedPoints()`（画布坐标，单位与 `getCanvasWidth/Height` 一致）、index array。
- UV 用 `parse_moc_drawables` 读取，按 `id`、顶点数、index array 与运行时的 drawable 一一匹配；匹配不上的，在报告里列出。
- 产出 `p1_psd/parts_manifest.json`，每个部件一条：`{id, parent_deformer, tex_no, nv, nt, draw_order, rest_opacity, params_bound[], uv_bbox_px, canvas_bbox}`。

### 1.2 选择展开姿态
- 默认用 rest pose（所有参数取 default）。
- 如果某个 drawable 在 rest pose 下有退化三角形（画布面积 < 0.5 px²），或者三角形翻折（同一部件的三角形在画布上互相覆盖），就在它绑定的参数关键帧中挑一个"总面积最大且无翻折"的姿态作为该部件的展开姿态，并写进 manifest 的 `unwrap_pose` 字段。
- 典型情况：初始 opacity 为 0 的屈指层 `ARM_R_HAND_*`、特效层。

### 1.3 展开（atlas → canvas）
- 画布分辨率倍率 `s` 的选法：对所有三角形计算 `sqrt(UV 像素面积 / 画布面积)`，取第 95 百分位，再夹在 1~4 之间。目的是保证展开后的分辨率不低于图集纹素密度。
- 对每个部件的每个三角形，求仿射 `A: canvas → atlas_px`。在画布上逐像素做重心插值，到图集里**双线性**采样，输出：
  - `p1_psd/layers/{id}.png`：画布尺寸 × s，RGBA；
  - `p1_psd/coverage/{id}.png`：该部件**所有三角形的并集** mask（与 alpha 无关），这就是该层"允许作画的范围"。
- 同时生成：
  - `p1_psd/c132_02_layers.psd`：按 draw order 排列的分层 PSD，可以用 `pytoshop` 或 `psd-tools`；不行的话，退而求其次输出一组 PNG 加 `order.json`。
  - `p1_psd/atlas_owner.png`：图集上每个纹素属于哪个部件（按部件索引编码颜色）。**如果有多个部件共用同一块 UV，要在报告里列出**，后面回投时这几个部件必须保持一致。

### 1.4 往返自检（unwrap → reproject，不改任何东西）
- 用 Phase 4 的 `reproject.py` 把这些图层投回图集。
- 在 UV 覆盖区内，与原图集对比：要求 MAE ≤ 2，PSNR ≥ 40 dB。
- 把往返后的图集打包成 pck，再用 harness 跑 20 个姿态，与 `.orig` 对比：每个姿态的平均差异 ≤ 1.5，最大连通差异块 ≤ 4 px。

**交付**：PSD 文件、manifest、往返报告 `reports/p1.json`。
**用户验收点**：用户用 Krita 或 Photoshop 打开 PSD，确认每层都完整、关掉上层后下层被遮住的部分也画全了。

---

## Phase 2　只改体型（衣服、脸、手一笔不动）

### 2.1 形变场 W
- 在**画布坐标**中，用 20~40 个控制点定义形变：左右肩峰、腋下、胸侧、腰最细处、胯骨、颈根两侧、腕部、手掌，其余区域放锚定点固定不动。
- 插值方法：MLS 刚性变形或薄板样条，生成稠密的反向映射 `W⁻¹: canvas → canvas`。
- 默认幅度起点（以原画布宽度为基准，用户可以调）：肩宽 −8%，腰宽 −12%，颈宽 −20%，手掌整体缩放 0.85（以腕部为中心），胯 −3%。
- **硬约束**：
  - 全图 Jacobian 行列式 > 0.2，即不允许翻折；
  - 位移场梯度 ≤ 0.15 px/px，过渡要缓；
  - 眼、眉、嘴部件所在区域的位移 ≤ 1 px（眨眼和口型的对齐依赖原网格位置）；
  - 头部整体不动。

### 2.2 应用
- **同一个 W 作用于所有图层的像素**：`new_layer(x) = layer(W⁻¹(x))`，双线性采样，alpha 也一起变换。
- 每层检查 `new_alpha ⊆ coverage`。因为只是收缩，理论上应该恒成立；凡是越界的，记为孤儿像素并报告。
- 用 Phase 4 回投到图集 → 打包 → `p2_slim/c132_02_slim.pck`。

### 2.3 验收（全部用 Phase 6 的 harness）
- 漏底指标通过：`leak_new ≤ leak_orig + 20 px`，并且不存在 > 6 px 的新增漏底连通块。
- 输出原版和瘦身版的姿态对比拼图（品红底、白底、深底各一套）。
- 如果某个姿态漏了：**先减小那一处的形变量**，或者让那一片的位移场更平缓，然后重新生成。**不准用画笔去补洞。**

**交付**：瘦身版 pck（放进 viewer）、W 的控制点 JSON、`reports/p2.json`、对比拼图。
**用户验收点**：用户在 `127.0.0.1:18765` 里看动作。"穿原版衣服，变瘦了，动起来不漏"，这一关必须先通过。

---

## Phase 3　画面细节重绘（脸、手、胸型、内搭）：可见区回填法

**核心思想**：先让 AI 在「Phase 2 瘦身版的 rest pose 渲染图」上直接修改，这样生成的概念图与所有图层**天然像素对齐**。然后按"每个像素最上层是谁"把概念图的像素填回对应图层；被遮住的部分保留原画并做协调。

### 3.1 生成对齐的女版概念图
- 输入：`p2_slim` 的 rest pose 渲染图（画布 × s，品红底），以及原版对比图作为参考。
- 编辑 mask（OpenAI images/edits 中，mask 透明的地方表示可改）：只开放**脸部五官与下颌、颈、胸前区域、双手**。衣服、头发、裤子、翅膀、特效**全部锁定**。
- 模型：`gpt-image-2.5` 或更高；`size` 不低于画布 × s；只要 1 张，满意了再进行下一步。
- Prompt 模板（英文效果更稳定）：
  ```
  Edit only the masked regions of this Destiny Child Live2D character render.
  Convert to a female version of the SAME character: feminine face with same eye position and eye color,
  softer jaw, slender neck, slender female hands with the SAME finger pose, modest female chest
  that stays inside the existing torso silhouette. Keep the exact Korean mobile-game cel-shaded
  painting style, same line weight, same lighting direction, same palette.
  Do NOT change pose, outfit design, hair, silhouette outside the mask. No new textures, no extra details,
  no background. Background stays flat magenta #FF00FF.
  ```
- 生成后做检查：`|concept − slim_render|` 在 mask 外的平均差异必须 ≤ 3。不满足就重新生成，或者把 mask 外的像素强制还原为 slim_render。

### 3.2 可见区回填
- 用 rest pose 计算 `top_layer_map`：每个画布像素最上层可见的部件 id，按 draw order 计算，alpha > 0.5 才算可见。
- 对每个像素 p：如果 `concept[p] ≠ slim_render[p]`（差异超过阈值），就把 `concept[p]` 写入 `top_layer_map[p]` 对应的图层，并重新算这一层在 p 处的不透明度：
  - 概念图 p 处是背景（品红）→ 这个像素栈上**所有图层**都把 p 设为透明；
  - 概念图 p 处有画面，但原来是背景 → 这是"新增像素"，分配给 coverage 覆盖 p 的部件里 draw order 最高的那一个；没有任何部件覆盖 p 的，记为孤儿像素（处理见 Phase 5）。
- 回填区边缘做 3~6 px 羽化，与该层原有像素混合。

### 3.3 被遮挡区协调（逐层，单独显示该层时处理）
- 对每个被改过的图层，单独渲染这一层（相邻图层以 30% 不透明度作为上下文）。如果被遮挡部分与新画的可见部分在设计上衔接不上（比如被刘海盖住的男性额头和眉骨、被开衫盖住的内搭侧边），就只对**被遮挡区 ∩ coverage**做 inpaint，prompt 写"continue the painted part seamlessly, same style"。
- 手部图层（含所有手型变体，包括初始 opacity 为 0 的屈指层）：每一层单独放大 4 倍做 img2img，严格保持原 alpha 轮廓（只能往里收），完成后缩回原尺寸；腕根必须伸进袖口所在的区域。
- 眼部图层（瞳孔、眼白、上下眼皮、眉）：**不移动位置**，只做重绘或调色；闭眼态所用的图层也要同步改。
- 头发：保留原有的发缕图层，只做调色或细节重绘。**本阶段不加长头发**，加长属于 C 类。
- 可选工具：被遮挡区的补画也可以在 ComfyUI 里用本地 inpaint 完成。对于 AI 反复画不好的细节（五官、手指），直接把 Phase 1 导出的 PSD 用 Photoshop 2025 打开人工修，修完以 PSD 形式交回，再走 Phase 4 回投。

### 3.4 验收
- 回投 → 打包 → harness：漏底指标与 Phase 2 相同；另外检查每个手型、眨眼的全过程、张嘴的全过程。
- 孤儿像素报告：数量、位置截图。超过 0 个时，必须向用户说明打算怎么处理（缩回轮廓内，还是转入 Phase 5 扩网格）。

**交付**：概念图、回填后的 PSD、pck、`reports/p3.json`、对比拼图。

---

## Phase 4　回投图集（tools/reproject.py，Phase 1~3 共用）

- 对每个部件、每个三角形，求仿射 `B: atlas_px → canvas`。对图集中落在该三角形内的每个纹素，到图层里双线性采样，写回图集。
- 不属于任何三角形的图集纹素：保留原值。
- 共用同一块 UV 的多个部件：以 manifest 中指定的主部件为准，报告里注明。
- **边缘出血（消除黑线和白边）**：对 alpha < 255 的纹素，把 RGB 用最近的不透明像素颜色向外扩散 8 px，alpha 不变；然后检查是否存在预乘 alpha 被重复预乘的问题（运行时用的是 `UNPACK_PREMULTIPLY_ALPHA_WEBGL`，所以 PNG 必须存直通 alpha，不能存预乘后的值）。
- 可选：图集整体放大 2 倍。UV 是归一化坐标，不需要改。但要确认游戏客户端能接受这个尺寸。

---

## Phase 5　胸部（唯一允许改网格的阶段，用户批准后才能开始）

1. **先诊断**：把内搭胸口一带的纹理临时换成棋盘格，用 harness 慢慢扫 `PARAM_BODY_UPPER_Y/X`、`PARAM_BODY_ANGLE*` 等参数，录成 GIF，确认到底是哪个变形器、哪组关键帧在拉伸胸口。**没有证据之前，不准改 `B_CENTER.07`。**
2. **方案 a（优先）**：胸型控制在原 coverage 以内（Phase 3 已经做了），不改网格。
3. **方案 b（需要更大的胸或者需要弹动）**：
   - 用 `pack_ddtexture_v10` 新增 `D_BUST` 部件，用 8×8 左右的小网格，父级设为**与 `BODY_UPPER_INSIDE` 相同的变形器**，draw order 比内搭高 1、比开衫低。
   - 新增参数 `PARAM_BUST_Y`（取值 −1/0/1）。三个关键帧：−1 时上移 3 px 并纵向压缩 2%，+1 时下移 3 px 并纵向拉长 2%。
   - 内搭图层里被 `D_BUST` 盖住的区域，要补画底衬（肤色或衣料），保证弹动时不露洞。
   - 驱动方式：先查清游戏客户端会不会读 physics。会读就加一条 physics，由身体角度驱动 `PARAM_BUST_Y`；不会读就在每个 `.mtn` 里**只新增 `PARAM_BUST_Y` 这一条曲线**（用二阶弹簧根据身体参数的加速度计算），别的曲线一个字节都不动。
4. **验收**：棋盘格测试中胸部的纵横拉伸率 ≤ 3%；漏底指标同 Phase 2；衣摆曲线与原版逐帧一致（diff = 0）。

---

## Phase 6　自动验收器 tools/harness.py（Phase 0 就要开始写，后面一直用）

**姿态集**
- 枚举 `.moc` 里所有 `PARAM_*` 及其 min / default / max。
- 每个参数单独取 min 和 max，其余参数取 default，共 2N 个姿态。
- 分组两两组合：身体组 `BODY_*`、手臂组 `ARM_*`、头部组 `FACE_*`/`HEAD_*`/`HAIR_*`，组内参数两两取 min/max 组合。
- 每个 `.mtn` 均匀采样 30 帧，用 `MotionQueueManager` 推进到指定时间点。
- 运行时调用：`m.setParamFloat(id, v)` → `m.update()` → `m.draw()`。在现有 `_render_via_cubism21_webgl` 的基础上扩展为批量渲染（启动一次浏览器渲染所有姿态）。

**指标**（每个姿态都算，原版与新版对比）
- `leak`：轮廓内部的漏底像素数。做法：alpha > 0.5 的区域做 5 px 闭运算并填孔，得到实心轮廓；轮廓内 alpha < 0.9 的像素即为漏底。同时记录最大连通块的大小。
- `silhouette_shift`：新旧轮廓的对称差像素数（Phase 2 应该与形变场预期一致，Phase 3 应该接近 0）。
- `fringe`：在品红底上，轮廓边缘 2 px 内"品红色相偏移"的像素比例，用来检测黑边和白边。
- 通过条件：所有姿态满足 `leak_new ≤ leak_orig + 20` 且 `max_blob_new ≤ max(6, max_blob_orig)`；`fringe` 不高于原版 +0.5%。

**输出**
- `reports/pX.json`：每个姿态的指标、未通过的姿态列表。
- 对比拼图：左原版、右新版，三种底色各一张；未通过的姿态用红框标出，并放大 3 倍截取问题区域。

---

## 汇报模板（每个 Phase 结束时使用）

```
Phase X 完成情况：
- 改了什么：（一句话）
- 没改什么：（网格/UV/mtn 是否原样，附哈希对比）
- 指标：通过 a/b 个姿态；未通过的姿态列表与原因
- 孤儿像素：N 个（附截图）
- 已知残留问题：……
- 需要用户决定的事：……
- 文件：pck / PSD / 拼图 / json 路径
```

---

## 批量推广（c132_02 全部 Phase 通过并经用户确认之后）

1. 对 260 个模型自动分级：用 Phase 3.1 生成概念图后统计孤儿像素占比。< 0.3% 为 A 类，0.3~3% 为 B 类，> 3% 或者设计上需要露出原版被遮住的区域（敞开外套、裙子、露臂、加长头发）为 C 类。
2. A/B 类：Phase 1~4 加 harness 自动化，每批 10 个交给用户抽查。
3. C 类：单独列清单，每个模型都要和用户讨论新增哪些部件，不进入批量处理。新增部件需要的"隐藏像素"（比如敞开外套后露出的腰腹、裙摆后面的腿），可以借助 See-through 拆层或 inpaint 来生成；但部件本身仍然**挂到原模型的变形器树上**，不换成通用母版骨架，以保住原版动作。
4. 所有改动登记到现有的修改记录索引里。

---

## c132_02 的特别说明
用户之前看到的女版设计（开衫敞开、抹胸、露脐）属于 **C 类**。本规格书里 c132_02 **先按 A 类做：开衫保持合着，只改体型、脸、手，胸型控制在原轮廓内**。A 类版本通过后，再单独开一个 Phase C，讨论敞开造型需要新增哪些部件（露出的腰腹皮肤层、开衫内侧的衬里层等）。
