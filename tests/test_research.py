import os
import unittest
from unittest.mock import patch

import research


class ResearchTests(unittest.TestCase):
    def setUp(self):
        with research._cache_lock:
            research._cache.clear()

    def test_rejects_empty_or_oversized_queries(self):
        with self.assertRaises(ValueError):
            research.search_research("  ")
        with self.assertRaises(ValueError):
            research.search_research("x" * 181)

    def test_rejects_unknown_sources(self):
        with self.assertRaises(ValueError):
            research.search_research("موضوع", ["unknown"])

    @patch.dict(os.environ, {"BRAVE_SEARCH_API_KEY": "", "YOUTUBE_API_KEY": ""})
    @patch("research._wikipedia_search")
    def test_search_combines_wikipedia_and_reports_missing_providers(self, wikipedia):
        wikipedia.side_effect = [
            [research._result("صفحه فارسی", "https://fa.wikipedia.org/wiki/a", "متن خوب", "Wikipedia · fa")],
            [research._result("English page", "https://en.wikipedia.org/wiki/a", "Some context", "Wikipedia · en")],
        ]
        result = research.search_research("موضوعی تازه", ["wikipedia", "web", "youtube"])
        self.assertEqual(len(result["results"]), 2)
        self.assertEqual(len(result["warnings"]), 2)
        self.assertEqual(result["insights"]["resultCount"], 2)
        self.assertIn("نظر عمومی", result["insights"]["notice"])

    @patch("research._wikipedia_search")
    def test_cache_returns_previous_search_results(self, wikipedia):
        wikipedia.return_value = [
            research._result("مقاله", "https://fa.wikipedia.org/wiki/a", "محتوای مفید", "Wikipedia · fa")
        ]
        first = research.search_research("موضوع", ["wikipedia"])
        second = research.search_research("موضوع", ["wikipedia"])
        self.assertFalse(first["cached"])
        self.assertTrue(second["cached"])
        self.assertEqual(wikipedia.call_count, 2)

    def test_sentiment_is_approximate_and_uses_bilingual_lexicons(self):
        self.assertEqual(research._sentiment("این ابزار بسیار مفید است"), "positive")
        self.assertEqual(research._sentiment("This is a bad and slow tool"), "negative")
        self.assertEqual(research._sentiment("موضوعی برای امروز"), "neutral")

    def test_comment_sentiment_counts_only_public_comments(self):
        insights = research._insights("موضوع", [
            research._result(
                "عنوان بد", "https://example.com", "متن صفحه",
                "YouTube", extra={"comments": ["خیلی مفید بود", "bad experience"]},
            ),
            research._result("عنوان", "https://example.org", "عالی", "وب"),
        ])
        self.assertEqual(insights["commentCount"], 2)
        self.assertEqual(insights["commentSentiment"]["positive"], 1)
        self.assertEqual(insights["commentSentiment"]["negative"], 1)
        self.assertIn("نمونه‌ها محدودند", insights["notice"])

    @patch.dict(os.environ, {"YOUTUBE_API_KEY": "test-key"})
    @patch("research._youtube_comments", side_effect=research.ProviderError("comments unavailable"))
    @patch("research._request_json")
    def test_unavailable_comments_do_not_discard_youtube_videos(self, request_json, _comments):
        request_json.return_value = {
            "items": [{
                "id": {"videoId": "video-id"},
                "snippet": {"title": "عنوان ویدئو", "description": "شرح"},
            }]
        }
        videos, warnings = research._youtube_search("موضوع")
        self.assertEqual(len(videos), 1)
        self.assertEqual(videos[0]["comments"], [])
        self.assertEqual(len(warnings), 1)


if __name__ == "__main__":
    unittest.main()
