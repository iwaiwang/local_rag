from chromadb import PersistentClient
client = PersistentClient(path="./contract_db")
collection = client.get_or_create_collection(name="contracts")
print(f"当前数据库中已索引的文档分段总数: {collection.count()}")
