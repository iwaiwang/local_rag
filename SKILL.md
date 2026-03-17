---
name: local-contract-rag
description: 本地合同RAG检索技能。支持索引 PDF/DOCX/DOC/PPTX/TXT/MD，使用 FFV（向量+关键词融合）搜索，支持 --exact 精确匹配、--top-k 控制返回条数，以及 index-status 查询索引状态。
metadata:
  {
    "openclaw":
      {
        "emoji": "📄",
        "requires":
          {
            "bins": ["python3"],
            "python_packages": ["chromadb", "sentence-transformers", "pymupdf", "python-docx", "python-pptx"],
          },
      },
  }
---

## 核心功能

### 1. 文档索引 (Indexing)
本技能负责将本地文档转化为高维向量并存入 ChromaDB。
- **命令:** `python contract_rag.py index <文件路径>`
- **特性:** 支持增量更新（按文件哈希去重），自动路由 PDF/Word/PPT/Markdown/Txt。

### 2. 语义检索 (Retrieval)
利用 BGE-M3 模型进行本地化语义匹配。
- **命令:** `python contract_rag.py search "<你的问题>" [--exact] [--top-k N]`
- **特性:** 采用 FFV（向量+关键词融合）检索；可选 `--exact` 仅返回包含关键词的片段，`--top-k` 控制返回条数。

### 3. 系统维护 (Maintenance)
- **参数配置:** 编辑 `config.json` 即可实时调整检索精度。
- **索引状态:** `python contract_rag.py index-status <文件或目录>` 可检查文件是否已索引。
- **已索引列表:** `python contract_rag.py list-indexed`
- **删除索引:** `python contract_rag.py remove-index <文件哈希值>`
- **数据清理:** 直接删除 `./contract_db` 文件夹即可重置所有索引。
