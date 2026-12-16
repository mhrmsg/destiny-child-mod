# Live2D 模型查看与双栏对比器 (`model-viewer`)

面向《天命之子》Live2D `.pck` / `.moc` 资产的本地可视化浏览、原版/修改版双栏动态对比与审核追踪工作台。

## 核心文件
- `server.py`：主预览后端服务（默认端口 `18765`），支持角色/皮肤/温泉/人偶关联跨跳与双栏对比
- `moc_renderer.py`：Live2D `.moc` 离线解析与渲染辅助模块
- `checklist_server.py`：批量模型审核打标追踪服务
- `static/`：前端 Web 播放器（`index.html`, `player.html`, `live2d.min.js`）
- `start_viewer.bat`：Windows 一键启动脚本

## 快速启动
```bash
python server.py
# 打开浏览器访问 http://127.0.0.1:18765/
```
> 运行缓存 `.cache/`、待审候选 `candidates/` 与本地敏感配置 `.env.local` 均已加入 `.gitignore`。
