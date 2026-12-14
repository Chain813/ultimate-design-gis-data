# UltimateDESIGN 中国 34 省 GIS 底图数据归档仓库

[![Sync China 34-Province OSM Releases](https://github.com/Chain813/ultimate-design-gis-data/actions/workflows/sync-osm-china.yml/badge.svg)](https://github.com/Chain813/ultimate-design-gis-data/actions/workflows/sync-osm-china.yml)

本仓库为 **UltimateDESIGN（城乡规划智能决策平台）** 的**独立开放 GIS 底图数据镜像仓库**，与主程序仓库 [`Chain813/ultimate-design`](https://github.com/Chain813/ultimate-design) 物理隔离，确保数据归档 Release 永远不会干扰客户端热更新通道（`releases/latest`）。

---

## 📦 包含内容

- **覆盖范围**：中国全部 **34 个省级行政区**（31 个内地省/直辖市/自治区 + 中国香港特别行政区 + 中国澳门特别行政区 + 中国台湾省）。
- **数据格式**：Geofabrik 原样未修改 OpenStreetMap Shapefile 压缩包（每省 18 个标准图层，坐标系 `EPSG:4326 / WGS-84`，UTF-8 编码）。
- **年份与版本标注**：
  - 每个资产文件名均显式标注年月：`<province>-<YYYY-MM>-free.shp.zip`。
  - [`catalog.json`](./catalog.json) 记录每个省份的精确上游快照日期（解析自 Geofabrik 包内 `README`）、文件字节数、图层数与 `SHA-256` 校验值。
  - [`SHA256SUMS.txt`](./SHA256SUMS.txt) 提供全量文件哈希清单，供客户端自动校验或离线核对。
- **使用方式**：
  - **推荐**：在 UltimateDESIGN 客户端 `01 基地建库 → 导入 → 中国底图与行政区划下载中心` 中按省份搜索一键下载并挂载到 3D 基地上下文（软件会自动读取本仓库 `main/catalog.json` 作为兜底镜像并校验 SHA-256）。
  - **手动/教学分发**：直接进入本仓库 [Releases](https://github.com/Chain813/ultimate-design-gis-data/releases) 页面下载所需省份 `.shp.zip` 与 `SHA256SUMS.txt`，在 QGIS / ArcGIS 或 UltimateDESIGN「本地导入」中使用。

---

## ⚖️ 许可声明与合规说明

1. **OpenStreetMap 路网与建筑底图（ODbL 1.0 独立适用）**：
   - 数据版权归属 **© OpenStreetMap contributors**，依据 [Open Database License (ODbL) 1.0](https://opendatacommons.org/licenses/odbl/1-0/) 与 [DbCL 1.0](https://opendatacommons.org/licenses/dbcl/1-0/) 协议独立分发。
   - **独立许可豁免（无附加限制）**：主程序仓库 [`Chain813/ultimate-design`](https://github.com/Chain813/ultimate-design) 采用的 `CC BY-NC 4.0` 非商业性条款**不适用于本仓库中的 OpenStreetMap 数据归档**（遵循 ODbL 第 4.7 条）。
   - 本仓库仅保存 Geofabrik 官方分省 `.shp.zip` 原包（保留原始 `README`，不做二次删改或拼接）；再分发或公开展示衍生地图/截图时，须按 [OSM 署名指南](https://osmfoundation.org/wiki/Licence/Attribution_Guidelines) 保留 `© OpenStreetMap contributors` 署名，并在公开使用衍生数据库时履行相同方式共享义务。
   - 上游来源：[Geofabrik Download Server](https://download.geofabrik.de/asia/china.html) & [Taiwan](https://download.geofabrik.de/asia/taiwan.html)。
2. **中国《测绘法》与《地图管理条例》制图合规边界**：
   - 本仓库 OSM 矢量数据（坐标系 `EPSG:4326 / WGS-84`）仅面向高校城乡规划课程设计、空间句法、局部城市肌理建模与学术分析，**不构成经审定的中国标准行政区划地图**。
   - 凡用于**公开发表论文、正式出版物、公开竞赛展板、公网在线地图或正式对外汇报**，且画面涉及中国国界线、省界、港澳台地区或南海诸岛等标准地理要素的，**必须替换为国家主管部门审定并带审图号的标准底图**，并按《中华人民共和国测绘法》与《地图管理条例》规定履行送审手续：
     - [自然资源部标准地图服务系统](https://bzdt.ch.mnr.gov.cn/)
     - [国家地理信息公共服务平台（天地图）行政区划下载](https://cloudcenter.tianditu.gov.cn/administrativeDivision)（2024+ CGCS2000 带审图号）
3. **关于中国行政区划边界（不含于本公开 Release）**：
   - 阿里云 DataV.GeoAtlas（高德 2021 基线，审图号 `GS(2020)4619`）仅限学习交流使用，**不在此公开 Release 中二次托管**，由 UltimateDESIGN 客户端在用户侧按需直连拉取并安全转换 WGS-84。
4. **GitHub Releases 归档合理使用与上游优先原则**：
   - UltimateDESIGN 客户端默认遵循 **Geofabrik 官方源优先** 策略；本仓库 GitHub Releases 仅作为校园网访问波动时的低频学术回退镜像与版本复现归档（每年定期同步两次，配合 `SHA256SUMS.txt` 供实验可复现校验）。
   - 请勿将本仓库 Release 链接用作商业 CDN 热链、第三方镜像站上游或高频批量自动化抓取源；常态化/大规模批量获取请直接访问 [Geofabrik Download Server](https://download.geofabrik.de/asia/china.html) 并遵守其服务条款。

---

## 🔄 零成本自动化维护指南（给维护者与学弟学妹）

本仓库已配置 GitHub Actions 云端同步流水线 [`.github/workflows/sync-osm-china.yml`](./.github/workflows/sync-osm-china.yml)，**不需要在本机下载或上传 4 GB 文件**：

### 自动定时更新
- 每年 **3 月 1 日** 与 **10 月 1 日**（春季毕设与秋季设计课前）自动在 GitHub 云端服务器触发一次全量同步。

### 手动一键更新（30 秒操作，全程云端约 5 分钟完成）
1. 打开本仓库顶部 **Actions** 选项卡。
2. 左侧选择 **Sync China 34-Province OSM Releases**。
3. 点击右侧 **Run workflow**（留空即自动按当前 UTC 年月生成 `gis-data-china-YYYYMM` Release；也可手动指定年月）。
4. 等待约 **12–15 分钟**（6 路均衡分片云端并行），流水线将自动完成：
   - 从 Geofabrik 逐省拉取全部 34 个最新 `.shp.zip`；
   - 校验 ZIP 完整性、18 图层齐全性、`.shx` 索引头与 `.prj` WGS-84 坐标系；
   - 计算 `SHA-256` 并上传至新的不可变 Release；
   - 自动更新并提交本仓库根目录的 `catalog.json` 与 `SHA256SUMS.txt`。
5. **UltimateDESIGN 客户端无需发版**：客户端每次打开下载中心或下载镜像时会自动读取 `main/catalog.json`，即刻切换到最新年份/月份的归档快照。
