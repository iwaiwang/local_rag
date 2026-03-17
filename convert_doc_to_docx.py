#!/usr/bin/env python3
"""
转换 .doc 文件为 .docx 的辅助脚本

使用方法:
    python convert_doc_to_docx.py input.doc
    python convert_doc_to_docx.py *.doc  # 批量转换

前置条件:
    需要安装 LibreOffice:
    macOS:  brew install libreoffice
    Linux:  apt-get install libreoffice
    Windows: 从 https://www.libreoffice.org 下载安装
"""

import os
import sys
import subprocess
import glob
from pathlib import Path


def convert_doc_to_docx(file_path):
    """使用 LibreOffice 转换 .doc 文件为 .docx"""
    
    file_path = Path(file_path)
    
    if not file_path.exists():
        print(f"❌ 文件不存在: {file_path}")
        return False
    
    if file_path.suffix.lower() != '.doc':
        print(f"⚠️  文件不是 .doc 格式: {file_path}")
        return False
    
    # 检查是否已经有 .docx 版本
    docx_path = file_path.with_suffix('.docx')
    if docx_path.exists():
        print(f"⏭️  已存在: {docx_path}")
        return True
    
    print(f"📝 转换中: {file_path} → {docx_path}")
    
    try:
        # 使用 LibreOffice 无头模式转换
        subprocess.run(
            [
                'soffice',
                '--headless',
                '--convert-to', 'docx',
                '--outdir', str(file_path.parent),
                str(file_path)
            ],
            check=True,
            capture_output=True,
            timeout=30
        )
        
        if docx_path.exists():
            print(f"✅ 转换成功: {docx_path}")
            return True
        else:
            print(f"❌ 转换失败: 输出文件不存在")
            return False
            
    except FileNotFoundError:
        print("❌ 错误: 找不到 LibreOffice")
        print("\n请安装 LibreOffice:")
        print("  macOS:  brew install libreoffice")
        print("  Linux:  apt-get install libreoffice")
        print("  Windows: https://www.libreoffice.org/download")
        return False
        
    except subprocess.TimeoutExpired:
        print("❌ 错误: 转换超时（30秒）")
        return False
        
    except Exception as e:
        print(f"❌ 错误: {e}")
        return False


def main():
    if len(sys.argv) < 2:
        print("使用方法: python convert_doc_to_docx.py file.doc [file2.doc ...]")
        print("示例:")
        print("  python convert_doc_to_docx.py contract.doc")
        print("  python convert_doc_to_docx.py *.doc  # 批量转换")
        sys.exit(1)
    
    # 处理通配符和多个文件
    files = []
    for arg in sys.argv[1:]:
        files.extend(glob.glob(arg))
    
    if not files:
        print("❌ 没有找到匹配的文件")
        sys.exit(1)
    
    print(f"📦 将处理 {len(files)} 个文件\n")
    
    success_count = 0
    for file_path in files:
        if convert_doc_to_docx(file_path):
            success_count += 1
    
    print(f"\n{'='*50}")
    print(f"完成: {success_count}/{len(files)} 个文件转换成功")
    
    if success_count == len(files):
        print("✅ 所有文件转换完成，可以继续索引:")
        print("  python contract_rag.py index *.docx")
        sys.exit(0)
    else:
        sys.exit(1)


if __name__ == '__main__':
    main()
