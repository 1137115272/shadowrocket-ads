"""Build a Shadowrocket module from public rule lists without running upstream code."""
import fnmatch
import json
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TARGET = ROOT / "ads.sgmodule"
POLICY = json.loads((ROOT / "reviewed.json").read_text())
SOURCES = {
    "dd": ("https://ddgksf2013.top/rewrite/StartUpAds.conf", "surge"),
    "zr": ("https://raw.githubusercontent.com/zirawell/R-Store/main/Rule/Surge/Adblock/All/allAdBlock.sgmodule", None),
    "fm": ("https://raw.githubusercontent.com/fmz200/wool_scripts/main/Surge/module/blockAds.module", None),
    "base": ("https://bufanche.com/rules/surge/geosite/category-ads-all.list", None),
    "keli": ("https://kelee.one/Tool/Loon/Lpx/Remove_ads_by_keli.lpx", "Loon/3.5.1"),
}
KELI = {"ad.21cn.com", "ad.k.21cn.com", "admarket.21cn.com", "adshows.21cn.com", "m1.ad.10010.com"}
MAP = {
    'data-type=json data="{}" status-code=200',
    'data-type=text data="{}" status-code=200 header="Content-Type:application/json"',
    'data-type=text data="" status-code=200',
    'data-type=text data=" " status-code=200',
    'data-type=tiny-gif status-code=200',
}
REJECT = {"- reject", "- reject-200", "- reject-img", "- reject-dict"}
SENSITIVE = re.compile(r"login|auth|pay|account|address|order|token|dns|password|captcha|session|dispatch|privacy|identity|verify|checkout|/init|/homefeed", re.I)



def split_url(pattern):
    value = pattern.replace(r"\/", "/")
    match = re.fullmatch(r"\^?(https\??)://([^/]+)(/.*)", value)
    if not match:
        return None
    scheme, host, path = match.groups()
    host = host.replace(r"\.", ".").lower()
    if not re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+", host):
        return None
    return scheme, host, path


ALLOWED = {split_url(p)[1] for p in POLICY["paths"]}


def fetch(name):
    url, agent = SOURCES[name]
    command = ["curl", "-fsSL", "--proto", "=https", "--max-time", "35",
               "--connect-timeout", "10", "--retry", "2", "--max-filesize", "5000000"]
    if agent:
        command += ["-A", agent]
    try:
        data = subprocess.check_output(command + [url], timeout=115).decode("utf-8-sig")
    except (subprocess.SubprocessError, UnicodeError):
        if name != "keli":
            raise
        data = ""
    return name, data


def parse(text):
    section = ""
    hosts, domains, paths = set(), set(), []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith(("#", ";", "//")):
            continue
        if line.startswith("["):
            section = line.lower()
            continue
        if line.lower().startswith("hostname") and "=" in line:
            values = line.split("=", 1)[1].replace("%APPEND%", "")
            hosts.update(h.strip().lower() for h in values.split(",") if h.strip())
            continue
        if section in ("", "[rule]"):
            fields = [f.strip().lower() for f in line.split(",", 3)]
            if len(fields) >= 3 and fields[0] in {"host", "host-suffix", "domain", "domain-suffix"} and fields[2] == "reject":
                domains.add(fields[1])
        if section not in ("", "[url rewrite]", "[map local]"):
            continue
        parts = line.split(None, 1)
        if len(parts) != 2:
            continue
        pattern, action = parts
        if not section and action.startswith("url "):
            action = "- " + action[4:]
        if action in REJECT or (section == "[map local]" and action in MAP):
            paths.append((pattern.replace(r"\/", "/"), action))
    return hosts, domains, paths


def new_path(host, path, scheme):
    # New rules may only affect literal ad endpoints on already reviewed hosts.
    if not re.fullmatch(r"/[A-Za-z0-9_/-]{2,100}", path) or SENSITIVE.search(path):
        return None
    if not re.fullmatch(r"(?:/[a-z0-9_-]+)*/(?:splash(?:ad|ads)?|open[_-]?screen[_-]?ad|launch[_-]?ads?|getlaunchad|getstartad|advertisement|advert|ads?)/?", path, re.I):
        return None
    path = path.rstrip("/")
    return ("^" + scheme + "://" + host.replace(".", r"\.") + path + r"(?:[?&]|$)").replace("/", r"\/")


def compile_module(data):
    excluded, suffixes = set(), set()
    for line in data["base"].lower().splitlines():
        kind, _, host = line.partition(",")
        if kind in ("domain", "domain-suffix"):
            (excluded if kind == "domain" else suffixes).add(host.strip())
    if len(excluded | suffixes) < 400:
        raise ValueError("广告表异常，保留上次版本")
    def covered(h):
        return h in excluded or any(h == s or h.endswith("." + s) for s in suffixes)

    domains, selected, additions = set(), {}, {}
    for name in ("dd", "zr", "fm", "keli"):
        raw = data[name]
        hosts, blocked, paths = parse(raw)
        if name == "keli":
            if len(blocked) < 10 or "可莉" not in raw:
                print("可莉源暂不可用，使用预审的 5 条域名候选")
                blocked = KELI
            domains.update(KELI & blocked)
            continue
        if len(paths) < {"dd": 200, "zr": 850, "fm": 650}[name] or len(hosts) < 200 or "<html" in raw[:500].lower():
            raise ValueError(f"{name} 内容异常，保留上次版本")
        domains.update(blocked & set(POLICY["hosts"]))
        for key, action in paths:
            parsed = split_url(key)
            if not parsed:
                continue
            scheme, host, path = parsed
            if host not in ALLOWED or not any(fnmatch.fnmatchcase(host, h) for h in hosts):
                continue
            if key in POLICY["paths"]:
                pattern = POLICY["paths"][key]
                selected.setdefault(pattern, (host, action))
            else:
                pattern = new_path(host, path, scheme)
                if pattern:
                    additions.setdefault(pattern, (host, action, path))
    domains = {h for h in domains if not covered(h)}
    selected = {p:v for p,v in selected.items() if not covered(v[0]) and v[0] not in domains}
    # Ignore unreviewed overlaps. Already reviewed expressions always win.
    known = {}
    for pattern, (host, _) in selected.items():
        known.setdefault(host, []).append(re.compile(pattern))
    added = set()
    for pattern, (host, action, path) in additions.items():
        url = "https://" + host + path.rstrip("/")
        if host not in known or any(p.search(url + suffix) for p in known[host] for suffix in ("", "/", "?a=1")):
            continue
        if any(p.pattern.replace(r"\/", "/").startswith(pattern.replace(r"\/", "/").rsplit("(?:", 1)[0] + "/") for p in known[host]):
            continue
        if url in added:
            continue
        selected[pattern] = host, action
        known[host].append(re.compile(pattern))
        added.add(url)
    if not (90 <= len(domains) <= 160 and 290 <= len(selected) <= 475):
        raise ValueError(f"规则数异常 {len(domains)} / {len(selected)}，保留上次版本")
    out = ["#!name=广告过滤 · 综合补充版", "#!desc=仅使用精确域名、广告路径和固定本地响应。与其他大合集互斥。",
           "#!author=原规则 ddgksf2013、zirawell、fmz200、可莉，已筛选和收窄"]
    out.extend("# " + url for key, (url, _) in SOURCES.items() if key != "base")
    out += ["", "[Rule]"] + [f"DOMAIN,{h},REJECT" for h in sorted(domains)]
    for group, actions in (("URL Rewrite", REJECT), ("Map Local", MAP)):
        out += ["", "[" + group + "]"]
        out.extend(p + " " + a for p, (_, a) in sorted(selected.items()) if a in actions)
    out += ["", "[MITM]", "hostname = %APPEND% " + ", ".join(sorted(known))]
    print(f"域名 {len(domains)}  路径 {len(selected)}  新路径 {len(added)}  解密主机 {len(known)}")
    return "\n".join(out) + "\n"


def main():
    with ThreadPoolExecutor(max_workers=5) as pool:
        data = dict(pool.map(fetch, SOURCES))
    output = compile_module(data)
    if not TARGET.exists() or TARGET.read_text() != output:
        temp = TARGET.with_suffix(".tmp")
        temp.write_text(output)
        temp.replace(TARGET)


if __name__ == "__main__":
    main()
