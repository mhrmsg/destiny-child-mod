# Live2D 无切片封装与重绘管线 (`live2d-pipeline`)

整合本项目的两代 Live2D 自动化建模与封装工作流：

## 子模块
1. [`v12-texture-rig/`](v12-texture-rig/)（**方案 2 · v12 连续无切片贴图封装管线**）
   - `SPEC.md`：v12 管线架构规格、57 个受保护模型红线与 720×900 渲染验收标准
   - `tools/`：`build_natural_v12.py`、`run_batch_v12.py`、`harness_v12.py`、`l2d_runtime.py`、`qa_gate_v97.py` 等完整构建、质检与回滚脚本及模型配置
2. [`al2d-dc21/`](al2d-dc21/)（**Al2d-DC21 多部件动态与 NativeRig v3 管线**）
   - `al2d_dc21_pipeline.py`：9 部件 Cubism 2.1 动态眨眼与物理摆动工作流
   - `nativerig_v3_pipeline.py`：NativeRig v3 原生动作绑定与同步家族生成管线
   - 含多张实测对比验证图板
