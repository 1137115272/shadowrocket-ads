# Shadowrocket 广告过滤综合补充版

在 Shadowrocket 的「配置 → 模块 → ＋」中添加以下远程地址。

```text
https://raw.githubusercontent.com/1137115272/shadowrocket-ads/main/ads.sgmodule
```

已经安装本地副本的设备需先停用旧版。不要同时启用其他综合广告合集。依赖 HTTPS 重写的功能需要设备已正常配置 HTTPS 解密。

## 自动更新

[GitHub Actions](https://github.com/1137115272/shadowrocket-ads/actions/workflows/refresh.yml) 计划每 6 小时检查一次上游，也可在 Actions → Refresh module → Run workflow 触发。首次部署需要仓库允许 Actions 写入内容。只有生成结果发生变化才提交。运行成功后，在 Shadowrocket 的模块页更新该远程模块即可获取已发布版本。手机上的更新操作不会触发 GitHub 构建。

- 开屏规则取自 [墨鱼 ddgksf2013](https://ddgksf2013.top/rewrite/StartUpAds.conf)，解析 Quantumult X 格式。
- 综合规则取自 [zirawell](https://github.com/zirawell/R-Store/blob/main/Rule/Surge/Adblock/All/allAdBlock.sgmodule) 和 [fmz200](https://github.com/fmz200/wool_scripts/blob/main/Surge/module/blockAds.module)。
- 补充域名参考[可莉](https://hub.kelee.one)的 Remove_ads_by_keli。仅保留 5 个已审核的候选域名。源不可用时用这 5 个候选，再与主广告表去重。
- [主配置广告表](https://bufanche.com/rules/surge/geosite/category-ads-all.list)只用于排除重复域名。没有读取设备上的配置、节点或证书。

## 筛选边界

`reviewed.json` 记录 132 个候选广告域名和 378 个原始表达式及其收窄结果。原规则删除后，若其他来源也没有提供该规则，下一版将移除它。动作仅允许指定的拒绝方式和空的本地响应。新增路径只接受已有审核主机上的有限广告路径，拒绝任意远程脚本、跳转和新增解密主机。新 App、复杂新正则及其他独立模块的变化需要另行审核。不会自动改变手机上的任何其他模块。

主源失败、下载到错误网页、规则量异常或测试失败都不会在 Actions 发布新文件。检查最近一次工作流日志可区分「没有变化」和「更新失败」。本地构建需要 Python 3.10+ 和 curl。

```sh
python3 -B build.py
python3 -B -m unittest -q
```

原始规则归各自作者所有。此版本按主机和路径筛选、去重、收窄，供个人非商业使用。
