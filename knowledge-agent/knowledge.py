"""编码器与向量索引：BGE 编码 + Chroma cosine 检索。"""
import hashlib
from pathlib import Path

from documents import load_pages, make_chunks
from memory import valid_id

BGE_QUERY_PREFIX = "为这个句子生成表示以用于检索相关文章："


class Encoder:
    def __init__(self, name="BAAI/bge-small-zh-v1.5", revision=""):
        from sentence_transformers import SentenceTransformer
        # 签名记录模型与版本，用于识别索引是否与新编码器兼容
        self.signature = name + "@" + (revision or "main") + "|query-prefix-v1"
        self.model = SentenceTransformer(name, device="cpu",
                                         revision=revision or None)
        self.model.max_seq_length = 512

    def encode(self, texts, query=False):
        if query:
            texts = [BGE_QUERY_PREFIX + x for x in texts]
        # 先用 tokenizer 检查真实 token 长度，超长直接报错而不是被静默截断
        tokens = self.model.tokenizer(texts, truncation=False)["input_ids"]
        if any(len(row) > self.model.max_seq_length for row in tokens):
            raise ValueError("文本超过编码器长度限制，请缩短分块或检索问题")
        return self.model.encode(texts, normalize_embeddings=True).tolist()


class KnowledgeIndex:
    def __init__(self, directory, owner, encoder, min_score=0.35):
        import chromadb
        self.owner = valid_id(owner)
        self.encoder, self.min_score = encoder, min_score
        client = chromadb.PersistentClient(path=str(directory))
        self.client = client
        # 集合名由用户标识派生，工具参数无法切换用户
        name = "kb_" + hashlib.sha256(owner.encode()).hexdigest()[:24]
        signature = encoder.signature + "|chars400-overlap60|cosine"
        self.collection = client.get_or_create_collection(
            name, embedding_function=None, metadata={"pipeline": signature},
            configuration={"hnsw": {"space": "cosine"}}
        )  # HNSW: Hierarchical Navigable Small World
        # 编码器/分块参数变化后必须换新的 data 目录重建，防止新旧向量混用
        if self.collection.metadata.get("pipeline") != signature:
            client.close()
            raise ValueError("索引配置不匹配，请使用新的索引目录重建")

    def close(self):
        self.client.close()

    def ingest(self, path, root):
        path, root = Path(path).resolve(), Path(root).resolve()
        source = path.relative_to(root).as_posix()
        chunks = make_chunks(load_pages(path), source)
        vectors = self.encoder.encode([row["text"] for row in chunks])
        previous = self.collection.get(where={"source": source})["ids"]
        ids = [row["ref"] for row in chunks]
        # 分批写入，避免一次性过大
        for start in range(0, len(chunks), 64):
            batch = chunks[start:start + 64]
            self.collection.upsert(
                ids=ids[start:start + 64], embeddings=vectors[start:start + 64],
                documents=[row["text"] for row in batch],
                metadatas=[{k: v for k, v in row.items()
                            if k not in {"ref", "text"}} for row in batch]
            )
        # 同一来源的旧编号在新内容写入成功后删除，重复入库不累积
        stale = sorted(set(previous) - set(ids))
        if stale:
            self.collection.delete(ids=stale)
        return len(chunks)

    def remove(self, source):
        self.collection.delete(where={"source": source})

    def list_documents(self):
        rows = self.collection.get(include=["metadatas"])["metadatas"]
        return sorted({row["source"] for row in rows})

    def search(self, query, k=4):
        if not query.strip() or not 1 <= k <= 6:
            raise ValueError("问题不能为空，k应在1至6之间")
        count = self.collection.count()
        if not count:
            return []
        result = self.collection.query(
            query_embeddings=self.encoder.encode([query], query=True),
            n_results=min(k, count),
            include=["documents", "metadatas", "distances"]
        )
        hits = []
        rows = zip(result["ids"][0], result["documents"][0],
                   result["metadatas"][0], result["distances"][0])
        for ref, text, metadata, distance in rows:
            # Chroma 返回 cosine 距离，相似度 = 1 - 距离
            score = 1 - distance
            if score >= self.min_score:
                hits.append({"ref": ref, "text": text, **metadata,
                             "score": round(score, 4)})
        return hits
