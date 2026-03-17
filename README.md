# Local Contract RAG

一个基于本地LLM和向量数据库的合同文档检索增强生成（RAG）系统，支持多种文档格式。

## 功能特性
- **多格式文档支持**: PDF、DOCX、DOC、PPTX、TXT、MD
- **智能分块**: 可配置的分块大小和重叠，避免语义割断
- **本地嵌入**: 使用Sentence Transformers或Ollama生成嵌入，支持中文优化的BAAI/bge-m3模型
- **FFV混合检索**: 向量召回 + 关键词召回融合排序
- **精确匹配模式**: `--exact` 只返回包含查询词的片段
- **可控返回条数**: `--top-k N` 控制返回数量
- **索引状态检查**: `index-status` 快速查看文件是否已索引
- **相似度过滤**: 通过阈值过滤，确保搜索结果相关性
- **错误处理**: 完善的异常处理和日志记录
- **安全性**: 文件大小限制和路径验证
- **可配置**: 通过`config.json`自定义参数

## 安装

### 依赖要求
- Python 3.10+
- Sentence Transformers (用于本地嵌入生成)

### 安装步骤
1. 克隆或下载项目文件
2. 安装Python依赖：
   ```bash
   pip install chromadb sentence-transformers pymupdf python-docx python-pptx
   ```
3. **离线用户请执行**（预下载模型到本地）：
   ```bash
   python download_model.py
   ```
   然后编辑 `config.json`，将 `embedding_model` 改为：
   ```json
   "embedding_model": "./models/BAAI--bge-m3"
   ```

（可选：若使用Ollama，安装`ollama`并运行`ollama pull bge-m3`）

**注意**：若从HuggingFace在线下载，首次运行时会自动下载模型（约90MB），可能需要几分钟。

## 配置

编辑`config.json`文件自定义参数：

```json
{
  "chunk_size": 500,          // 分块大小（字符数）
  "chunk_overlap": 50,        // 分块重叠（字符数）
  "collection_name": "contracts",  // ChromaDB集合名
  "embedding_provider": "sentence_transformers",  // 嵌入提供者: "sentence_transformers" 或 "ollama"
  "embedding_model": "./models/BAAI--bge-m3",  // 模型名或本地路径
  "db_path": "./contract_db",      // 数据库路径
  "max_file_size": 10485760,       // 最大文件大小（字节，10MB）
  "similarity_threshold": 0.35,    // 相似度阈值（0-1，建议0.3-0.7，越高越严格）
  "retrieval_mode": "ffv",         // 检索模式: ffv 或 vector
  "ffv_vector_weight": 0.65,       // FFV: 向量分权重
  "ffv_keyword_weight": 0.35,      // FFV: 关键词分权重
  "ffv_keyword_candidates": 100,   // FFV: 关键词召回上限
  "ffv_enable_rerank": true,       // FFV: 是否启用rerank
  "ffv_reranker_model": "./models/BAAI--bge-reranker-v2-m3", // reranker模型
  "ffv_rerank_candidates": 30,     // 进入rerank候选数
  "ffv_rerank_weight": 0.7         // rerank分权重
}
```

**参数说明：**
- `similarity_threshold`: 搜索结果的最小相似度阈值。低于阈值的搜索结果不会显示。建议值：
  - 0.3-0.4：宽松，会返回更多可能相关的结果
  - 0.35：平衡（默认），排除明显无关的结果
  - 0.7+：严格，只返回高度相关的结果
- `retrieval_mode`: `ffv` 为向量+关键词融合，`vector` 为纯向量模式。
- `ffv_enable_rerank`: 启用后会尝试用 CrossEncoder（如 `bge-reranker-v2`）重排序；模型缺失时自动降级不影响检索。

### 本地模型配置（离线使用）

如果不能连接外网，可以提前下载模型到本地：

```bash
# 1. 下载模型到本地（执行一次即可）
python download_model.py

# 2. 自动生成的本地模型路径为 ./models/BAAI--bge-m3
#    config.json 中 embedding_model 设置为该路径即可
```

或手动指定本地模型：
```json
{
  "embedding_model": "./models/BAAI--bge-m3"
}
```

## 使用方法

### 索引文档
```bash
# 索引单个文件
python contract_rag.py index path/to/document.pdf

# 索引文件夹内所有支持的文件
python contract_rag.py index path/to/folder/
```

### 搜索文档
```bash
python contract_rag.py search "查询内容"

# 精确匹配（只返回包含查询词的片段）
python contract_rag.py search "河北" --exact

# 指定返回条数
python contract_rag.py search "人民法院" --top-k 5

# 参数可组合
python contract_rag.py search "河北" --exact --top-k 2
```

### 索引维护
```bash
# 查看已索引文件列表
python contract_rag.py list-indexed

# 查询某个文件/目录是否已索引
python contract_rag.py index-status path/to/folder/

# 删除指定哈希对应的索引
python contract_rag.py remove-index <文件哈希值>
```

### 示例输出
```
2026-03-17 12:00:00 - INFO - 
--- 来自: contract.pdf (相似度: 92%) ---
第3条：合同双方应遵守法律法规，诚实守信...（前200字符）

--- 来自: contract.pdf (相似度: 78%) ---
第4条：违约责任...（前200字符）
```

**注意：** 搜索结果显示相似度百分比。默认会按 `similarity_threshold` 过滤；若过滤后为空且存在候选，系统会回退返回候选结果。使用 `--exact` 时不会走该回退。

## 故障排除
- **模型下载慢**: 首次运行时网络慢，可预下载模型：`python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('BAAI/bge-m3')"`
- **内存不足**: 减小`chunk_size`或使用更小模型如`all-MiniLM-L6-v2`
- **文件解析失败**: 检查文件是否损坏，或查看日志输出
- **搜索无结果**: 尝试调整`chunk_size`增大，或检查查询关键词
- **.doc 文件解析**: 优先使用 `antiword`，失败时自动回退 `textutil`（macOS）：
  ```bash
  # 安装 antiword（推荐）
  brew install antiword
  ```
  若仍失败，可再考虑转换为 `.docx` 后重试。

## 优化建议
- **调整分块**: 如果搜索结果不准确，增加`chunk_size`获取更多上下文，或减少以提高精确度。
- **嵌入模型**: BAAI/bge-m3 专为中文优化，效果优秀；可更换为其他Sentence Transformers模型，如'all-MiniLM-L6-v2'（通用）。
- **性能**: 对于大文档，考虑增加`max_file_size`或优化分块策略。

## 测试
运行单元测试：
```bash
pip install pytest
python -m pytest test_contract_rag.py -v
```

本项目包含 **17个单元测试**，覆盖所有核心功能。详见 [TEST_CASES.md](TEST_CASES.md)

## 贡献
欢迎提交 Issue 和 Pull Request！

## 许可证
MIT License

## 相关文档
- [.doc 文件支持说明](DOC_SUPPORT.md)
- [测试用例说明](TEST_CASES.md)
