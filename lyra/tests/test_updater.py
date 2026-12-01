"""测试上游汉化版本检查逻辑。"""

import unittest
from unittest.mock import patch

from requests import HTTPError, Response

from lyra.updater import check_chs_update


class TestCheckChsUpdate(unittest.TestCase):
    SOURCE = "Eltirosto/Degrees-of-Lewdity-Chinese-Localization"
    ORIGIN_TAG = "v0.5.10.12-chs-1.0.8a"

    def check(self, current, origin=ORIGIN_TAG):
        if isinstance(current, str):
            current = {"tag_name": current}
        with patch("lyra.updater.get_github_release", side_effect=[{"tag_name": origin}, current]):
            return check_chs_update(self.SOURCE, "YaleCheng404", "Lyra")

    def test_need_update_when_upstream_newer(self):
        result = self.check("v0.5.10.11-1.0.8a-0809")
        self.assertTrue(result["need_update"])
        self.assertEqual(result["game_ver"], "0.5.10.12")
        self.assertEqual(result["chs_ver"], "1.0.8a")
        self.assertTrue(result["new_tag"].startswith("v0.5.10.12-1.0.8a-"))

    def test_no_update_when_already_built(self):
        result = self.check("v0.5.10.12-1.0.8a-0810")
        self.assertFalse(result["need_update"])

    def test_first_release_triggers_update(self):
        response = Response()
        response.status_code = 404
        result = self.check(HTTPError(response=response))
        self.assertTrue(result["need_update"])
        self.assertEqual(result["lyra_tag"], "")

    def test_server_or_rate_limit_error_stops_check(self):
        for status in (429, 500):
            with self.subTest(status=status), self.assertRaises(HTTPError):
                response = Response()
                response.status_code = status
                self.check(HTTPError(response=response))

    def test_unparseable_upstream_tag_raises(self):
        with self.assertRaises(ValueError):
            self.check("v0.5.10.11-1.0.8a-0809", origin="release-999")

    def test_unparseable_lyra_tag_stops_check(self):
        with self.assertRaises(ValueError):
            self.check("release-999")

    def test_new_tag_matches_build_regex(self):
        pattern = (
            r"^v[0-9]+(\.[0-9]+){3}-"
            r"[0-9]+(\.[0-9]+){2}[0-9A-Za-z]*-[0-9]{4}$"
        )
        result = self.check("v0.5.10.11-1.0.8a-0809")
        self.assertRegex(result["new_tag"], pattern)


if __name__ == "__main__":
    unittest.main()
