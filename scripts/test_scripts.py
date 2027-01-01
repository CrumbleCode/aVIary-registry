"""python3 -m unittest discover -s scripts -p "test_*.py" """
import copy
import datetime
import unittest

import auto_publish
import find_updates
import keep_stats
import pull_version
import report


def version(name, **more):
    return {
        "version": name,
        "released": "2027-01-01",
        "asset": {"url": f"https://github.com/a/b/releases/download/v{name}/b.zip", "sha256": "0", "size": 1},
        "builds": {"vodka": "untested"},
        "install": [{"from": f"b-{name}/b.dll", "to": "{mods}/b.dll"}],
        **more,
    }


def entry(*versions):
    return {"id": "b", "homepage": "https://github.com/a/b", "versions": list(versions)}


def with_new(old, *versions):
    new = copy.deepcopy(old)
    new["versions"] += versions
    return new


class Refuse(unittest.TestCase):
    def setUp(self):
        self.old = entry(version("1.0"))

    def refuse(self, *versions, warnings=(), site=None, old=None):
        old = old or self.old
        return auto_publish.refuse(old, with_new(old, *versions), site, list(warnings))

    def test_only_the_version_changed(self):
        self.assertIsNone(self.refuse(version("1.1")))

    def test_another_address(self):
        for url in ("https://github.com/x/b/releases/download/v1.1/b.zip", "https://github.com/a/b.evil/releases/download/v1/b.zip"):
            v = version("1.1")
            v["asset"]["url"] = url
            self.assertIn("another address", self.refuse(v))

    def test_other_places_and_programs(self):
        self.assertIn("differently", self.refuse(version("1.1", install=[{"from": "b.dll", "to": "{exe}/b.dll"}])))
        rule = [{"from": "b.exe", "to": "{mods}/b.exe", "program": True}]
        old = entry(version("1.0", install=rule))
        self.assertIn("programs", self.refuse(version("1.1", install=rule), old=old))
        self.assertIn("launch", self.refuse(version("1.1", launch=[{}])))
        self.assertIn("differently", self.refuse(version("1.1", provides=[{"id": "vicehook"}])))

    def test_old_versions_stay_as_they_were(self):
        new = with_new(self.old, version("1.1"))
        new["versions"][0]["asset"]["sha256"] = "1"
        self.assertIn("already listed", auto_publish.refuse(self.old, new, None, []))
        out = entry(version("1.0", available=False))
        back = with_new(entry(version("1.0")), version("1.1"))
        self.assertIn("came back", auto_publish.refuse(out, back, None, []))

    def test_warnings_wait(self):
        self.assertIn("not placed", self.refuse(version("1.1"), warnings=["b 1.1: new files are not placed: x/"]))
        self.assertIsNotNone(self.refuse(version("1.1"), warnings=["b 1.1: new files are not checked: no comparison"]))

    def test_fixed_link(self):
        site = "https://example.org/b.zip"
        old = entry(version("1.0"))
        old["versions"][0]["asset"]["url"] = site
        v = version("1.1")
        self.assertIn("another address", self.refuse(v, old=old, site=site))
        v["asset"]["url"] = site
        self.assertIsNone(self.refuse(v, old=old, site=site, warnings=["b 1.1: new files are not placed: x"]))

    def test_gtahub(self):
        old = entry(version("1.0"))
        old["homepage"] = "https://git.gtahub.st/a/b"
        v = version("1.1")
        self.assertIn("another address", self.refuse(v, old=old))
        v["asset"]["url"] = "https://git.gtahub.st/a/b/releases/download/v1.1/b.zip"
        self.assertIsNone(self.refuse(v, old=old))

    def test_pictures_are_not_taken_over(self):
        new = with_new({**self.old, "images": []}, version("1.1"))
        new["images"] = ["https://example.org/x.png"]
        got = auto_publish.taken_over({**self.old, "images": []}, new)
        self.assertEqual(got["images"], [])
        self.assertEqual(len(got["versions"]), 2)


class Find(unittest.TestCase):
    def test_answer(self):
        repos = [("a", "b"), ("c", "d"), ("e", "f")]
        got = find_updates.read_answer(repos, {
            "data": {"r0": {"createdAt": "x"}, "r1": None, "r2": None},
            "errors": [{"type": "NOT_FOUND", "path": ["r1"]}, {"type": "INTERNAL", "path": ["r2"]}],
        })
        self.assertEqual(got, {("a", "b"): {"createdAt": "x"}, ("c", "d"): None})

    def test_settled(self):
        self.assertTrue(find_updates.settled([]))
        self.assertTrue(find_updates.settled(["b 0.9: skipped (x)", "b: no screenshots"]))
        for line in ("b: added 1.1", "b 1.1: new release needs a curator (x)", "b: HTTP 500", "b: 2 image(s)"):
            self.assertFalse(find_updates.settled([line]))

    def test_left_out(self):
        self.assertFalse(find_updates.wanted("b 1.1: new release needs a curator (x)", {"b 1.1"}))
        self.assertTrue(find_updates.wanted("b 1.1.1: new release needs a curator (x)", {"b 1.1"}))

    def test_due(self):
        today = datetime.date(2027, 1, 20)
        self.assertFalse(find_updates.due("b", "2027-01-16", today))
        self.assertTrue(find_updates.due("b", "2027-01-10", today))

    def test_remade(self):
        self.assertTrue(find_updates.remade({"createdAt": "2027-01-01T00:00:00Z"}, "2026-01-01T00:00:00Z"))
        self.assertFalse(find_updates.remade({"createdAt": "2026-12-01T01:00:00+01:00"}, "2026-12-01T00:00:00Z"))
        self.assertFalse(find_updates.remade({"createdAt": "2026-12-01T00:00:00Z"}, None))


class Other(unittest.TestCase):
    def test_report(self):
        lines = ["a: added 1.1", "b: added 2.0", "b 2.0: new files are not placed: x", "c 3: new release needs a curator (y)"]
        got = report.text(lines, {"published": ["a"], "held": {"b": "why"}}, "o/r", True)
        self.assertNotIn("a 1.1", got)
        self.assertIn("- b 2.0: why", got)
        self.assertIn("c 3: new release needs a curator", got)
        self.assertEqual(report.text(lines[:1], {"published": ["a"], "held": {}}, "o/r", True), "")

    def test_pull(self):
        e = entry(version("1.0"), version("1.1"))
        pull_version.pull(e, "1.1")
        self.assertEqual([v.get("available", True) for v in e["versions"]], [True, False])
        with self.assertRaises(SystemExit):
            pull_version.pull(e, "9")

    def test_keep_stats(self):
        new = {"mods": [{"id": "a", "stars": 5}, {"id": "b"}]}
        keep_stats.keep(new, {"mods": [{"id": "a", "stars": 1, "downloads": 7}]})
        self.assertEqual(new["mods"], [{"id": "a", "stars": 5, "downloads": 7}, {"id": "b"}])


if __name__ == "__main__":
    unittest.main()
