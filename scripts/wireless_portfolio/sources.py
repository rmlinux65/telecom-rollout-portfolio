"""Download or load public FAA, FCC ASR, and Census extracts.

Raw archives stay in data/raw (gitignored). Filtered, carrier-neutral extracts
are written to data/public so a later run can rebuild without the network.
"""

from __future__ import annotations

import io
import json
import os
import subprocess
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "data" / "raw"
PUBLIC_DIR = ROOT / "data" / "public"

TARGET_STATES = ["TX", "OK", "LA", "AR"]
TOWER_TYPE_TOKENS = ("TOWER", "POLE", "ANTENNA", "MAST", "T-L TWR")

FAA_URL = "https://aeronav.faa.gov/Obst_Data/DAILY_DOF_CSV.ZIP"
ASR_URL = "https://data.fcc.gov/download/pub/uls/complete/r_tower.zip"
CENSUS_GAZ_URL = (
    "https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2024_Gazetteer/"
    "2024_Gaz_counties_national.zip"
)
CENSUS_POP_URL = (
    "https://www2.census.gov/programs-surveys/popest/datasets/2020-2024/"
    "counties/totals/co-est2024-alldata.csv"
)

FAA_EXTRACT = PUBLIC_DIR / "faa_dof_towers_south_central.csv"
ASR_EXTRACT = PUBLIC_DIR / "fcc_asr_structures_south_central.csv"
CENSUS_EXTRACT = PUBLIC_DIR / "census_counties_south_central.csv"
MANIFEST = PUBLIC_DIR / "SOURCE_MANIFEST.json"

USER_AGENT = "wireless-portfolio-practice/1.0 (public-data loader)"


def _download(url: str, dest: Path) -> None:
    """Download with curl. Some public FCC hosts reject the default Python user agent."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    cmd = [
        "curl",
        "-fsSL",
        "--retry",
        "3",
        "--retry-delay",
        "2",
        "--max-time",
        "180",
        "-A",
        USER_AGENT,
        "-o",
        str(tmp),
        url,
    ]
    subprocess.run(cmd, check=True)
    tmp.replace(dest)


def _allow_download() -> bool:
    return os.getenv("ALLOW_PUBLIC_DOWNLOAD", "1").strip() not in {"0", "false", "False"}


def _meters_to_feet(series: pd.Series) -> pd.Series:
    return (pd.to_numeric(series, errors="coerce") * 3.280839895).round().astype("Int64")


def _dms_to_decimal(deg, minutes, seconds, direction) -> float | None:
    try:
        value = float(deg) + float(minutes) / 60.0 + float(seconds) / 3600.0
    except (TypeError, ValueError):
        return None
    if str(direction).strip().upper() in {"S", "W"}:
        value = -value
    return round(value, 6)


def build_faa_extract(zip_path: Path) -> pd.DataFrame:
    with zipfile.ZipFile(zip_path) as zf:
        name = next(n for n in zf.namelist() if n.upper().endswith(".CSV"))
        raw = zf.read(name)
    df = pd.read_csv(io.BytesIO(raw), encoding="latin-1", low_memory=False)
    df.columns = [c.strip().upper() for c in df.columns]
    df["STATE"] = df["STATE"].astype(str).str.strip()
    df["TYPE"] = df["TYPE"].astype(str).str.strip()
    df = df[df["STATE"].isin(TARGET_STATES)].copy()
    mask = df["TYPE"].str.upper().apply(lambda t: any(tok in t for tok in TOWER_TYPE_TOKENS))
    df = df[mask].copy()
    verified = df["VERIFIED STATUS"].astype(str).str.strip().map({"O": "Verified", "U": "Unverified"})
    out = pd.DataFrame(
        {
            "oas_code": df["OAS"].astype(str).str.strip(),
            "state_code": df["STATE"],
            "city_name": df["CITY"].astype(str).str.strip().str.title(),
            "latitude": pd.to_numeric(df["LATDEC"], errors="coerce"),
            "longitude": pd.to_numeric(df["LONDEC"], errors="coerce"),
            "structure_type": df["TYPE"],
            "agl_height_ft": pd.to_numeric(df["AGL"], errors="coerce"),
            "amsl_height_ft": pd.to_numeric(df["AMSL"], errors="coerce"),
            "lighting_code": df["LIGHTING"].astype(str).str.strip(),
            "verification_status": verified.fillna("Unknown"),
            "faa_action": df["ACTION"].astype(str).str.strip(),
            "data_source": "FAA Digital Obstacle File (Public Domain)",
        }
    )
    out = out.dropna(subset=["latitude", "longitude", "oas_code"])
    out = out.drop_duplicates(subset=["oas_code"])
    out["agl_height_ft"] = out["agl_height_ft"].fillna(0).astype(int)
    out["amsl_height_ft"] = out["amsl_height_ft"].fillna(0).astype(int)
    return out.reset_index(drop=True)


def build_asr_extract(zip_path: Path) -> pd.DataFrame:
    with zipfile.ZipFile(zip_path) as zf:
        ra_lines = zf.read("RA.dat").decode("latin-1").splitlines()
        co_lines = zf.read("CO.dat").decode("latin-1").splitlines()

    ra_rows = []
    for line in ra_lines:
        p = line.split("|")
        if len(p) < 33:
            continue
        state = p[25].strip()
        if state not in TARGET_STATES:
            continue
        ra_rows.append(
            {
                "registration_number": p[3].strip(),
                "unique_system_identifier": p[4].strip(),
                "status_code": p[8].strip(),
                "date_constructed": p[12].strip(),
                "city_name": p[24].strip().title(),
                "state_code": state,
                "county_fips": p[26].strip().zfill(5) if p[26].strip() else None,
                "height_agl_ft": p[28].strip(),
                "ground_elevation_ft": p[29].strip(),
                "overall_agl_ft": p[30].strip(),
                "overall_amsl_ft": p[31].strip(),
                "structure_type": p[32].strip(),
            }
        )
    ra = pd.DataFrame(ra_rows)
    if ra.empty:
        return ra

    coords = {}
    for line in co_lines:
        p = line.split("|")
        if len(p) < 16:
            continue
        # Prefer tower coordinates (type T). Keep the first usable pair.
        usi = p[4].strip()
        coord_type = p[5].strip()
        if usi in coords and coord_type != "T":
            continue
        lat = _dms_to_decimal(p[6], p[7], p[8], p[9])
        lon = _dms_to_decimal(p[11], p[12], p[13], p[14])
        if lat is None or lon is None:
            continue
        if usi not in coords or coord_type == "T":
            coords[usi] = (lat, lon)

    ra["latitude"] = ra["unique_system_identifier"].map(lambda u: coords.get(u, (None, None))[0])
    ra["longitude"] = ra["unique_system_identifier"].map(lambda u: coords.get(u, (None, None))[1])
    ra = ra.dropna(subset=["latitude", "longitude", "registration_number"])
    ra = ra.drop_duplicates(subset=["registration_number"])

    for col in ("height_agl_ft", "ground_elevation_ft", "overall_agl_ft", "overall_amsl_ft"):
        ra[col] = _meters_to_feet(ra[col])

    constructed = pd.to_datetime(ra["date_constructed"], format="%m/%d/%Y", errors="coerce")
    ra["date_constructed"] = constructed.dt.date
    ra["data_source"] = "FCC Antenna Structure Registration (Public Domain)"
    # Drop signature names, street address, ZIP, and any entity contact fields by never selecting them.
    return ra[
        [
            "registration_number",
            "unique_system_identifier",
            "state_code",
            "city_name",
            "county_fips",
            "latitude",
            "longitude",
            "structure_type",
            "status_code",
            "height_agl_ft",
            "ground_elevation_ft",
            "overall_agl_ft",
            "overall_amsl_ft",
            "date_constructed",
            "data_source",
        ]
    ].reset_index(drop=True)


def build_census_extract(gaz_zip: Path, pop_csv: Path) -> pd.DataFrame:
    with zipfile.ZipFile(gaz_zip) as zf:
        name = next(n for n in zf.namelist() if n.lower().endswith(".txt"))
        gaz = pd.read_csv(zf.open(name), sep="\t", dtype=str)
    gaz.columns = [c.strip() for c in gaz.columns]
    gaz = gaz[gaz["USPS"].isin(TARGET_STATES)].copy()

    pop = pd.read_csv(pop_csv, encoding="latin-1", dtype=str)
    pop = pop[pop["SUMLEV"] == "050"].copy()
    pop["county_fips"] = pop["STATE"].str.zfill(2) + pop["COUNTY"].str.zfill(3)
    pop["population_2024"] = pd.to_numeric(pop["POPESTIMATE2024"], errors="coerce")

    out = pd.DataFrame(
        {
            "county_fips": gaz["GEOID"].str.zfill(5),
            "state_code": gaz["USPS"],
            "county_name": gaz["NAME"].str.strip(),
            "land_sq_mi": pd.to_numeric(gaz["ALAND_SQMI"], errors="coerce"),
            "latitude": pd.to_numeric(gaz["INTPTLAT"], errors="coerce"),
            "longitude": pd.to_numeric(gaz["INTPTLONG"], errors="coerce"),
        }
    )
    out = out.merge(pop[["county_fips", "population_2024"]], on="county_fips", how="left")
    out["data_source"] = "US Census Bureau county gazetteer and population estimates (Public Domain)"
    return out.dropna(subset=["county_fips", "latitude", "longitude"]).reset_index(drop=True)


def _fallback_census() -> pd.DataFrame:
    rows = [
        ("48113", "TX", "Dallas County", 871.0, 32.77, -96.78, 2600000),
        ("48439", "TX", "Tarrant County", 864.0, 32.77, -97.29, 2100000),
        ("48201", "TX", "Harris County", 1703.0, 29.86, -95.39, 4700000),
        ("40109", "OK", "Oklahoma County", 709.0, 35.55, -97.41, 800000),
        ("22033", "LA", "East Baton Rouge Parish", 455.0, 30.54, -91.10, 450000),
        ("05119", "AR", "Pulaski County", 759.0, 34.77, -92.31, 400000),
    ]
    return pd.DataFrame(
        rows,
        columns=[
            "county_fips",
            "state_code",
            "county_name",
            "land_sq_mi",
            "latitude",
            "longitude",
            "population_2024",
        ],
    ).assign(data_source="Census schema fallback (synthetic geography sample)")


def _fallback_faa(census: pd.DataFrame, n: int = 1500) -> pd.DataFrame:
    rng = np.random.default_rng(42)
    picks = census.sample(n=n, replace=True, random_state=42).reset_index(drop=True)
    agl = rng.integers(80, 450, size=n)
    return pd.DataFrame(
        {
            "oas_code": [f"SYN-FAA-{i:06d}" for i in range(n)],
            "state_code": picks["state_code"],
            "city_name": picks["county_name"],
            "latitude": np.round(picks["latitude"] + rng.uniform(-0.2, 0.2, size=n), 6),
            "longitude": np.round(picks["longitude"] + rng.uniform(-0.2, 0.2, size=n), 6),
            "structure_type": rng.choice(["TOWER", "POLE", "T-L TWR"], size=n),
            "agl_height_ft": agl,
            "amsl_height_ft": agl + rng.integers(300, 900, size=n),
            "lighting_code": rng.choice(["R", "D", "N"], size=n),
            "verification_status": "Fallback",
            "faa_action": "",
            "data_source": "FAA DOF schema fallback (synthetic, not a public extract)",
        }
    )


def _fallback_asr(census: pd.DataFrame, n: int = 1500) -> pd.DataFrame:
    rng = np.random.default_rng(7)
    picks = census.sample(n=n, replace=True, random_state=7).reset_index(drop=True)
    agl = rng.integers(60, 400, size=n)
    return pd.DataFrame(
        {
            "registration_number": [f"9{i:06d}" for i in range(n)],
            "unique_system_identifier": [str(9000000 + i) for i in range(n)],
            "state_code": picks["state_code"],
            "city_name": picks["county_name"],
            "county_fips": picks["county_fips"],
            "latitude": np.round(picks["latitude"] + rng.uniform(-0.2, 0.2, size=n), 6),
            "longitude": np.round(picks["longitude"] + rng.uniform(-0.2, 0.2, size=n), 6),
            "structure_type": rng.choice(["TOWER", "MTOWER", "POLE"], size=n),
            "status_code": "C",
            "height_agl_ft": agl,
            "ground_elevation_ft": rng.integers(200, 900, size=n),
            "overall_agl_ft": agl + 10,
            "overall_amsl_ft": agl + 400,
            "date_constructed": pd.NaT,
            "data_source": "FCC ASR schema fallback (synthetic, not a public extract)",
        }
    )


def _write_manifest(modes: dict) -> None:
    PUBLIC_DIR.mkdir(parents=True, exist_ok=True)
    payload = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "target_states": TARGET_STATES,
        "modes": modes,
        "notes": [
            "Extracts contain public structure and geography attributes only.",
            "FCC ASR contact names, phones, emails, and street addresses are omitted.",
            "No carrier customer records are included.",
        ],
    }
    MANIFEST.write_text(json.dumps(payload, indent=2) + "\n")


def load_public_dimensions() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, str]:
    """Return census, FAA towers, ASR structures, and a source-mode label."""
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    PUBLIC_DIR.mkdir(parents=True, exist_ok=True)
    modes = {}

    census = faa = asr = None

    if _allow_download():
        try:
            gaz_zip = RAW_DIR / "2024_Gaz_counties_national.zip"
            pop_csv = RAW_DIR / "co-est2024-alldata.csv"
            faa_zip = RAW_DIR / "DAILY_DOF_CSV.ZIP"
            asr_zip = RAW_DIR / "r_tower.zip"
            print("Downloading Census county gazetteer and population estimates...")
            _download(CENSUS_GAZ_URL, gaz_zip)
            _download(CENSUS_POP_URL, pop_csv)
            print("Downloading FAA Daily Digital Obstacle File CSV...")
            _download(FAA_URL, faa_zip)
            print("Downloading FCC ASR complete registration file...")
            _download(ASR_URL, asr_zip)
            census = build_census_extract(gaz_zip, pop_csv)
            faa = build_faa_extract(faa_zip)
            asr = build_asr_extract(asr_zip)
            census.to_csv(CENSUS_EXTRACT, index=False)
            faa.to_csv(FAA_EXTRACT, index=False)
            asr.to_csv(ASR_EXTRACT, index=False)
            modes = {"census": "downloaded", "faa": "downloaded", "asr": "downloaded"}
            _write_manifest(modes)
            print(
                f"Public extracts ready: {len(census)} counties, "
                f"{len(faa)} FAA tower-like obstacles, {len(asr)} ASR structures."
            )
            return census, faa, asr, "downloaded_public"
        except Exception as exc:  # noqa: BLE001 - loader must fall back explicitly
            print(f"Public download failed ({exc}). Trying vendored extracts...")

    if CENSUS_EXTRACT.exists() and FAA_EXTRACT.exists() and ASR_EXTRACT.exists():
        print("Loading vendored public extracts from data/public/...")
        census = pd.read_csv(CENSUS_EXTRACT, dtype={"county_fips": str})
        faa = pd.read_csv(FAA_EXTRACT, dtype={"oas_code": str})
        asr = pd.read_csv(ASR_EXTRACT, dtype={"registration_number": str, "county_fips": str})
        return census, faa, asr, "vendored_public"

    print(
        "WARNING: public source files are unavailable. "
        "Generating clearly labeled synthetic fallback records that follow the public schemas."
    )
    census = _fallback_census()
    faa = _fallback_faa(census)
    asr = _fallback_asr(census)
    return census, faa, asr, "synthetic_fallback"
