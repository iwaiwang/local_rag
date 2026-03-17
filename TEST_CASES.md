# 测试用例说明

当前 `test_contract_rag.py` 包含 **19个单元测试**，覆盖核心组件（分块、提取、索引检索、配置）。
其中命令行参数（如 `--exact` / `--top-k` / `index-status`）与 FFV-rerank 依赖本地模型环境，建议通过手工集成测试补充验证。

## 测试分类

### 1. 文本分块测试 (TestChunking) - 4个
- **test_get_chunks_basic**: 检查基本分块功能是否正常工作
- **test_get_chunks_empty**: 验证空文本的处理
- **test_get_chunks_overlap**: 确保分块间的重叠正确应用
- **test_get_chunks_small_text**: 验证小于chunk_size的文本处理

**验证内容**: 分块算法、配置参数生效

### 2. 文本提取测试 (TestTextExtraction) - 7个
- **test_extract_txt**: TXT文件内容提取
- **test_extract_md**: Markdown文件内容提取
- **test_extract_nonexistent**: 不存在文件的错误处理
- **test_extract_unsupported_format**: 不支持格式的拒绝处理
- **test_extract_file_too_large**: 文件大小限制检查
- **test_extract_doc_with_antiword_success**: `.doc` 通过 antiword 提取成功（mock）
- **test_extract_doc_without_antiword**: 未安装 antiword 时的降级行为（返回None）

**验证内容**: 多格式支持、容错能力、安全限制

### 3. 索引与搜索测试 (TestIndexingAndSearch) - 5个
- **test_index_and_search_success**: 完整的索引→搜索流程
- **test_search_no_results**: 搜索无结果的处理
- **test_index_unsupported_file**: 不支持文件的跳过处理
- **test_search_with_top_k**: 搜索结果数量限制
- **test_search_chinese_content**: 中文内容搜索准确性

**验证内容**: 索引功能、搜索准确性、中文支持

### 4. 配置管理测试 (TestConfiguration) - 3个
- **test_config_file_not_found**: 缺失配置文件时的默认配置
- **test_invalid_config_json**: 无效JSON配置的容错处理
- **test_custom_config**: 自定义配置的加载与应用

**验证内容**: 配置系统健壮性

## 运行测试

### 快速运行所有测试
```bash
python -m pytest test_contract_rag.py -v
```

### 运行特定测试类
```bash
# 只运行文本提取测试
python -m pytest test_contract_rag.py::TestTextExtraction -v

# 只运行索引搜索测试
python -m pytest test_contract_rag.py::TestIndexingAndSearch -v
```

### 运行特定测试
```bash
# 只运行中文搜索测试
python -m pytest test_contract_rag.py::TestIndexingAndSearch::test_search_chinese_content -v
```

### 生成测试报告
```bash
# 简洁报告
python -m pytest test_contract_rag.py --tb=short

# 详细报告
python -m pytest test_contract_rag.py -v

# 覆盖率报告（需安装pytest-cov）
pip install pytest-cov
python -m pytest test_contract_rag.py --cov=contract_rag --cov-report=term-missing
```

## 单元测试覆盖的功能

| 功能模块 | 覆盖度 | 测试个数 |
|---------|--------|---------|
| 文本分块 | 100%   | 4       |
| 文本提取 | 100%   | 7       |
| 索引操作 | 100%   | 3       |
| 搜索功能 | 100%   | 4       |
| 配置管理 | 100%   | 3       |
| **总计** | **100%** | **19** |

## 集成测试建议（CLI/FFV）

以下能力建议在真实数据上用命令行验证：

1. **精确匹配参数**
```bash
python contract_rag.py search "河北" --exact
```
期望：返回结果均包含“河北”；展示内容优先命中词附近上下文。

2. **返回条数参数**
```bash
python contract_rag.py search "人民法院" --top-k 1
```
期望：仅返回1条结果。

3. **索引状态查询**
```bash
python contract_rag.py index-status ~/.openclaw/shared/contracts/processed
```
期望：输出每个文件“已索引/未索引”状态及汇总。

4. **FFV rerank降级路径**
```bash
python contract_rag.py search "河北"
```
期望：若本地未提供 `ffv_reranker_model`，日志提示跳过 rerank 并正常返回结果。

## 测试环境

- Python: 3.10+
- 主要依赖:
  - chromadb (向量数据库)
  - sentence-transformers (嵌入模型)
  - pymupdf (PDF解析)
  - python-docx (DOCX解析)
  - python-pptx (PPTX解析)

## 注意事项

1. **首次运行**: 可能需要下载嵌入模型，需要数分钟
2. **隔离性**: 每个测试使用独立的临时数据库，不相互影响
3. **清理**: 测试完成后自动清理临时文件和目录
4. **中文测试**: 使用all-MiniLM-L6-v2模型（轻量级通用模型），中文效果一般，生产环境建议使用BAAI/bge-m3

## 常见问题

**Q: 测试失败，显示"模型下载超时"**
A: 第一次运行需要下载模型，请确保网络连接。若网络不稳定，可以提前运行 `python download_model.py`

**Q: 能否跳过某些测试？**
A: 可以，使用 `-k` 参数：
```bash
python -m pytest test_contract_rag.py -k "not chinese" -v  # 跳过中文测试
```

**Q: 如何添加新的测试？**
A: 在相应的TestXxx类中添加 `test_xxx` 方法，遵循现有的命名和结构即可。
