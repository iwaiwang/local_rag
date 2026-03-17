import os
import json
import hashlib
import subprocess
import shutil
from datetime import datetime
import chromadb
from chromadb.utils import embedding_functions
import ollama
import pymupdf
import docx
from pptx import Presentation
import logging

# 配置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

DEFAULT_CONFIG = {
    "chunk_size": 500,
    "chunk_overlap": 50,
    "collection_name": "contracts",
    "embedding_provider": "sentence_transformers",
    "embedding_model": "all-MiniLM-L6-v2",
    "db_path": "./contract_db",
    "max_file_size": 10 * 1024 * 1024,  # 10MB
    "similarity_threshold": 0.35,  # 相似度阈值（0-1，越高越严格）
    "search_min_candidates": 20,   # 搜索时最少召回候选数
    "keyword_match_boost": 0.2,    # 命中关键词时的额外加分（兼容旧逻辑）
    "retrieval_mode": "ffv",       # 检索模式：ffv | vector
    "ffv_vector_weight": 0.65,     # FFV: 向量得分权重
    "ffv_keyword_weight": 0.35,    # FFV: 关键词得分权重
    "ffv_keyword_candidates": 100, # FFV: 关键词召回上限
    "ffv_enable_rerank": True,     # FFV: 是否启用重排序
    "ffv_reranker_model": "./models/BAAI--bge-reranker-v2-m3",  # 本地模型路径或HF模型名
    "ffv_rerank_candidates": 30,   # FFV: 进入rerank的候选数
    "ffv_rerank_weight": 0.7       # FFV: rerank分在最终分数中的权重
}

class ContractRAG:
    def __init__(self, config_path="config.json"):
        # 加载配置，合并默认值
        self.cfg = DEFAULT_CONFIG.copy()
        try:
            with open(config_path, 'r', encoding='utf-8') as f:
                user_config = json.load(f)
            self.cfg.update(user_config)
        except FileNotFoundError:
            logging.warning(f"配置文件 {config_path} 未找到，使用默认配置")
        except json.JSONDecodeError as e:
            logging.error(f"配置文件 {config_path} 格式错误: {e}，使用默认配置")
        
        self.client = chromadb.PersistentClient(path=self.cfg["db_path"])
        
        # 根据提供者创建嵌入函数
        if self.cfg["embedding_provider"] == "sentence_transformers":
            model_name = self.cfg["embedding_model"]
            # 检查是否为本地模型路径
            if os.path.exists(model_name):
                logging.info(f"使用本地模型: {os.path.abspath(model_name)}")
            else:
                logging.info(f"使用HuggingFace模型: {model_name}")
            
            self.embedding_function = embedding_functions.SentenceTransformerEmbeddingFunction(
                model_name=model_name
            )
        elif self.cfg["embedding_provider"] == "ollama":
            self.embedding_function = embedding_functions.OllamaEmbeddingFunction(
                url="http://localhost:11434/api/embeddings",
                model_name=self.cfg["embedding_model"]
            )
        else:
            raise ValueError(f"不支持的嵌入提供者: {self.cfg['embedding_provider']}")
        
        self.collection = self.client.get_or_create_collection(
            name=self.cfg["collection_name"],
            embedding_function=self.embedding_function
        )
        self.embedding_cache = {}  # 保留缓存（可选）
        self.reranker = None
        self._reranker_init_attempted = False
        self._reranker_disabled_reason = None

    def _sigmoid(self, x):
        """将reranker原始分数压缩到(0,1)"""
        try:
            # 避免极端输入导致溢出
            if x > 50:
                return 1.0
            if x < -50:
                return 0.0
            import math
            return 1 / (1 + math.exp(-x))
        except Exception:
            return 0.5

    def _init_reranker(self):
        """延迟初始化CrossEncoder reranker，失败时自动降级"""
        if self._reranker_init_attempted:
            return self.reranker is not None
        self._reranker_init_attempted = True

        if not self.cfg.get("ffv_enable_rerank", True):
            self._reranker_disabled_reason = "配置已禁用 ffv_enable_rerank"
            return False

        model_name = str(self.cfg.get("ffv_reranker_model", "./models/BAAI--bge-reranker-v2-m3"))

        # 默认建议本地路径，避免在线下载阻塞；若写的是HF模型名则照常尝试加载
        if model_name.startswith("./") and not os.path.exists(model_name):
            self._reranker_disabled_reason = f"未找到reranker模型: {model_name}"
            logging.warning(f"{self._reranker_disabled_reason}，将跳过rerank（可下载 bge-reranker-v2 后启用）")
            return False

        try:
            from sentence_transformers import CrossEncoder
            self.reranker = CrossEncoder(model_name, trust_remote_code=True)
            logging.info(f"已启用FFV reranker: {model_name}")
            return True
        except Exception as e:
            self._reranker_disabled_reason = f"加载reranker失败: {e}"
            logging.warning(f"{self._reranker_disabled_reason}，将回退到FFV融合排序")
            self.reranker = None
            return False

    def _apply_ffv_rerank(self, query, ranked_results, top_k):
        """对FFV候选做CrossEncoder重排序"""
        if not ranked_results:
            return ranked_results

        if not self._init_reranker():
            return ranked_results[:top_k]

        rerank_n = min(len(ranked_results), int(self.cfg.get("ffv_rerank_candidates", 30)))
        rerank_weight = float(self.cfg.get("ffv_rerank_weight", 0.7))
        rerank_weight = max(0.0, min(1.0, rerank_weight))

        head = ranked_results[:rerank_n]
        tail = ranked_results[rerank_n:]
        pairs = [[query, (doc or "")] for doc, _, _ in head]

        try:
            raw_scores = self.reranker.predict(pairs, show_progress_bar=False)
            rescored = []
            for (doc, meta, base_sim), raw in zip(head, raw_scores):
                rerank_sim = self._sigmoid(float(raw))
                final_sim = (1 - rerank_weight) * float(base_sim) + rerank_weight * rerank_sim
                rescored.append((doc, meta, final_sim))
            rescored.sort(key=lambda x: x[2], reverse=True)
            merged = rescored + tail
            merged.sort(key=lambda x: x[2], reverse=True)
            return merged[:top_k]
        except Exception as e:
            logging.warning(f"rerank执行失败，回退到融合排序: {e}")
            return ranked_results[:top_k]

    def get_file_hash(self, file_path):
        """计算文件的MD5哈希值"""
        md5_hash = hashlib.md5()
        try:
            with open(file_path, 'rb') as f:
                for chunk in iter(lambda: f.read(8192), b''):
                    md5_hash.update(chunk)
            return md5_hash.hexdigest()
        except Exception as e:
            logging.error(f"计算文件哈希失败 {file_path}: {e}")
            return None

    def check_file_already_indexed(self, file_hash):
        """检查文件是否已经索引过（通过哈希值）"""
        try:
            # 查询是否存在该哈希值的文档
            results = self.collection.get(
                where={"file_hash": file_hash},
                limit=1
            )
            return len(results['ids']) > 0
        except Exception as e:
            logging.debug(f"查询文件索引状态失败: {e}")
            return False

    def get_chunks(self, text):
        """原生 Python 实现，完全不依赖第三方库"""
        chunk_size = self.cfg["chunk_size"]
        chunk_overlap = self.cfg["chunk_overlap"]
        chunks = []
        step = max(1, chunk_size - chunk_overlap)
        for i in range(0, len(text), step):
            chunks.append(text[i : i + chunk_size])
        return chunks

    def extract_text(self, file_path):
        """根据文件后缀自动选择解析器"""
        if not os.path.isfile(file_path):
            logging.error(f"文件不存在: {file_path}")
            return None
        
        # 检查文件大小
        file_size = os.path.getsize(file_path)
        if file_size > self.cfg["max_file_size"]:
            logging.error(f"文件过大: {file_path} ({file_size} bytes > {self.cfg['max_file_size']} bytes)")
            return None
        
        ext = os.path.splitext(file_path)[1].lower()
        try:
            if ext == '.pdf':
                doc = pymupdf.open(file_path)
                return "\n".join([page.get_text() for page in doc])
            elif ext == '.docx':
                doc = docx.Document(file_path)
                return "\n".join([para.text for para in doc.paragraphs])
            elif ext == '.doc':
                with open(file_path, "rb") as f:
                    magic = f.read(8)

                # 实际是 docx（ZIP）但扩展名写成了 .doc
                if magic.startswith(b"PK\x03\x04"):
                    logging.warning(f".doc 文件实际为 docx，按 docx 解析: {file_path}")
                    doc = docx.Document(file_path)
                    return "\n".join([para.text for para in doc.paragraphs])

                # macOS 的 textutil 能兼容处理多种“伪 .doc”格式（如 rtf/html）
                def parse_with_textutil():
                    textutil_path = shutil.which("textutil")
                    if not textutil_path:
                        return None
                    result = subprocess.run(
                        [textutil_path, "-convert", "txt", "-stdout", file_path],
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                        check=False
                    )
                    if result.returncode != 0:
                        return None
                    text = result.stdout.decode("utf-8", errors="ignore").strip()
                    return text or None

                ole_magic = b"\xD0\xCF\x11\xE0\xA1\xB1\x1A\xE1"
                if magic != ole_magic:
                    text = parse_with_textutil()
                    if text:
                        logging.info(f".doc 文件非 OLE，已使用 textutil 解析: {file_path}")
                        return text

                antiword_path = shutil.which("antiword")
                if antiword_path:
                    result = subprocess.run(
                        [antiword_path, file_path],
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                        check=False
                    )
                    if result.returncode == 0:
                        text = result.stdout.decode("utf-8", errors="ignore").strip()
                        if text:
                            return text
                        logging.warning(f"antiword 未提取到文本: {file_path}")
                    else:
                        stderr_text = result.stderr.decode("utf-8", errors="ignore").strip()
                        logging.warning(f"antiword 解析失败 {file_path}: {stderr_text or '未知错误'}")
                else:
                    logging.warning("未找到 antiword，跳过 antiword 解析")

                # antiword 失败后再用 textutil 兜底一次（处理异常 OLE 或混合格式）
                text = parse_with_textutil()
                if text:
                    logging.info(f"antiword 失败后，已使用 textutil 解析: {file_path}")
                    return text

                logging.error(f".doc 文件无法解析: {file_path}")
                return None
            elif ext == '.pptx':
                prs = Presentation(file_path)
                text = []
                for slide in prs.slides:
                    for shape in slide.shapes:
                        if hasattr(shape, "text") and shape.text:
                            text.append(shape.text)
                return "\n".join(text)
            elif ext in ['.txt', '.md']:
                with open(file_path, 'r', encoding='utf-8') as f:
                    return f.read()
            else:
                logging.warning(f"不支持的格式: {ext}")
                return None
        except Exception as e:
            logging.error(f"解析出错 {file_path}: {e}")
            return None

    def index_document(self, file_path):
        if not file_path.lower().endswith(('.pdf', '.docx', '.doc', '.pptx', '.md', '.txt')):
            logging.warning(f"跳过不支持的文件: {file_path}")
            return
        
        # 计算文件哈希值
        file_hash = self.get_file_hash(file_path)
        if not file_hash:
            return
        
        # 检查文件是否已经索引过
        if self.check_file_already_indexed(file_hash):
            logging.info(f"⏭️  文件已索引过，跳过: {file_path}")
            return
        
        text = self.extract_text(file_path)
        if not text:
            return
        
        chunks = self.get_chunks(text)
        ids = [f"{file_hash}_{i}" for i in range(len(chunks))]
        
        # 准备元数据，包含文件哈希和其他信息
        file_stat = os.stat(file_path)
        metadatas = [{
            "filename": os.path.basename(file_path),
            "file_hash": file_hash,
            "file_path": os.path.abspath(file_path),
            "file_size": file_stat.st_size,
            "file_mtime": int(file_stat.st_mtime),
            "indexed_time": datetime.now().isoformat()
        } for _ in chunks]
        
        try:
            self.collection.upsert(
                ids=ids,
                documents=chunks,
                metadatas=metadatas
            )
            logging.info(f"✓ 索引完成: {file_path} (共 {len(chunks)} 个分段)")
        except Exception as e:
            logging.error(f"索引失败 {file_path}: {e}")

    def search(self, query, top_k=3, exact_match=False):
        """搜索相关文档，返回文档、元数据和相似度分数"""
        try:
            # 清理常见包裹引号，避免 “河北” 这类输入降低召回
            query = query.strip().strip('"').strip("'").strip("“”‘’")
            n_candidates = max(top_k * 10, int(self.cfg.get("search_min_candidates", 20)))
            results = self.collection.query(
                query_texts=[query],
                n_results=n_candidates,
                include=['documents', 'metadatas', 'distances']
            )
            
            # ChromaDB返回距离，需要转换为相似度分数（0-1）
            documents = results['documents'][0] if results['documents'] else []
            metadatas = results['metadatas'][0] if results['metadatas'] else []
            distances = results['distances'][0] if results['distances'] else []
            ids = results['ids'][0] if results['ids'] else []
            
            # 转换距离为相似度分数（距离越小，相似度越高）
            similarities = [1 - d for d in distances] if distances else []

            # FFV: Full-text + Vector 融合
            retrieval_mode = str(self.cfg.get("retrieval_mode", "ffv")).lower()
            threshold = float(self.cfg.get("similarity_threshold", 0.35))
            filtered_results = []

            if retrieval_mode == "ffv":
                vec_weight = float(self.cfg.get("ffv_vector_weight", 0.65))
                keyword_weight = float(self.cfg.get("ffv_keyword_weight", 0.35))
                keyword_limit = int(self.cfg.get("ffv_keyword_candidates", 100))

                # 归一化权重，防止配置和不为1
                weight_sum = vec_weight + keyword_weight
                if weight_sum <= 0:
                    vec_weight, keyword_weight = 0.65, 0.35
                else:
                    vec_weight /= weight_sum
                    keyword_weight /= weight_sum

                # 汇总候选：先放向量候选
                # key 使用 chunk id；兼容少数情况下 ids 缺失
                fused = {}
                for idx, (doc, meta, sim) in enumerate(zip(documents, metadatas, similarities)):
                    chunk_id = ids[idx] if idx < len(ids) else f"vec_{idx}_{hash(doc)}"
                    fused[chunk_id] = {
                        "doc": doc,
                        "meta": meta,
                        "vec_sim": sim,
                        "kw_sim": 0.0
                    }

                # 关键词召回补充候选（精确包含）
                kw_results = self.collection.get(
                    where_document={"$contains": query},
                    limit=keyword_limit,
                    include=['documents', 'metadatas']
                )
                kw_docs = kw_results.get('documents', []) or []
                kw_metas = kw_results.get('metadatas', []) or []
                kw_ids = kw_results.get('ids', []) or []

                for idx, (doc, meta) in enumerate(zip(kw_docs, kw_metas)):
                    chunk_id = kw_ids[idx] if idx < len(kw_ids) else f"kw_{idx}_{hash(doc)}"
                    text = doc or ""
                    # 关键词分：出现次数越多分越高，上限1.0
                    occ = text.count(query) if query else 0
                    kw_sim = min(1.0, 0.6 + 0.1 * max(0, occ - 1)) if occ > 0 else 0.0
                    if chunk_id in fused:
                        fused[chunk_id]["kw_sim"] = max(fused[chunk_id]["kw_sim"], kw_sim)
                    else:
                        fused[chunk_id] = {
                            "doc": doc,
                            "meta": meta,
                            "vec_sim": 0.0,
                            "kw_sim": kw_sim
                        }

                # 融合排序
                ranked = []
                for item in fused.values():
                    text = item["doc"] or ""
                    has_keyword = query and (query in text)
                    if exact_match and not has_keyword:
                        continue
                    final_sim = vec_weight * item["vec_sim"] + keyword_weight * item["kw_sim"]
                    if final_sim >= threshold or item["kw_sim"] > 0:
                        ranked.append((item["doc"], item["meta"], final_sim))

                ranked.sort(key=lambda x: x[2], reverse=True)
                filtered_results = self._apply_ffv_rerank(query, ranked, top_k)
            else:
                # 兼容旧的纯向量逻辑
                keyword_boost = float(self.cfg.get("keyword_match_boost", 0.2))
                for doc, meta, sim in zip(documents, metadatas, similarities):
                    text = doc or ""
                    has_keyword = query and (query in text)
                    if exact_match and not has_keyword:
                        continue
                    adjusted_sim = min(1.0, sim + keyword_boost) if has_keyword else sim
                    if sim >= threshold or has_keyword:
                        filtered_results.append((doc, meta, adjusted_sim))
                filtered_results.sort(key=lambda x: x[2], reverse=True)
                filtered_results = filtered_results[:top_k]
            
            # 返回过滤后的结果
            if filtered_results:
                docs, metas, sims = zip(*filtered_results)
                return list(docs), list(metas), list(sims)
            else:
                # 如果阈值过严导致全部过滤，回退返回原始候选，避免“明明有结果却显示空”
                if documents and not exact_match:
                    logging.info(
                        f"阈值 {threshold} 过滤后无结果，已回退返回 {len(documents)} 个候选；"
                        "可在 config.json 调低 similarity_threshold（例如 0.35）"
                    )
                    return documents, metadatas, similarities
                return [], [], []
        except Exception as e:
            logging.error(f"搜索失败: {e}")
            return [], [], []
    
    def list_indexed_files(self):
        """列出所有已索引的文件"""
        try:
            all_results = self.collection.get(include=['metadatas'])
            
            if not all_results['ids']:
                logging.info("没有已索引的文件")
                return []
            
            # 按文件哈希值去重
            files_dict = {}
            for meta in all_results['metadatas']:
                if meta and 'file_hash' in meta:
                    file_hash = meta['file_hash']
                    if file_hash not in files_dict:
                        files_dict[file_hash] = meta
            
            # 返回已索引文件列表
            indexed_files = list(files_dict.values())
            logging.info(f"✓ 找到 {len(indexed_files)} 个已索引的文件")
            return indexed_files
        except Exception as e:
            logging.error(f"列表查询失败: {e}")
            return []
    
    def remove_indexed_file(self, file_hash):
        """删除已索引的文件"""
        try:
            results = self.collection.get(where={"file_hash": file_hash}, include=['ids'])
            
            if not results['ids']:
                logging.warning(f"未找到文件 (哈希值: {file_hash})")
                return False
            
            self.collection.delete(ids=results['ids'])
            logging.info(f"✓ 已删除文件 (哈希值: {file_hash[:8]}...)")
            return True
        except Exception as e:
            logging.error(f"删除失败 (哈希值: {file_hash}): {e}")
            return False

    def get_index_status(self, target_path):
        """查询文件/目录的索引状态"""
        supported_ext = ('.pdf', '.docx', '.doc', '.pptx', '.md', '.txt')
        status_list = []

        if os.path.isfile(target_path):
            paths = [target_path]
        elif os.path.isdir(target_path):
            paths = [
                os.path.join(target_path, name)
                for name in sorted(os.listdir(target_path))
                if os.path.isfile(os.path.join(target_path, name))
            ]
        else:
            logging.error(f"路径不存在: {target_path}")
            return status_list

        for file_path in paths:
            if not file_path.lower().endswith(supported_ext):
                continue
            file_hash = self.get_file_hash(file_path)
            if not file_hash:
                continue
            indexed = self.check_file_already_indexed(file_hash)
            status_list.append({
                "file_path": os.path.abspath(file_path),
                "filename": os.path.basename(file_path),
                "file_hash": file_hash,
                "indexed": indexed
            })
        return status_list

if __name__ == "__main__":
    import sys
    rag = ContractRAG()
    
    if len(sys.argv) > 1:
        action = sys.argv[1]

        if action == "index":
            if len(sys.argv) < 3:
                logging.error("用法: python contract_rag.py index <文件或目录>")
                sys.exit(1)
            target = sys.argv[2]
            # 如果是文件夹，遍历索引；如果是文件，直接索引
            if os.path.isdir(target):
                for filename in os.listdir(target):
                    file_path = os.path.join(target, filename)
                    if os.path.isfile(file_path): rag.index_document(file_path)
            else:
                rag.index_document(target)
                
        elif action == "search":
            if len(sys.argv) < 3:
                logging.error("用法: python contract_rag.py search <查询文本> [--exact] [--top-k N]")
                sys.exit(1)
            target = sys.argv[2]
            # 可选参数：
            # --exact           只返回包含查询词的片段
            # --top-k <int>     返回结果条数
            extra_args = sys.argv[3:]
            exact_match = "--exact" in extra_args
            top_k = 3
            if "--top-k" in extra_args:
                try:
                    top_k_idx = extra_args.index("--top-k")
                    top_k = int(extra_args[top_k_idx + 1])
                    if top_k <= 0:
                        raise ValueError("top-k must be > 0")
                except (IndexError, ValueError):
                    logging.error("参数错误: --top-k 需要一个大于0的整数，例如 --top-k 5")
                    sys.exit(1)
            clean_query = target.strip().strip('"').strip("'").strip("“”‘’")
            docs, metas, sims = rag.search(target, top_k=top_k, exact_match=exact_match)
            if not docs:
                logging.info("未找到相关结果")
            else:
                for doc, meta, sim in zip(docs, metas, sims):
                    filename = meta['filename']
                    sim_percent = int(sim * 100)
                    preview = (doc or "")[:200]
                    if exact_match and clean_query:
                        pos = (doc or "").find(clean_query)
                        if pos >= 0:
                            start = max(0, pos - 80)
                            end = min(len(doc), pos + len(clean_query) + 120)
                            preview = (doc or "")[start:end]
                    logging.info(f"\n--- 来自: {filename} (相似度: {sim_percent}%) ---\n{preview}...")
        
        elif action == "list-indexed":
            indexed_files = rag.list_indexed_files()
            if indexed_files:
                logging.info("\n已索引的文件:")
                for f in indexed_files:
                    hash_short = f['file_hash'][:8]
                    filename = f.get('filename', '未知')
                    file_size = f.get('file_size', 0)
                    indexed_time = f.get('indexed_time', '未知')
                    logging.info(f"  {hash_short}... | {filename} | {file_size/1024:.1f}KB | {indexed_time}")
        
        elif action == "remove-index":
            if len(sys.argv) < 3:
                logging.error("用法: python contract_rag.py remove-index <文件哈希值>")
                sys.exit(1)
            target = sys.argv[2]
            success = rag.remove_indexed_file(target)
            if success:
                logging.info(f"✓ 成功删除索引")
            else:
                logging.info(f"✗ 删除失败或文件不存在")

        elif action == "index-status":
            if len(sys.argv) < 3:
                logging.error("用法: python contract_rag.py index-status <文件或目录>")
                sys.exit(1)
            target = sys.argv[2]
            status_list = rag.get_index_status(target)
            if not status_list:
                logging.info("没有可检查的文件或路径无效")
            else:
                indexed_count = 0
                for item in status_list:
                    state = "已索引" if item["indexed"] else "未索引"
                    if item["indexed"]:
                        indexed_count += 1
                    logging.info(f"{state} | {item['filename']} | {item['file_hash'][:8]}...")
                logging.info(f"汇总: {indexed_count}/{len(status_list)} 已索引")
        
        else:
            logging.error(f"未知命令: {action}")
    else:
        logging.info("用法:")
        logging.info("  python contract_rag.py index <文件或目录>")
        logging.info("  python contract_rag.py search <查询文本> [--exact] [--top-k N]")
        logging.info("  python contract_rag.py list-indexed")
        logging.info("  python contract_rag.py remove-index <文件哈希值>")
        logging.info("  python contract_rag.py index-status <文件或目录>")
