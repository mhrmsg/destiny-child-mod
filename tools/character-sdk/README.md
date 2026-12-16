# 自定义新天子 SDK (`character-sdk`)

通过声明式 JSON 配置，一键生成《天命之子》全新自定义角色的客户端 `.pck` 覆层、本地化补丁、模型信息补丁以及服务端建表/回滚 SQL。

## 核心文件
- `childsdk.py`：SDK 主构建器
- `example_c901_star_scribe.json`：示例自定义天子声明配置（`c901`）
- `新增自定义天子体系开发手册.md`：完整字段规范与接入流程说明
- `dist/c901/`：示例生成产物参考（含 `client_overlay/`、`locale_patch.json`、`server_up.sql`、`rollback.sql`）

## 快速体验
```bash
python childsdk.py example_c901_star_scribe.json
```
