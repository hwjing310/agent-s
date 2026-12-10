"""知识库助手离线测试：文档分块、长期记忆与标识校验。

不依赖模型与向量库，可在无网络、无密钥环境下运行。
"""
import tempfile
import unittest
from pathlib import Path

from documents import load_pages, make_chunks
from memory import Preferences, thread_key, valid_id


class DocumentTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_text_file_is_single_page(self):
        path = self.dir / "a.md"
        path.write_text("第一段\n第二段", encoding="utf-8")
        self.assertEqual(load_pages(path), ["第一段\n第二段"])

    def test_unsupported_suffix_rejected(self):
        path = self.dir / "a.docx"
        path.write_text("x", encoding="utf-8")
        with self.assertRaises(ValueError):
            load_pages(path)

    def test_blank_page_rejected(self):
        path = self.dir / "b.txt"
        path.write_text("   \n  ", encoding="utf-8")
        with self.assertRaises(ValueError):
            load_pages(path)

    def test_chunk_ref_stable(self):
        pages = ["课程总分100分，由三部分构成。" * 20]
        first = make_chunks(pages, "course.md")
        second = make_chunks(pages, "course.md")
        self.assertEqual([c["ref"] for c in first], [c["ref"] for c in second])

    def test_chunk_positions_within_text(self):
        pages = ["甲" * 1000]
        for chunk in make_chunks(pages, "long.md", size=400, overlap=60):
            self.assertLessEqual(chunk["end"], 1000)
            self.assertEqual(chunk["text"], pages[0][chunk["start"]:chunk["end"]])

    def test_chunk_requires_valid_overlap(self):
        with self.assertRaises(ValueError):
            make_chunks(["内容"], "x.md", size=100, overlap=100)

    def test_empty_document_rejected(self):
        with self.assertRaises(ValueError):
            make_chunks([""], "empty.md")


class MemoryTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.prefs = Preferences(Path(self.tmp.name) / "prefs.db")

    def tearDown(self):
        self.tmp.cleanup()

    def test_save_and_read(self):
        self.prefs.save("alice", "learning_level", "初学者")
        self.assertEqual(self.prefs.all("alice"), {"learning_level": "初学者"})

    def test_save_same_key_updates(self):
        self.prefs.save("alice", "answer_style", "简洁")
        self.prefs.save("alice", "answer_style", "详细")
        self.assertEqual(self.prefs.all("alice")["answer_style"], "详细")

    def test_users_isolated(self):
        self.prefs.save("alice", "learning_goal", "通过考试")
        self.assertEqual(self.prefs.all("bob"), {})

    def test_forget_removes_only_key(self):
        self.prefs.save("alice", "learning_goal", "通过考试")
        self.prefs.forget("alice", "learning_goal")
        self.assertEqual(self.prefs.all("alice"), {})

    def test_unknown_key_rejected(self):
        with self.assertRaises(ValueError):
            self.prefs.save("alice", "phone", "123")

    def test_empty_value_rejected(self):
        with self.assertRaises(ValueError):
            self.prefs.save("alice", "learning_level", "   ")


class IdTest(unittest.TestCase):
    def test_valid_id_accepted(self):
        self.assertEqual(valid_id("alice_01"), "alice_01")

    def test_invalid_id_rejected(self):
        for bad in ("", "含中文", "a" * 33, "a b"):
            with self.assertRaises(ValueError):
                valid_id(bad)

    def test_thread_key_separates_users(self):
        self.assertNotEqual(thread_key("alice", "demo"),
                            thread_key("bob", "demo"))

    def test_thread_key_stable_for_same_pair(self):
        self.assertEqual(thread_key("alice", "demo"),
                         thread_key("alice", "demo"))


if __name__ == "__main__":
    unittest.main()
