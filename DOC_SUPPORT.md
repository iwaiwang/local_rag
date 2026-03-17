## .doc 文件支持说明

项目现在支持 `.doc`（旧 Microsoft Word 格式）文件，但由于 `.doc` 是 OLE 2.0 复合文档格式，处理可能存在兼容性问题。

### 支持情况

| 格式 | 支持 | 状态 | 说明 |
|------|------|------|------|
| .pdf | ✓ | 原生支持 | 使用 pymupdf |
| .docx | ✓ | 原生支持 | 使用 python-docx |
| .doc | ⚠️ | 部分支持 | 使用 python-docx（兼容性有限） |
| .pptx | ✓ | 原生支持 | 使用 python-pptx |
| .txt | ✓ | 原生支持 | 原生 Python |
| .md | ✓ | 原生支持 | 原生 Python |

### .doc 文件处理流程

```
.doc 文件 → python-docx 尝试打开 → 成功：返回文本 / 失败：提示转换方案
```

### 解决方案

#### 方案 1：转换为 .docx（推荐）

使用 LibreOffice 转换：

```bash
# 安装 LibreOffice（macOS）
brew install libreoffice

# 转换单个文件
libreoffice --headless --convert-to docx input.doc

# 批量转换
for file in *.doc; do
  libreoffice --headless --convert-to docx "$file"
done
```

#### 方案 2：使用 Word/Excel 等办公软件

直接打开 `.doc` 文件，使用"另存为"→选择 `.docx` 格式

#### 方案 3：使用在线转换工具

iCloud/OneDrive 等云存储服务通常能自动转换

### 使用示例

```bash
# 如果 .doc 文件兼容，可直接索引
# ✓ 兼容的 .doc 文件
python contract_rag.py index document.doc

# ✗ 不兼容的 .doc 文件
# 控制台会显示：
# ERROR: .doc 文件无法直接处理
# 建议方案：
# 1. 在 Word/LibreOffice 中另存为 .docx 格式
# 2. 或安装 LibreOffice: brew install libreoffice
# 3. 然后运行: libreoffice --headless --convert-to docx input.doc

# 转换后索引
python contract_rag.py index document.docx
```

### 技术背景

- **.docx** 是 Office Open XML 格式（ZIP 压缩的 XML），`python-docx` 完全支持
- **.doc** 是 OLE 2.0 Compound Document 格式（二进制），`python-docx` 对其支持有限

### 性能建议

- 批量转换 `.doc` 文件后再索引，使用脚本自动化转换过程
- 使用 LibreOffice 的无头模式批量处理大量 `.doc` 文件

### 依赖

`.doc` 文件处理不需要额外 Python 库，但建议安装 LibreOffice 用于转换：

```bash
# macOS
brew install libreoffice

# Ubuntu/Debian
sudo apt-get install libreoffice

# CentOS/RHEL
sudo yum install libreoffice
```

