#!/usr/bin/env python3
"""Sync all 34 Chinese provincial Geofabrik OSM Shapefile packs into a GitHub Release.

Designed to run inside GitHub Actions (`ubuntu-latest`) with zero third-party Python dependencies.
Downloads one province at a time via `curl`, verifies ZIP/SHX/PRJ integrity and 18 OSM layers,
computes SHA-256, uploads the unmodified archive to an immutable Release tag, and immediately
removes the local zip so runner disk usage remains low.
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
    geofabrik_path: str

    @property
    def geofabrik_url(self) -> str:
        return f"https://download.geofabrik.de/{self.geofabrik_path}"


PROVINCES: tuple[ProvinceEntry, ...] = (
    ProvinceEntry("beijing", "北京市", "110000", "asia/china/beijing/beijing-latest-free.shp.zip"),
    ProvinceEntry("tianjin", "天津市", "120000", "asia/china/tianjin/tianjin-latest-free.shp.zip"),
    ProvinceEntry("hebei", "河北省", "130000", "asia/china/hebei/hebei-latest-free.shp.zip"),
    ProvinceEntry("shanxi", "山西省", "140000", "asia/china/shanxi/shanxi-latest-free.shp.zip"),
    ProvinceEntry("inner-mongolia", "内蒙古自治区", "150000", "asia/china/inner-mongolia/inner-mongolia-latest-free.shp.zip"),
    ProvinceEntry("liaoning", "辽宁省", "210000", "asia/china/liaoning/liaoning-latest-free.shp.zip"),
    ProvinceEntry("jilin", "吉林省", "220000", "asia/china/jilin/jilin-latest-free.shp.zip"),
    ProvinceEntry("heilongjiang", "黑龙江省", "230000", "asia/china/heilongjiang/heilongjiang-latest-free.shp.zip"),
    ProvinceEntry("shanghai", "上海市", "310000", "asia/china/shanghai/shanghai-latest-free.shp.zip"),
    ProvinceEntry("jiangsu", "江苏省", "320000", "asia/china/jiangsu/jiangsu-latest-free.shp.zip"),
    ProvinceEntry("zhejiang", "浙江省", "330000", "asia/china/zhejiang/zhejiang-latest-free.shp.zip"),
    ProvinceEntry("anhui", "安徽省", "340000", "asia/china/anhui/anhui-latest-free.shp.zip"),
    ProvinceEntry("fujian", "福建省", "350000", "asia/china/fujian/fujian-latest-free.shp.zip"),
    ProvinceEntry("jiangxi", "江西省", "360000", "asia/china/jiangxi/jiangxi-latest-free.shp.zip"),
    ProvinceEntry("shandong", "山东省", "370000", "asia/china/shandong/shandong-latest-free.shp.zip"),
    ProvinceEntry("henan", "河南省", "410000", "asia/china/henan/henan-latest-free.shp.zip"),
    ProvinceEntry("hubei", "湖北省", "420000", "asia/china/hubei/hubei-latest-free.shp.zip"),
    ProvinceEntry("hunan", "湖南省", "430000", "asia/china/hunan/hunan-latest-free.shp.zip"),
    ProvinceEntry("guangdong", "广东省", "440000", "asia/china/guangdong/guangdong-latest-free.shp.zip"),
    ProvinceEntry("guangxi", "广西壮族自治区", "450000", "asia/china/guangxi/guangxi-latest-free.shp.zip"),
    ProvinceEntry("hainan", "海南省", "460000", "asia/china/hainan/hainan-latest-free.shp.zip"),
    ProvinceEntry("chongqing", "重庆市", "500000", "asia/china/chongqing/chongqing-latest-free.shp.zip"),
    ProvinceEntry("sichuan", "四川省", "510000", "asia/china/sichuan/sichuan-latest-free.shp.zip"),
    ProvinceEntry("guizhou", "贵州省", "520000", "asia/china/guizhou/guizhou-latest-free.shp.zip"),
    ProvinceEntry("yunnan", "云南省", "530000", "asia/china/yunnan/yunnan-latest-free.shp.zip"),
    ProvinceEntry("tibet", "西藏自治区", "540000", "asia/china/tibet/tibet-latest-free.shp.zip"),
    ProvinceEntry("shaanxi", "陕西省", "610000", "asia/china/shaanxi/shaanxi-latest-free.shp.zip"),
    ProvinceEntry("gansu", "甘肃省", "620000", "asia/china/gansu/gansu-latest-free.shp.zip"),
    ProvinceEntry("qinghai", "青海省", "630000", "asia/china/qinghai/qinghai-latest-free.shp.zip"),
    ProvinceEntry("ningxia", "宁夏回族自治区", "640000", "asia/china/ningxia/ningxia-latest-free.shp.zip"),
    ProvinceEntry("xinjiang", "新疆维吾尔自治区", "650000", "asia/china/xinjiang/xinjiang-latest-free.shp.zip"),
    ProvinceEntry("taiwan", "中国台湾省", "710000", "asia/taiwan/taiwan-latest-free.shp.zip"),
    ProvinceEntry("hong-kong", "中国香港特别行政区", "810000", "asia/china/hong-kong/hong-kong-latest-free.shp.zip"),
    ProvinceEntry("macau", "中国澳门特别行政区", "820000", "asia/china/macau/macau-latest-free.shp.zip"),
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


def _download_with_curl(url: str, dest: Path, max_attempts: int = 4) -> None:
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
                "600",
                "-A",
                "UltimateDESIGN-GISCatalog-Sync/1.0",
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
        time.sleep(min(15, 3 * attempt))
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

        # Verify every .prj is WGS-84 GEOGCS and every .shx header matches its uncompressed size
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
        print(f"Release {tag} already exists on {repo}; will upload with --clobber.", flush=True)
        return
    title = f"中国 34 省 OpenStreetMap 底图快照 ({snapshot_month})"
    notes = (
        f"UltimateDESIGN 独立 GIS 数据快照（{snapshot_month}）。\n\n"
        f"- 覆盖：中国全部 34 个省级行政区（31 内地 + 港澳台），Geofabrik 原样未修改 Shapefile 压缩包。\n"
        f"- 坐标系：`EPSG:4326`（WGS-84）。\n"
        f"- 署名与许可：{OSM_ATTRIBUTION}\n\n"
        f"*(正在同步资产清单…)*"
    )
    _run(["gh", "release", "create", tag, "--repo", repo, "--title", title, "--notes", notes])
    print(f"Created release {tag} on {repo}.", flush=True)


def _upload_asset(repo: str, tag: str, file_path: Path, max_attempts: int = 3) -> None:
    last_err = ""
    for attempt in range(1, max_attempts + 1):
        res = _run(["gh", "release", "upload", tag, str(file_path), "--repo", repo, "--clobber"], check=False)
        if res.returncode == 0:
            return
        last_err = (res.stderr or res.stdout or f"exit={res.returncode}").strip()
        print(f"  [retry {attempt}/{max_attempts}] gh upload failed for {file_path.name}: {last_err}", flush=True)
        time.sleep(3 * attempt)
    raise RuntimeError(f"Failed uploading {file_path.name} to {repo}@{tag}: {last_err}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Sync 34 Chinese provincial Geofabrik OSM zips to GitHub Release.")
    parser.add_argument("--repo", default=os.environ.get("DATA_REPO", DATA_REPO))
    parser.add_argument("--snapshot-month", default="")
    parser.add_argument("--release-tag", default="")
    parser.add_argument("--out-dir", default=".")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    now_utc = datetime.now(timezone.utc)
    snapshot_month = args.snapshot_month.strip() or now_utc.strftime("%Y-%m")
    if not re.fullmatch(r"\d{4}-\d{2}", snapshot_month):
        raise SystemExit(f"Invalid --snapshot-month (expected YYYY-MM): {snapshot_month}")
    release_tag = args.release_tag.strip() or f"gis-data-china-{snapshot_month.replace('-', '')}"
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    print(f"=== Syncing 34 China OSM provinces -> {args.repo}@{release_tag} (month={snapshot_month}) ===", flush=True)
    if not args.dry_run:
        _ensure_release_exists(args.repo, release_tag, snapshot_month)

    records: list[dict[str, object]] = []
    sha_lines: list[str] = []
    total_bytes = 0

    with tempfile.TemporaryDirectory(prefix="osm_china_sync_") as tmp:
        tmp_dir = Path(tmp)
        for idx, prov in enumerate(PROVINCES, start=1):
            asset_name = f"{prov.id}-{snapshot_month}-free.shp.zip"
            zip_path = tmp_dir / asset_name
            t0 = time.monotonic()
            print(f"[{idx:02d}/{len(PROVINCES)}] Downloading {prov.id} ({prov.name_zh})...", flush=True)
            _download_with_curl(prov.geofabrik_url, zip_path)
            verify = _verify_geofabrik_zip(zip_path)
            size_bytes = zip_path.stat().st_size
            sha256 = _compute_sha256(zip_path)
            total_bytes += size_bytes

            if not args.dry_run:
                _upload_asset(args.repo, release_tag, zip_path)
            zip_path.unlink(missing_ok=True)

            elapsed = time.monotonic() - t0
            mb = size_bytes / (1024 * 1024)
            print(
                f"  -> OK | {mb:6.1f} MB | {verify['snapshot_date']} | "
                f"layers={verify['layer_count']} | sha256={sha256[:12]}… | {elapsed:.1f}s",
                flush=True,
            )

            github_url = f"https://github.com/{args.repo}/releases/download/{release_tag}/{asset_name}"
            records.append(
                {
                    "id": prov.id,
                    "name_zh": prov.name_zh,
                    "adcode": prov.adcode,
                    "asset_name": asset_name,
                    "github_url": github_url,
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
            sha_lines.append(f"{sha256}  {asset_name}")
            # Be polite to Geofabrik servers
            time.sleep(1.0)

    snapshot_dates = sorted({str(r["snapshot_date"]) for r in records})
    catalog = {
        "schema_version": 1,
        "data_repo": args.repo,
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
        "province_count": len(records),
        "total_size_bytes": total_bytes,
        "provinces": records,
    }

    catalog_path = out_dir / "catalog.json"
    sha_path = out_dir / "SHA256SUMS.txt"
    catalog_path.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    sha_path.write_text("\n".join(sha_lines) + "\n", encoding="utf-8")

    if not args.dry_run:
        _upload_asset(args.repo, release_tag, catalog_path)
        _upload_asset(args.repo, release_tag, sha_path)

        total_gb = total_bytes / (1024**3)
        table_rows = [
            f"| `{r['adcode']}` | {r['name_zh']} | `{r['asset_name']}` | {r['approx_mb']:.1f} MB | {r['snapshot_date']} | `{str(r['sha256'])[:12]}` |"
            for r in records
        ]
        notes = "\n".join(
            [
                f"## 中国 34 省 OpenStreetMap 底图归档（{snapshot_month}）",
                "",
                f"- **覆盖范围**：34 个省级行政区（31 内地 + 中国香港特别行政区 + 中国澳门特别行政区 + 中国台湾省）",
                f"- **总归档体积**：{total_gb:.2f} GB（全部通过 ZIP 完整度、18 图层齐全、`.shx` 索引头与 `.prj` WGS-84 校验）",
                f"- **上游快照日期范围**：`{catalog['snapshot_date_min']}` ~ `{catalog['snapshot_date_max']}`",
                f"- **数据坐标系**：`EPSG:4326`（WGS-84）",
                f"- **许可与署名**：{OSM_ATTRIBUTION}（Geofabrik 原样未修改压缩包）",
                f"- **校验清单**：见附件 `SHA256SUMS.txt` 与 `catalog.json`",
                "",
                "> 注：行政区划标准边界不在此公开 Release 中二次托管，请在 UltimateDESIGN 客户端内直连拉取教学基线，或前往[天地图官网](https://cloudcenter.tianditu.gov.cn/administrativeDivision) / [自然资源部标准地图服务](https://bzdt.ch.mnr.gov.cn/)下载最新标准底图。",
                "",
                "| 行政区代码 | 省级名称 | 资产文件名 | 大小 | 上游快照日期 | SHA-256 前缀 |",
                "|---|---|---|---|---|---|",
                *table_rows,
            ]
        )
        notes_file = out_dir / "_release_notes.md"
        notes_file.write_text(notes + "\n", encoding="utf-8")
        try:
            _run(["gh", "release", "edit", release_tag, "--repo", args.repo, "--notes-file", str(notes_file)])
        finally:
            notes_file.unlink(missing_ok=True)

    print(
        f"=== DONE: {len(records)}/34 provinces synced ({total_bytes / (1024**3):.2f} GB) -> {args.repo}@{release_tag} ===",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
