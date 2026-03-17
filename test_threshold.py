from contract_rag import ContractRAG
import json

# 测试不同阈值的效果
for threshold in [0.1, 0.3, 0.5, 0.7]:
    config = {
        "chunk_size": 500,
        "chunk_overlap": 50,
        "collection_name": "contracts",
        "embedding_provider": "sentence_transformers",
        "embedding_model": "./models/BAAI--bge-m3",
        "db_path": "./contract_db",
        "max_file_size": 10485760,
        "similarity_threshold": threshold
    }
    
    # 临时写配置
    with open('_temp_config.json', 'w') as f:
        json.dump(config, f)
    
    rag = ContractRAG('_temp_config.json')
    docs, metas, sims = rag.search("四川")
    
    print(f"\n阈值 {threshold}:")
    if docs:
        print(f"  找到 {len(docs)} 个结果")
        for sim in sims:
            print(f"  - 相似度: {int(sim*100)}%")
    else:
        print("  无结果")
