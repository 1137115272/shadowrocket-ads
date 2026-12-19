import re
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import build


class ModuleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Self-contained mock sources, without credentials or network access.
        body = "[Rule]\n" + "\n".join("DOMAIN," + h + ",REJECT" for h in build.POLICY["hosts"])
        rewrites = [key + " - reject" for key in build.POLICY["paths"]]
        body += "\n[URL Rewrite]\n" + "\n".join(rewrites * 3)
        body += "\n[MITM]\nhostname = %APPEND% " + ", ".join(sorted(build.ALLOWED))
        cls.fixture = dict(dd=body, zr=body, fm=body, keli="403",
                           base="\n".join(f"DOMAIN,old{i}.example" for i in range(500)))

    def test_input_formats(self):
        hosts, domains, paths = build.parse("host-suffix, ad.example.org, reject\n"
            "^https://www.example.org/ads url reject-200\nhostname = www.example.org")
        self.assertEqual((hosts, domains, paths), ({"www.example.org"}, {"ad.example.org"},
            [("^https://www.example.org/ads", "- reject-200")]))
        self.assertFalse(build.parse("[Map Local]\n^https://test.com/ads data-type=file data=xyz")[2])

    def test_policy(self):
        out = build.compile_module(self.fixture)
        self.assertEqual(out.count("DOMAIN,"), 132)
        self.assertEqual(out.count("\n^"), 378)
        self.assertNotIn("[Script]", out)
        for host in ("gw.alicdn.com", "guide-acs.m.taobao.com", "api.m.jd.com", "grpc.biliapi.net",
                     "dns.google", "mp.weixin.qq.com", "app.bilibili.com", "doh.pub", "dns.alidns.com"):
            self.assertNotIn(host, build.ALLOWED | set(build.POLICY["hosts"]))
        with_ads = dict(self.fixture, base=self.fixture["base"]+"\nDOMAIN-SUFFIX,douban.com\nDOMAIN,ad.21cn.com")
        filtered = build.compile_module(with_ads)
        self.assertNotIn("api.douban.com", filtered)
        self.assertNotIn("ad.21cn.com,", filtered)

    def test_new_rule_duplicate_and_deletion(self):
        rule = "^https://api.douban.com/testfixture999/launchad - reject-200\n"
        extra = "[URL Rewrite]\n"+rule*2 + "^https://api.douban.com/login/ads - reject\n"
        extra += "^https://other.example.org/ads - reject\n[MITM]\nhostname = other.example.org\n"
        extra += "[Script]\nbad = type=http-request,script-path=https://other.example.org/bad.js\n"
        d = dict(self.fixture, dd=self.fixture["dd"]+"\n"+extra)
        out = build.compile_module(d)
        self.assertEqual(out.count("testfixture999"), 1)
        self.assertNotIn("login", out)
        self.assertNotIn("other.example.org", out)
        self.assertNotIn("testfixture999", build.compile_module(self.fixture))
        self.assertNotIn("getLaunchImageForIOS", build.compile_module(
            {k:v.replace("getLaunchImageForIOS", "gone") for k,v in self.fixture.items()}))

    def test_invalid_download_does_not_replace_module(self):
        with TemporaryDirectory() as root, patch.object(build, "TARGET", Path(root)/"ads.sgmodule"):
            build.TARGET.write_text("previous")
            for name in ("dd","zr","fm","base"):
                bad = dict(self.fixture, **{name:"<!doctype html><html>error"})
                with patch.object(build, "fetch", lambda key:(key,bad[key])):
                    with self.assertRaises(ValueError):
                        build.main()
                self.assertEqual(build.TARGET.read_text(),"previous")

    def test_final_output(self):
        text = build.TARGET.read_text()
        patterns = [re.compile(line.split()[0]) for line in text.splitlines() if line.startswith("^")]
        names = text.split("hostname = %APPEND% ")[1].strip().split(", ")
        self.assertEqual(set(names), {build.split_url(p.pattern)[1] for p in patterns})
        self.assertTrue(set(names) <= build.ALLOWED)
        self.assertEqual(len(set(names)), len(names))
        self.assertEqual(re.findall(r"^\[.*?\]$",text,re.M), ["[Rule]","[URL Rewrite]","[Map Local]","[MITM]"])
        for url in ("https://api.m.jd.com/client.action?functionId=start",
                    "https://grpc.biliapi.net/bilibili.main.community.reply.v1.Reply/MainList",
                    "https://app.dewu.com/api/v1/app/advertisement/new/activity/receiveCoupon",
                    "https://r.inews.qq.com/getNewsRemoteConfig"):
            self.assertFalse(any(p.search(url) for p in patterns))


if __name__ == "__main__":
    unittest.main()
