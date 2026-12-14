#!/usr/bin/env python3
"""Sync all 34 Chinese provincial Geofabrik OSM Shapefile packs into a GitHub Release.

Supports 3-stage parallel GitHub Actions execution (`--prepare`, `--shard-index/--shard-count`,
`--finalize`) so 6 independent runners each download ~670 MB politely at 1 connection/IP and
finish all 34 provinces in ~13-15 minutes, while keeping zero third-party Python dependencies.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile
import time
import zipfile

DATA_REPO = "Chain813/ultimate-design-gis-data"
OSM_ATTRIBUTION = "© OpenStreetMap contributors (ODbL 1.0)"


@dataclass(frozen=True)
class ProvinceEntry:
    id: str
    name_zh: str
    adcode: str
    approx_mb: float
    geofabrik_path: str

    @property
    def geofabrik_url(self) -> str:
        return f"https://download.geofabrik.de/{self.geofabrik_path}"


PROVINCES: tuple[ProvinceEntry, ...] = (
    ProvinceEntry("beijing", "北京市", "110000", 70.5, "asia/china/beijing/beijing-latest-free.shp.zip"),
    ProvinceEntry("tianjin", "天津市", "120000", 28.5, "asia/china/tianjin/tianjin-latest-free.shp.zip"),
    ProvinceEntry("hebei", "河北省", "130000", 219.8, "asia/china/hebei/hebei-latest-free.shp.zip"),
    ProvinceEntry("shanxi", "山西省", "140000", 69.3, "asia/china/shanxi/shanxi-latest-free.shp.zip"),
    ProvinceEntry("inner-mongolia", "内蒙古自治区", "150000", 84.9, "asia/china/inner-mongolia/inner-mongolia-latest-free.shp.zip"),
    ProvinceEntry("liaoning", "辽宁省", "210000", 54.0, "asia/china/liaoning/liaoning-latest-free.shp.zip"),
    ProvinceEntry("jilin", "吉林省", "220000", 59.5, "asia/china/jilin/jilin-latest-free.shp.zip"),
    ProvinceEntry("heilongjiang", "黑龙江省", "230000", 74.1, "asia/china/heilongjiang/heilongjiang-latest-free.shp.zip"),
    ProvinceEntry("shanghai", "上海市", "310000", 45.7, "asia/china/shanghai/shanghai-latest-free.shp.zip"),
    ProvinceEntry("jiangsu", "江苏省", "320000", 165.6, "asia/china/jiangsu/jiangsu-latest-free.shp.zip"),
    ProvinceEntry("zhejiang", "浙江省", "330000", 190.0, "asia/china/zhejiang/zhejiang-latest-free.shp.zip"),
    ProvinceEntry("anhui", "安徽省", "340000", 98.1, "asia/china/anhui/anhui-latest-free.shp.zip"),
    ProvinceEntry("fujian", "福建省", "350000", 90.3, "asia/china/fujian/fujian-latest-free.shp.zip"),
    ProvinceEntry("jiangxi", "江西省", "360000", 128.5, "asia/china/jiangxi/jiangxi-latest-free.shp.zip"),
    ProvinceEntry("shandong", "山东省", "370000", 133.0, "asia/china/shandong/shandong-latest-free.shp.zip"),
    ProvinceEntry("henan", "河南省", "410000", 110.6, "asia/china/henan/henan-latest-free.shp.zip"),
    ProvinceEntry("hubei", "湖北省", "420000", 123.0, "asia/china/hubei/hubei-latest-free.shp.zip"),
    ProvinceEntry("hunan", "湖南省", "430000", 118.2, "asia/china/hunan/hunan-latest-free.shp.zip"),
    ProvinceEntry("guangdong", "广东省", "440000", 322.5, "asia/china/guangdong/guangdong-latest-free.shp.zip"),
    ProvinceEntry("guangxi", "广西壮族自治区", "450000", 131.2, "asia/china/guangxi/guangxi-latest-free.shp.zip"),
    ProvinceEntry("hainan", "海南省", "460000", 19.6, "asia/china/hainan/hainan-latest-free.shp.zip"),
    ProvinceEntry("chongqing", "重庆市", "500000", 69.4, "asia/china/chongqing/chongqing-latest-free.shp.zip"),
    ProvinceEntry("sichuan", "四川省", "510000", 239.7, "asia/china/sichuan/sichuan-latest-free.shp.zip"),
    ProvinceEntry("guizhou", "贵州省", "520000", 62.5, "asia/china/guizhou/guizhou-latest-free.shp.zip"),
    ProvinceEntry("yunnan", "云南省", "530000", 210.2, "asia/china/yunnan/yunnan-latest-free.shp.zip"),
    ProvinceEntry("tibet", "西藏自治区", "540000", 122.1, "asia/china/tibet/tibet-latest-free.shp.zip"),
    ProvinceEntry("shaanxi", "陕西省", "610000", 314.9, "asia/china/shaanxi/shaanxi-latest-free.shp.zip"),
    ProvinceEntry("gansu", "甘肃省", "620000", 176.1, "asia/china/gansu/gansu-latest-free.shp.zip"),
    ProvinceEntry("qinghai", "青海省", "630000", 45.5, "asia/china/qinghai/qinghai-latest-free.shp.zip"),
    ProvinceEntry("ningxia", "宁夏回族自治区", "640000", 16.4, "asia/china/ningxia/ningxia-latest-free.shp.zip"),
    ProvinceEntry("xinjiang", "新疆维吾尔自治区", "650000", 113.7, "asia/china/xinjiang/xinjiang-latest-free.shp.zip"),
    ProvinceEntry("taiwan", "中国台湾省", "710000", 253.0, "asia/taiwan/taiwan-latest-free.shp.zip"),
    ProvinceEntry("hong-kong", "中国香港特别行政区", "810000", 53.0, "asia/china/hong-kong/hong-kong-latest-free.shp.zip"),
    ProvinceEntry("macau", "中国澳门特别行政区", "820000", 3.7, "asia/china/macau/macau-latest-free.shp.zip"),
)

EXPECTED_SHP_LAYERS: tuple[str, ...] = (
    "gis_osm_buildings_a_free_1.shp",
    "gis_osm_landuse_a_free_1.shp",
    "gis_osm_natural_a_free_1.shp",
    "gis_osm_natural_free_1.shp",
    "gis_osm_places_a_free_1.shp",
    "gis_osm_places_free_1.shp",
    "gis_osm_pofw_a_free_1.shp",
    "gis_osm_pofw_free_1.shp",
    "gis_osm_pois_a_free_1.shp",
    "gis_osm_pois_free_1.shp",
    "gis_osm_railways_free_1.shp",
    "gis_osm_roads_free_1.shp",
    "gis_osm_traffic_a_free_1.shp",
    "gis_osm_traffic_free_1.shp",
    "gis_osm_transport_a_free_1.shp",
    "gis_osm_transport_free_1.shp",
    "gis_osm_water_a_free_1.shp",
    "gis_osm_waterways_free_1.shp",
)


def _balanced_shards(shard_count: int) -> list[list[ProvinceEntry]]:
    """Greedy LPT bin-packing by approx_mb so every runner downloads nearly equal bytes."""
    buckets: list[list[ProvinceEntry]] = [[] for _ in range(shard_count)]
    totals = [0.0] * shard_count
    for prov in sorted(PROVINCES, key=lambda p: (-p.approx_mb, p.adcode)):
        best = min(range(shard_count), key=lambda i: totals[i])
        buckets[best].append(prov)
        totals[best] += prov.approx_mb
    # Sort each bucket in canonical adcode order for tidy logs
    for b in buckets:
        b.sort(key=lambda p: p.adcode)
    return buckets


def _run(cmd: list[str], *, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, check=check, text=True, capture_output=True)


def _compute_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def _parse_readme_snapshot(readme_text: str) -> tuple[str, str]:
    m = re.search(r"as of\s+(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z?)", readme_text or "")
    if m:
        iso = m.group(1)
        return iso, iso[:10]
    m2 = re.search(r"(\d{4}-\d{2}-\d{2})", readme_text or "")
    if m2:
        return m2.group(1), m2.group(1)
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return today, today


def _download_with_curl(url: str, dest: Path, max_attempts: int = 5) -> None:
    last_err = ""
    for attempt in range(1, max_attempts + 1):
        dest.unlink(missing_ok=True)
        res = subprocess.run(
            [
                "curl",
                "-fSL",
                "--retry",
                "3",
                "--retry-delay",
                "3",
                "--connect-timeout",
                "20",
                "--max-time",
                "900",
                "-A",
                "UltimateDESIGN-GISCatalog-Sync/1.1",
                "-o",
                str(dest),
                url,
            ],
            text=True,
            capture_output=True,
        )
        if res.returncode == 0 and dest.exists() and dest.stat().st_size > 1024:
            return
        last_err = (res.stderr or res.stdout or f"exit={res.returncode}").strip()
        print(f"  [retry {attempt}/{max_attempts}] curl failed for {url}: {last_err}", flush=True)
        time.sleep(min(20, 4 * attempt))
    raise RuntimeError(f"Failed downloading {url}: {last_err}")


def _verify_geofabrik_zip(zip_path: Path) -> dict[str, object]:
    with zipfile.ZipFile(zip_path, "r") as zf:
        bad = zf.testzip()
        if bad is not None:
            raise ValueError(f"Corrupt ZIP member: {bad}")
        names = set(zf.namelist())
        shp_names = sorted(n for n in names if n.endswith(".shp"))
        missing_layers = [layer for layer in EXPECTED_SHP_LAYERS if layer not in names]
        if missing_layers:
            raise ValueError(f"Missing expected OSM layers: {missing_layers[:5]}")

        for shp in shp_names:
            stem = shp[:-4]
            prj_name = f"{stem}.prj"
            shx_name = f"{stem}.shx"
            if prj_name not in names:
                raise ValueError(f"Missing {prj_name}")
            prj_text = zf.read(prj_name).decode("utf-8", errors="replace").strip()
            if not prj_text.startswith("GEOGCS["):
                raise ValueError(f"Unexpected CRS in {prj_name}: {prj_text[:60]}")
            if shx_name not in names:
                raise ValueError(f"Missing {shx_name}")
            shx_info = zf.getinfo(shx_name)
            with zf.open(shx_name, "r") as sf:
                shdr = sf.read(100)
            if len(shdr) < 100:
                raise ValueError(f"Truncated {shx_name}")
            hdr_bytes = struct.unpack(">i", shdr[24:28])[0] * 2
            if hdr_bytes != shx_info.file_size:
                raise ValueError(f"Corrupt .shx header in {shx_name}: hdr={hdr_bytes}, actual={shx_info.file_size}")

        readme_text = zf.read("README").decode("utf-8", errors="replace") if "README" in names else ""
        snap_iso, snap_date = _parse_readme_snapshot(readme_text)
        return {
            "layer_count": len(shp_names),
            "snapshot_iso": snap_iso,
            "snapshot_date": snap_date,
        }


def _ensure_release_exists(repo: str, tag: str, snapshot_month: str) -> None:
    view = _run(["gh", "release", "view", tag, "--repo", repo], check=False)
    if view.returncode == 0:
        print(f"Release {tag} already exists on {repo}; reusing with --clobber.", flush=True)
        return
    title = f"中国 34 省 OpenStreetMap 底图快照 ({snapshot_month})"
    notes = (
        f"UltimateDESIGN 独立 GIS 数据快照（{snapshot_month}）。\n\n"
        f"- 覆盖：中国全部 34 个省级行政区（31 内地 + 港澳台），Geofabrik 原样未修改 Shapefile 压缩包。\n"
        f"- 坐标系：`EPSG:4326`（WGS-84）。\n"
        f"- 署名与许可：{OSM_ATTRIBUTION}（独立遵循 ODbL 1.0 / DbCL 1.0，不受主程序 CC BY-NC 4.0 约束）。\n"
        f"- 合理使用：客户端默认优先 Geofabrik 官方源，本 Release 仅作低频教学回退与实验复现归档，禁止商业 CDN 热链或高频抓取。\n\n"
        f"*(正在并行同步 34 省资产清单…)*"
    )
    _run(["gh", "release", "create", tag, "--repo", repo, "--title", title, "--notes", notes])
    print(f"Created release {tag} on {repo}.", flush=True)


def _upload_asset(repo: str, tag: str, file_path: Path, max_attempts: int = 5) -> None:
    last_err = ""
    for attempt in range(1, max_attempts + 1):
        res = _run(["gh", "release", "upload", tag, str(file_path), "--repo", repo, "--clobber"], check=False)
        if res.returncode == 0:
            return
        last_err = (res.stderr or res.stdout or f"exit={res.returncode}").strip()
        print(f"  [retry {attempt}/{max_attempts}] gh upload failed for {file_path.name}: {last_err}", flush=True)
        time.sleep(4 * attempt)
    raise RuntimeError(f"Failed uploading {file_path.name} to {repo}@{tag}: {last_err}")


def _sync_provinces(
    provinces: list[ProvinceEntry],
    *,
    repo: str,
    release_tag: str,
    snapshot_month: str,
    dry_run: bool,
) -> list[dict[str, object]]:
    records: list[dict[str, object]] = []
    with tempfile.TemporaryDirectory(prefix="osm_china_sync_") as tmp:
        tmp_dir = Path(tmp)
        for idx, prov in enumerate(provinces, start=1):
            asset_name = f"{prov.id}-{snapshot_month}-free.shp.zip"
            zip_path = tmp_dir / asset_name
            t0 = time.monotonic()
            print(
                f"[{idx:02d}/{len(provinces)}] Downloading {prov.id} ({prov.name_zh}, ~{prov.approx_mb:.1f} MB)...",
                flush=True,
            )
            _download_with_curl(prov.geofabrik_url, zip_path)
            verify = _verify_geofabrik_zip(zip_path)
            size_bytes = zip_path.stat().st_size
            sha256 = _compute_sha256(zip_path)

            if not dry_run:
                _upload_asset(repo, release_tag, zip_path)
            zip_path.unlink(missing_ok=True)

            elapsed = time.monotonic() - t0
            mb = size_bytes / (1024 * 1024)
            print(
                f"  -> OK | {mb:6.1f} MB | {verify['snapshot_date']} | "
                f"layers={verify['layer_count']} | sha256={sha256[:12]}… | {elapsed:.1f}s",
                flush=True,
            )
            records.append(
                {
                    "id": prov.id,
                    "name_zh": prov.name_zh,
                    "adcode": prov.adcode,
                    "asset_name": asset_name,
                    "github_url": f"https://github.com/{repo}/releases/download/{release_tag}/{asset_name}",
                    "geofabrik_url": prov.geofabrik_url,
                    "size_bytes": size_bytes,
                    "approx_mb": round(mb, 1),
                    "sha256": sha256,
                    "snapshot_iso": verify["snapshot_iso"],
                    "snapshot_date": verify["snapshot_date"],
                    "data_year": str(verify["snapshot_date"])[:4],
                    "layer_count": verify["layer_count"],
                    "crs": "EPSG:4326",
                    "license": "ODbL-1.0",
                }
            )
            time.sleep(1.0)
    return records


def _finalize_catalog(
    records: list[dict[str, object]],
    *,
    repo: str,
    release_tag: str,
    snapshot_month: str,
    out_dir: Path,
    dry_run: bool,
) -> None:
    by_id = {str(r["id"]): r for r in records}
    missing = [p.id for p in PROVINCES if p.id not in by_id]
    if missing:
        raise RuntimeError(f"Incomplete sync — missing {len(missing)} provinces: {missing}")

    ordered = [by_id[p.id] for p in PROVINCES]
    total_bytes = sum(int(r["size_bytes"]) for r in ordered)
    snapshot_dates = sorted({str(r["snapshot_date"]) for r in ordered})
    sha_lines = [f"{r['sha256']}  {r['asset_name']}" for r in ordered]

    catalog = {
        "schema_version": 1,
        "data_repo": repo,
        "release_tag": release_tag,
        "snapshot_month": snapshot_month,
        "data_year": snapshot_month[:4],
        "snapshot_date_min": snapshot_dates[0] if snapshot_dates else snapshot_month,
        "snapshot_date_max": snapshot_dates[-1] if snapshot_dates else snapshot_month,
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": "Geofabrik (OpenStreetMap)",
        "crs": "EPSG:4326",
        "license": "ODbL-1.0",
        "attribution": OSM_ATTRIBUTION,
        "province_count": len(ordered),
        "total_size_bytes": total_bytes,
        "provinces": ordered,
    }

    catalog_path = out_dir / "catalog.json"
    sha_path = out_dir / "SHA256SUMS.txt"
    catalog_path.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    sha_path.write_text("\n".join(sha_lines) + "\n", encoding="utf-8")

    if not dry_run:
        _upload_asset(repo, release_tag, catalog_path)
        _upload_asset(repo, release_tag, sha_path)

        total_gb = total_bytes / (1024**3)
        table_rows = [
            f"| `{r['adcode']}` | {r['name_zh']} | `{r['asset_name']}` | {float(r['approx_mb']):.1f} MB | {r['snapshot_date']} | `{str(r['sha256'])[:12]}` |"
            for r in ordered
        ]
        notes = "\n".join(
            [
                f"## 中国 34 省 OpenStreetMap 底图归档（{snapshot_month}）",
                "",
                "- **覆盖范围**：34 个省级行政区（31 内地 + 中国香港特别行政区 + 中国澳门特别行政区 + 中国台湾省）",
                f"- **总归档体积**：{total_gb:.2f} GB（全部通过 ZIP 完整度、18 图层齐全、`.shx` 索引头与 `.prj` WGS-84 校验）",
                f"- **上游快照日期范围**：`{catalog['snapshot_date_min']}` ~ `{catalog['snapshot_date_max']}`",
                "- **数据坐标系**：`EPSG:4326`（WGS-84）",
                f"- **许可与署名**：{OSM_ATTRIBUTION}（Geofabrik 原样未修改压缩包；独立适用 [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/) / DbCL 1.0，**不受主程序 `CC BY-NC 4.0` 约束**；公开制图请按 [OSM 署名指南](https://osmfoundation.org/wiki/Licence/Attribution_Guidelines) 署名）",
                "- **合理使用**：客户端默认优先 Geofabrik 官方源，本 Release 仅作校园网低频教学回退与可复现研究归档，禁止用作商业 CDN 热链或高频批量爬虫源",
                "- **校验清单**：见附件 `SHA256SUMS.txt` 与 `catalog.json`",
                "",
                "> **《测绘法》与《地图管理条例》合规提示**：OSM（WGS-84）矢量仅用于高校教学研究、空间句法与局部城市肌理分析，不构成经审定的中国标准行政区划地图。公开发表论文、出版物、公开竞赛展板或公网地图若涉及中国国界、省界、港澳台及南海诸岛，必须替换为经审定带审图号的标准底图（[自然资源部标准地图服务](https://bzdt.ch.mnr.gov.cn/) / [天地图行政区划下载](https://cloudcenter.tianditu.gov.cn/administrativeDivision)）并按规定送审；行政区划标准边界不在此公开 Release 中二次托管。",
                "",
                "| 行政区代码 | 省级名称 | 资产文件名 | 大小 | 上游快照日期 | SHA-256 前缀 |",
                "|---|---|---|---|---|---|",
                *table_rows,
            ]
        )
        notes_file = out_dir / "_release_notes.md"
        notes_file.write_text(notes + "\n", encoding="utf-8")
        try:
            _run(["gh", "release", "edit", release_tag, "--repo", repo, "--notes-file", str(notes_file)])
        finally:
            notes_file.unlink(missing_ok=True)

    print(
        f"=== FINALIZED: {len(ordered)}/34 provinces ({total_bytes / (1024**3):.2f} GB) -> {repo}@{release_tag} ===",
        flush=True,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Sync 34 Chinese provincial Geofabrik OSM zips to GitHub Release.")
    parser.add_argument("--repo", default=os.environ.get("DATA_REPO", DATA_REPO))
    parser.add_argument("--snapshot-month", default="")
    parser.add_argument("--release-tag", default="")
    parser.add_argument("--out-dir", default=".")
    parser.add_argument("--prepare", action="store_true", help="Ensure the GitHub Release exists and exit.")
    parser.add_argument("--shard-index", type=int, default=-1, help="0-based shard index for parallel execution.")
    parser.add_argument("--shard-count", type=int, default=1, help="Total number of balanced shards.")
    parser.add_argument("--shard-out", default="", help="Output JSON path for shard records.")
    parser.add_argument("--finalize-dir", default="", help="Directory containing shard-*.json files to merge.")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    now_utc = datetime.now(timezone.utc)
    snapshot_month = args.snapshot_month.strip() or now_utc.strftime("%Y-%m")
    if not re.fullmatch(r"\d{4}-\d{2}", snapshot_month):
        raise SystemExit(f"Invalid --snapshot-month (expected YYYY-MM): {snapshot_month}")
    release_tag = args.release_tag.strip() or f"gis-data-china-{snapshot_month.replace('-', '')}"
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.prepare:
        if not args.dry_run:
            _ensure_release_exists(args.repo, release_tag, snapshot_month)
        return 0

    if args.finalize_dir:
        shard_dir = Path(args.finalize_dir).resolve()
        records: list[dict[str, object]] = []
        for jf in sorted(shard_dir.rglob("shard-*.json")):
            data = json.loads(jf.read_text(encoding="utf-8"))
            if isinstance(data, list):
                records.extend(data)
        _finalize_catalog(
            records,
            repo=args.repo,
            release_tag=release_tag,
            snapshot_month=snapshot_month,
            out_dir=out_dir,
            dry_run=args.dry_run,
        )
        return 0

    if args.shard_count > 1 and args.shard_index >= 0:
        shards = _balanced_shards(args.shard_count)
        if not (0 <= args.shard_index < len(shards)):
            raise SystemExit(f"Invalid --shard-index {args.shard_index} for --shard-count {args.shard_count}")
        subset = shards[args.shard_index]
        est_mb = sum(p.approx_mb for p in subset)
        print(
            f"=== Shard {args.shard_index}/{args.shard_count}: {len(subset)} provinces (~{est_mb:.1f} MB) -> {args.repo}@{release_tag} ===",
            flush=True,
        )
        records = _sync_provinces(
            subset,
            repo=args.repo,
            release_tag=release_tag,
            snapshot_month=snapshot_month,
            dry_run=args.dry_run,
        )
        shard_out = Path(args.shard_out) if args.shard_out else (out_dir / f"shard-{args.shard_index}.json")
        shard_out.parent.mkdir(parents=True, exist_ok=True)
        shard_out.write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Wrote {len(records)} shard records to {shard_out}", flush=True)
        return 0

    # Single-job fallback mode
    if not args.dry_run:
        _ensure_release_exists(args.repo, release_tag, snapshot_month)
    records = _sync_provinces(
        list(PROVINCES),
        repo=args.repo,
        release_tag=release_tag,
        snapshot_month=snapshot_month,
        dry_run=args.dry_run,
    )
    _finalize_catalog(
        records,
        repo=args.repo,
        release_tag=release_tag,
        snapshot_month=snapshot_month,
        out_dir=out_dir,
        dry_run=args.dry_run,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
