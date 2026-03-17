#!/usr/bin/env python3
"""
预下载嵌入模型到本地目录

使用方法:
    python download_model.py
    
这会将 BAAI/bge-m3 模型下载到 ./models/ 目录
"""

import os
import shutil
from sentence_transformers import SentenceTransformer

def download_model(model_name, local_path="./models"):
    """下载模型到本地目录"""
    
    # 确保目录存在
    os.makedirs(local_path, exist_ok=True)
    
    print(f"开始下载模型: {model_name}")
    print(f"本地保存路径: {os.path.abspath(local_path)}")
    
    try:
        # 使用 sentence-transformers 下载模型
        model = SentenceTransformer(model_name)
        
        # 保存模型到本地
        model_save_path = os.path.join(local_path, model_name.replace("/", "--"))
        model.save(model_save_path)
        
        print(f"\n✓ 模型下载完成!")
        print(f"✓ 保存位置: {os.path.abspath(model_save_path)}")
        print(f"\n下一步: 在 config.json 中配置:")
        print(f'  "embedding_model": "{model_save_path}"')
        
    except Exception as e:
        print(f"✗ 下载失败: {e}")
        return False
    
    return True

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="预下载嵌入模型")
    parser.add_argument("--model", default="BAAI/bge-m3", help="要下载的模型名称")
    parser.add_argument("--path", default="./models", help="本地保存路径")
    
    args = parser.parse_args()
    
    success = download_model(args.model, args.path)
    exit(0 if success else 1)
