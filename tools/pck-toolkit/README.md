# PCK 加解密与数据包管理工具 (`pck-toolkit`)

面向《天命之子》`.pck` 归档文件的纯 Python 编解码库、数据包同步器与全角色跨表索引生成工具。

## 核心文件
- `pck_io.py`：轻量单文件 `.pck` 读写封装（供 `story-modifier` 等所有组件统一调用）
- `pck_tools/`：底层 AES-ECB 加解密（`pck_crypt.py`）、Yappy 压缩/解压（`yappy.py`）、解包/封包（`unpack.py` / `pack.py` / `pck_tools.py`）以及 `locale` 与 JSON 互转脚本（`locale_to_json.py` / `json_to_locale.py`）
- `dc_datapack_manager.py`：统一资源数据包校验、下载与导入管理器
- `build_char_spa_puppet_crossref.py`：全游角色、温泉（`sc*/sm*`）与人偶跨表映射生成脚本
