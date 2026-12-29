from __future__ import annotations

import unittest
import json
import tempfile
from pathlib import Path

from kb_core.knowledge_index import load_knowledge_index, search_knowledge

REPO = Path(__file__).resolve().parents[3]
INDEX = REPO / "knowledge" / "00-meta" / "search-index.json"


class KnowledgeIndexTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.folder.cleanup)
        cls.index = Path(cls.folder.name) / "search-index.json"
        rows = [dict(id=key, title=title, path=key+".md", category=category, tags=tags,
                     authority="test", relatedSkills=[], relatedAgents=[], summary="示例")
                for key, title, category, tags in [
                    ("beat","节拍","03-duanju",["Beat20"]),
                    ("start","开篇","04-webnovel",[]),
                    ("other","开篇","03-duanju",[]),
                ]]
        cls.index.write_text(json.dumps({"articles":rows}), encoding="utf-8")

    @unittest.skipUnless(INDEX.is_file(), "private methodology corpus not installed")
    def test_installed_corpus(self):
        self.assertGreaterEqual(len(load_knowledge_index(INDEX, reload=True)), 90)
        self.assertTrue(search_knowledge("Beat20", index_path=INDEX))
        self.assertTrue(search_knowledge("开篇", {"category":"04-webnovel"}, index_path=INDEX))

    def test_load_knowledge_index_shape(self):
        articles = load_knowledge_index(self.index, reload=True)
        self.assertEqual(len(articles), 3)
        sample = articles[0]
        for key in (
            "id",
            "path",
            "title",
            "category",
            "tags",
            "authority",
            "relatedSkills",
            "relatedAgents",
            "summary",
        ):
            self.assertIn(key, sample)
        self.assertLessEqual(len(sample["summary"]), 120)

    def test_cache_refreshes_after_replacing_index(self):
        index = self.index.with_name("replacement.json")
        index.write_text('[{"id":"old","tags":[]}]')
        cached = load_knowledge_index(index)
        cached[0]["tags"].append("local mutation")
        self.assertEqual(load_knowledge_index(index)[0]["tags"], [])
        index.write_text('[{"id":"new-article"}]')
        self.assertEqual(load_knowledge_index(index)[0]["id"], "new-article")

    def test_search_by_title_and_tags(self):
        hits = search_knowledge("Beat20", {"limit": 5}, index_path=self.index)
        self.assertTrue(hits)
        self.assertTrue(
            any(
                "beat" in h.id.lower()
                or "beat" in h.path.lower()
                or "节拍" in h.title
                for h in hits
            )
        )

    def test_search_category_filter(self):
        hits = search_knowledge(
            "开篇", {"category": "04-webnovel", "limit": 10}, index_path=self.index
        )
        self.assertTrue(hits)
        self.assertTrue(all(h.category == "04-webnovel" for h in hits))


if __name__ == "__main__":
    unittest.main()
