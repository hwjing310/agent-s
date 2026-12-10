import tempfile
import unittest
from pathlib import Path
from knowledge import KnowledgeIndex


class TinyEncoder:
    signature = "test-only-keyword-encoder-v1"

    def encode(self, texts, query=False):
        # 仅验证管道与存储，不代表真实语义检索效果。
        return [[1.0, 0.0] if "RAG" in text else [0.0, 1.0]
                for text in texts]


class IndexTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.path = self.root / "note.md"
        self.path.write_text("RAG知识", encoding="utf-8")
        self.index = KnowledgeIndex(self.root / "chroma", "alice", TinyEncoder())
        self.open_indexes = [self.index]

    def tearDown(self):
        for index in self.open_indexes:
            index.close()
        self.tmp.cleanup()

    def test_empty(self):
        self.assertEqual(self.index.search("RAG"), [])

    def test_ingest_deduplicate_update_remove(self):
        self.index.ingest(self.path, self.root)
        old = self.index.search("RAG")[0]["ref"]
        self.index.ingest(self.path, self.root)
        self.assertEqual(self.index.collection.count(), 1)
        self.path.write_text("RAG更新后的知识", encoding="utf-8")
        self.index.ingest(self.path, self.root)
        self.assertNotEqual(self.index.search("RAG")[0]["ref"], old)
        self.assertEqual(self.index.collection.count(), 1)
        self.index.remove("note.md")
        self.assertEqual(self.index.list_documents(), [])

    def test_owner_isolation(self):
        self.index.ingest(self.path, self.root)
        other = KnowledgeIndex(self.root / "chroma", "bob", TinyEncoder())
        self.open_indexes.append(other)
        self.assertEqual(other.search("RAG"), [])

    def test_reopen(self):
        self.index.ingest(self.path, self.root)
        self.index.close()
        again = KnowledgeIndex(self.root / "chroma", "alice", TinyEncoder())
        self.open_indexes.append(again)
        self.assertEqual(again.search("RAG")[0]["source"], "note.md")

    def test_threshold(self):
        self.index.ingest(self.path, self.root)
        self.assertEqual(self.index.search("Memory"), [])

    def test_root_boundary(self):
        with self.assertRaises(ValueError):
            self.index.ingest(self.path, self.root / "child")

    def test_signature(self):
        encoder = TinyEncoder()
        encoder.signature = "changed"
        with self.assertRaises(ValueError):
            KnowledgeIndex(self.root / "chroma", "alice", encoder)


if __name__ == "__main__":
    unittest.main(verbosity=2)
