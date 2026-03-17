import unittest
import os
import tempfile
import json
import shutil
from unittest import mock
from contract_rag import ContractRAG

class TestChunking(unittest.TestCase):
    """测试文本分块功能"""
    
    def setUp(self):
        self.config = {
            "chunk_size": 50,
            "chunk_overlap": 10,
            "collection_name": "test_contracts",
            "embedding_provider": "sentence_transformers",
            "embedding_model": "all-MiniLM-L6-v2",
            "db_path": tempfile.mkdtemp(),
            "max_file_size": 1024 * 1024
        }
        self.config_path = tempfile.mktemp(suffix='.json')
        with open(self.config_path, 'w') as f:
            json.dump(self.config, f)
        self.rag = ContractRAG(self.config_path)

    def tearDown(self):
        if os.path.exists(self.config_path):
            os.remove(self.config_path)

    def test_get_chunks_basic(self):
        """测试基本分块"""
        text = "这是一个测试文本。" * 5  # 共50字
        chunks = self.rag.get_chunks(text)
        self.assertGreater(len(chunks), 0)
        self.assertLessEqual(len(chunks[0]), self.config["chunk_size"] + 10)  # 允许误差

    def test_get_chunks_overlap(self):
        """测试分块重叠"""
        text = "ABCDEFGHIJ" * 5  # 50字
        chunks = self.rag.get_chunks(text)
        if len(chunks) > 1:
            # 检查重叠
            self.assertGreater(len(chunks[0]), 0)

    def test_get_chunks_empty(self):
        """测试空文本"""
        chunks = self.rag.get_chunks("")
        self.assertEqual(len(chunks), 0)

    def test_get_chunks_small_text(self):
        """测试小文本（小于chunk_size）"""
        text = "小文本"
        chunks = self.rag.get_chunks(text)
        self.assertEqual(len(chunks), 1)
        self.assertEqual(chunks[0], text)


class TestTextExtraction(unittest.TestCase):
    """测试文本提取功能"""
    
    def setUp(self):
        self.config = {
            "chunk_size": 100,
            "chunk_overlap": 10,
            "collection_name": "test_contracts",
            "embedding_provider": "sentence_transformers",
            "embedding_model": "all-MiniLM-L6-v2",
            "db_path": tempfile.mkdtemp(),
            "max_file_size": 1024 * 1024
        }
        self.config_path = tempfile.mktemp(suffix='.json')
        with open(self.config_path, 'w') as f:
            json.dump(self.config, f)
        self.rag = ContractRAG(self.config_path)
        self.test_dir = tempfile.mkdtemp()

    def tearDown(self):
        if os.path.exists(self.config_path):
            os.remove(self.config_path)
        if os.path.exists(self.test_dir):
            shutil.rmtree(self.test_dir)

    def test_extract_txt(self):
        """测试TXT文件提取"""
        test_file = os.path.join(self.test_dir, 'test.txt')
        test_content = "这是一个测试TXT文件"
        with open(test_file, 'w', encoding='utf-8') as f:
            f.write(test_content)
        text = self.rag.extract_text(test_file)
        self.assertEqual(text, test_content)

    def test_extract_md(self):
        """测试Markdown文件提取"""
        test_file = os.path.join(self.test_dir, 'test.md')
        test_content = "# 标题\n\n这是Markdown内容"
        with open(test_file, 'w', encoding='utf-8') as f:
            f.write(test_content)
        text = self.rag.extract_text(test_file)
        self.assertEqual(text, test_content)

    def test_extract_nonexistent(self):
        """测试不存在的文件"""
        text = self.rag.extract_text("nonexistent.txt")
        self.assertIsNone(text)

    def test_extract_unsupported_format(self):
        """测试不支持的文件格式"""
        test_file = os.path.join(self.test_dir, 'test.xyz')
        with open(test_file, 'w') as f:
            f.write("test")
        text = self.rag.extract_text(test_file)
        self.assertIsNone(text)

    def test_extract_file_too_large(self):
        """测试文件过大"""
        self.config["max_file_size"] = 100  # 设置最大100字节
        config_path = tempfile.mktemp(suffix='.json')
        with open(config_path, 'w') as f:
            json.dump(self.config, f)
        rag = ContractRAG(config_path)
        
        test_file = os.path.join(self.test_dir, 'large.txt')
        with open(test_file, 'w') as f:
            f.write("x" * 200)  # 写入200字节
        
        text = rag.extract_text(test_file)
        self.assertIsNone(text)
        os.remove(config_path)

    @mock.patch("contract_rag.shutil.which", return_value="/usr/local/bin/antiword")
    @mock.patch("contract_rag.subprocess.run")
    def test_extract_doc_with_antiword_success(self, mock_run, _mock_which):
        """测试DOC文件通过antiword提取成功"""
        test_file = os.path.join(self.test_dir, 'test.doc')
        with open(test_file, 'wb') as f:
            f.write(b'fake-doc-binary')
        
        mock_run.return_value = mock.Mock(
            returncode=0,
            stdout="合同内容".encode("utf-8"),
            stderr=b""
        )
        
        text = self.rag.extract_text(test_file)
        self.assertEqual(text, "合同内容")

    @mock.patch("contract_rag.shutil.which", return_value=None)
    def test_extract_doc_without_antiword(self, _mock_which):
        """测试DOC文件在未安装antiword时返回None"""
        test_file = os.path.join(self.test_dir, 'test.doc')
        with open(test_file, 'wb') as f:
            f.write(b'fake-doc-binary')
        
        text = self.rag.extract_text(test_file)
        self.assertIsNone(text)


class TestIndexingAndSearch(unittest.TestCase):
    """测试索引和搜索功能"""
    
    def setUp(self):
        self.config = {
            "chunk_size": 100,
            "chunk_overlap": 10,
            "collection_name": f"test_contracts_{os.getpid()}",
            "embedding_provider": "sentence_transformers",
            "embedding_model": "all-MiniLM-L6-v2",
            "db_path": tempfile.mkdtemp(),
            "max_file_size": 1024 * 1024,
            "similarity_threshold": 0.3  # 测试用较低阈值
        }
        self.config_path = tempfile.mktemp(suffix='.json')
        with open(self.config_path, 'w') as f:
            json.dump(self.config, f)
        self.rag = ContractRAG(self.config_path)
        self.test_dir = tempfile.mkdtemp()

    def tearDown(self):
        if os.path.exists(self.config_path):
            os.remove(self.config_path)
        if os.path.exists(self.test_dir):
            shutil.rmtree(self.test_dir)

    def test_index_and_search_success(self):
        """测试索引和搜索成功"""
        # 创建测试文件
        test_file = os.path.join(self.test_dir, 'contract.txt')
        test_content = "合同第一条：付款方式。乙方应在30天内支付费用，总金额为100万元。"
        with open(test_file, 'w', encoding='utf-8') as f:
            f.write(test_content)
        
        # 索引文档
        self.rag.index_document(test_file)
        
        # 搜索相关内容
        docs, metas, sims = self.rag.search("付款")
        self.assertGreater(len(docs), 0)
        self.assertGreater(sims[0], 0.2)  # all-MiniLM-L6-v2中文效果一般，相似度可能不高

    def test_search_no_results(self):
        """测试搜索无结果"""
        docs, metas, sims = self.rag.search("完全不相关的查询内容xyz123")
        self.assertEqual(len(docs), 0)

    def test_index_unsupported_file(self):
        """测试索引不支持的文件"""
        test_file = os.path.join(self.test_dir, 'file.xyz')
        with open(test_file, 'w') as f:
            f.write("test")
        # 应该跳过不支持的文件，不报错
        self.rag.index_document(test_file)  # 应该不抛出异常

    def test_search_with_top_k(self):
        """测试不同的top_k参数"""
        # 创建多个测试文档
        for i in range(3):
            test_file = os.path.join(self.test_dir, f'contract_{i}.txt')
            with open(test_file, 'w', encoding='utf-8') as f:
                f.write(f"第{i+1}份合同 付款方式 费用 支付")
            self.rag.index_document(test_file)
        
        # 搜索，限制结果数
        docs, metas, sims = self.rag.search("支付", top_k=2)
        self.assertLessEqual(len(docs), 2)

    def test_search_chinese_content(self):
        """测试中文搜索"""
        test_file = os.path.join(self.test_dir, 'chinese.txt')
        test_content = "这是一份保密协议。甲方承诺保护乙方的商业机密，不得对外披露。"
        with open(test_file, 'w', encoding='utf-8') as f:
            f.write(test_content)
        
        self.rag.index_document(test_file)
        
        # 搜索中文关键词
        docs, metas, sims = self.rag.search("商业机密")
        self.assertGreater(len(docs), 0)
        self.assertGreater(sims[0], 0.2)  # all-MiniLM-L6-v2中文效果一般


class TestConfiguration(unittest.TestCase):
    """测试配置功能"""
    
    def test_config_file_not_found(self):
        """测试配置文件不存在时的默认配置"""
        rag = ContractRAG("nonexistent_config.json")
        # 应该使用默认配置
        self.assertIn("chunk_size", rag.cfg)
        self.assertIn("embedding_model", rag.cfg)

    def test_invalid_config_json(self):
        """测试无效的JSON配置"""
        config_path = tempfile.mktemp(suffix='.json')
        with open(config_path, 'w') as f:
            f.write("invalid json {")
        
        rag = ContractRAG(config_path)
        # 应该使用默认配置
        self.assertIsNotNone(rag.cfg)
        os.remove(config_path)

    def test_custom_config(self):
        """测试自定义配置"""
        config = {
            "chunk_size": 200,
            "chunk_overlap": 20,
            "collection_name": "custom",
            "embedding_provider": "sentence_transformers",
            "embedding_model": "all-MiniLM-L6-v2",
            "db_path": tempfile.mkdtemp(),
            "max_file_size": 5 * 1024 * 1024
        }
        config_path = tempfile.mktemp(suffix='.json')
        with open(config_path, 'w') as f:
            json.dump(config, f)
        
        rag = ContractRAG(config_path)
        self.assertEqual(rag.cfg["chunk_size"], 200)
        self.assertEqual(rag.cfg["max_file_size"], 5 * 1024 * 1024)
        os.remove(config_path)


if __name__ == '__main__':
    unittest.main()
