# 05 · Al2d-DC21 真多部件动态 Live2D 编译与人偶动效工作流

本工程在深度吸收开源项目 **[Al2d](https://github.com/handsomepwy/Al2d)**（`artprep.py` 自动拆层修补 / `rigkit.py` 测量式眨眼与头部转面配方）核心思想的基础上，结合 **GPT-6.2-Astra** 针对《天命之子 Destiny Child》引擎底层 **Cubism 2.1 二进制 `.moc` + `.mtn` + `physics.json`** 的联合架构设计，实现了一套**零第三方重依赖（仅需 `numpy` + `Pillow`）、全自动拆层补全并编译真多部件可动骨骼**的端到端管线。

---

## 一、 为什么单图网格微动不够？Al2d-DC21 解决了什么核心痛点

| 维度 | 旧版单图微动 (`D_PSD.00` 单层网格) | **Al2d-DC21 真多部件动态管线 (`al2d_dc21_pipeline.py`)** |
| :--- | :--- | :--- |
| **图层与部件数** | 仅 1 张整图网格做轻微呼吸拉伸 | **9 个独立语义部件岛**（下装/披风、呼吸胸腔/胸摇、左臂、右臂+武器、3D头部、左闭合上眼睑+睫毛、右闭合上眼睑+睫毛、左发束/翼、右发束/刘海）全部独立打包至 `1024×1024` 贴图集 |
| **眨眼表现** | 无法眨眼（死鱼眼） | 自动采样面部肤色与眼线弧度，程序化合成**同肤色上眼皮遮罩 + 弯曲闭眼睫毛层**（复刻 `Al2d` `build_eyelids`），待机时真实单眨/双眨闭合 |
| **遮挡撕裂防护** | 四肢/头发无法独立大幅摆动 | 内置**形态学开运算去噪 + 迭代材质外扩补底（Underpainting）+ 4px 透明边缘 RGB 溢色（Bleed）**，转头/挥臂绝不漏白边或黑缝 |
| **骨骼变形器层级** | 仅根骨骼平移 | 同时驱动 **8 个变形器 (`B_PSD.00..08`) + 6 组多关键帧网格 (`D_PSD.00..05`)**：左右肩刚体旋转轴 (`ARM_A`)、前臂与武器挥砍弯曲 (`ARM_B`)、3D 球面转头与点头 (`ACC_X/Y`)、发丝二次曲线摆动 (`HAIR_X/Y`) + `physics.json` 物理弹簧惯性 |
| **Q 版人偶尺寸与动作** | 画布占比仅 ~35%，且仅单轴微移，显得极小且不动 | Q 版人偶使用 `world_h = 1180` 满屏校准，同时内置 30fps **`attack.mtn`（点开人偶弹窗时的跳跃挥武展示动作）** 与 **`idle.mtn`（大幅呼吸弹跳+眨眼+摆臂循环）** |

---

## 二、 核心文件与快速调用方式

- **`al2d_dc21_pipeline.py`**：核心多部件拆层、补底、纹理打包、Cubism 2.1 `.moc` 多通道编译与 30fps 多轨动作生成器（已直接接入 `http://127.0.0.1:18765` 校验工作台后台，上传任意立绘或调用 GPT 重绘时自动编译为 9 部件动态 `.pck`！）。
- **`output_models/`**：已编译产出的多部件动态 `.pck` 成品与待审候选包。
- **`Al2d_DC21_多部件眨眼与摆动实测对比图.png`**：自动渲染的四联实测看板（`[1] 睁眼待机` | `[2] 真实闭眼眨眼` | `[3] 3D转头+摆发+挥武网格线` | `[4] 9部件拆层贴图集`）。

### Python 一行调用示例

```python
from PIL import Image
import al2d_dc21_pipeline as al2d

CLIENT_FILES = r"d:\code\workspace\gemini\dc_client_files\com.NextFloor.DestinyChild\files"

# 1. 编译全身角色 / 皮肤为 9 部件动态 Live2D .pck
im = Image.open("my_character_cel_shaded.png")
pck_bytes = al2d.build_al2d_dc21_pck_bytes(
    target_pck_path=f"{CLIENT_FILES}/asset/character/c481_00.pck",
    source_im=im,
    client_files_dir=CLIENT_FILES,
    is_chibi_puppet=False,
)
open("output_models/c481_00.pck", "wb").write(pck_bytes)

# 2. 编译传说/史诗 Q 版动态人偶 (xc*_10 / xm*_10) — 自动满屏比例 + Attack 跳跃展示 + Idle 眨眼摇摆
im_chibi = Image.open("my_chibi_puppet.png")
puppet_pck = al2d.build_al2d_dc21_pck_bytes(
    target_pck_path=f"{CLIENT_FILES}/asset/character/xc051_10.pck",
    source_im=im_chibi,
    client_files_dir=CLIENT_FILES,
    is_chibi_puppet=True,
)
open("output_models/xc051_10.pck", "wb").write(puppet_pck)
```

---

## 三、 在 `http://127.0.0.1:18765/` 实时检验与一键恢复原版

1. 打开 `http://127.0.0.1:18765/`：
   - 顶部支持切换 **`动作0 (待机/Attack)` / `动作1 (Idle/互动)`** 以及切换查看 **`拆层贴图集 Atlas (tex_0)`**。
   - 左侧支持按 **骨骼品质（`★ Al2d-DC21 真多部件动态` / `原生多部件` / `旧单图微动`）**、**跨角色重复皮肤组**、**动态人偶 (`xc*_10`)**、**真正已改 / 原版未动** 精准筛选。
2. 点击 **【↩️ 恢复原版】** 时，系统会将 `.orig` 完整还原回 `.pck` 并自动删除残留 `.orig` 备份与缓存，**立即彻底消除「已改」标签**（同时支持 `char:` 角色/皮肤、`puppet:` 图鉴人偶与 `carta:` 灵魂宪章单槽位精准还原）。
