import hashlib
import json
import os
import re
from datetime import datetime, timedelta, timezone

# Load all CPNS data (prefers raw SSCASN JSON if present, else preserves non-manual items in cpns_data.js)
src_file = 'sscasn_formasi.json' if os.path.exists('sscasn_formasi.json') else (
    'sscasn_formasi_raw.json' if os.path.exists('sscasn_formasi_raw.json') else None
)


def clean_req_text(raw_text: str) -> str:
    txt = re.sub(r'<[^>]+>', ' ', raw_text or '')
    return re.sub(r'\s+', ' ', txt).strip()


def extract_syarat(x: dict) -> tuple[list[str], list[str]]:
    """Ekstrak tag kategori & daftar persyaratan khusus (di luar berkas standar)."""
    tags = set()
    khusus = []
    for p in (x.get('persyaratan') or []):
        txt = clean_req_text(p.get('nama') or '')
        if not txt:
            continue
        up = txt.upper()
        # Lewati 2 berkas universal yang ada di semua 6.048 formasi
        if up.startswith('TRANSKRIP NILAI ASLI') or up.startswith('SCAN BERWARNA SURAT LAMARAN DAN PERNYATAAN'):
            continue
        khusus.append(txt)
        if any(k in up for k in ('TOEFL', 'IELTS', 'TOEIC', 'SERTIFIKAT BAHASA')):
            tags.add('TOEFL/Bahasa')
        elif 'SERTIFIKAT' in up or 'ANKAPIN' in up or 'ATKAPIN' in up:
            tags.add('Sertifikat')
        if any(k in up for k in ('TINGGI BADAN', 'BERAT BADAN', 'BODY MASS', 'BUTA WARNA', 'KONDISI KESEHATAN', 'SURAT KETERANGAN SEHAT')):
            tags.add('Fisik/Kesehatan')
        if 'SKCK' in up or 'CATATAN KEPOLISIAN' in up:
            tags.add('SKCK')
        if 'PENEMPATAN' in up or 'MUTASI' in up:
            tags.add('Penempatan/Mutasi')
        if 'BELUM PERNAH MENIKAH' in up or 'TIDAK PERNAH MENIKAH' in up:
            tags.add('Belum Menikah')
    if str(x.get('is_butuh_str') or '') == '1':
        tags.add('Butuh STR')
    return sorted(tags), khusus


JF_KEYWORDS = (
    'ahli pertama', 'ahli muda', 'ahli madya', 'ahli utama',
    'terampil', 'mahir', 'penyelia', 'pemula', 'asisten ahli', 'lektor',
)


def detect_kategori_jabatan(x: dict) -> str:
    """Klasifikasikan jabatan ke JF (Fungsional) atau JP (Pelaksana / Non-Fungsional)."""
    if x.get('kategori_jabatan') in ('JF', 'JP'):
        return x['kategori_jabatan']
    kode = (x.get('jabatan_kode') or '').strip().upper()
    if kode.startswith('JF'):
        return 'JF'
    if kode.startswith('JP'):
        return 'JP'
    name = (x.get('nama_jabatan') or '').lower()
    return 'JF' if any(k in name for k in JF_KEYWORDS) else 'JP'


def slim(x: dict) -> dict:
    tags, khusus = extract_syarat(x)
    return {
        "id": x.get("id", ""),
        "nama_event": x.get("nama_event", ""),
        "instansi": x.get("instansi", ""),
        "jenis_formasi": x.get("jenis_formasi", ""),
        "nama_jabatan": x.get("nama_jabatan", ""),
        "kategori_jabatan": detect_kategori_jabatan(x),
        "nama_pendidikan": x.get("nama_pendidikan", ""),
        "lokasi_formasi": x.get("lokasi_formasi", ""),
        "jumlah": x.get("jumlah", 0) or 0,
        "usia_min": x.get("usia_min", 18) or 18,
        "usia_max": x.get("usia_max", 35) or 35,
        "penghasilan_min": x.get("penghasilan_min"),
        "penghasilan_max": x.get("penghasilan_max"),
        "is_disabilitas": x.get("is_disabilitas"),
        "persyaratan_count": len(x.get("persyaratan") or []),
        "syarat_tags": tags,
        "syarat_khusus": khusus,
    }


def load_existing_data_and_changelog(path: str):
    if not os.path.exists(path):
        return None, None
    with open(path, 'r', encoding='utf-8') as f:
        content = f.read()
    old_items = None
    old_changelog = None
    m_data = re.search(r'const CPNS_DATA = (\[.*?\]);\s*$', content, re.S | re.M)
    if m_data:
        try:
            old_items = json.loads(m_data.group(1))
        except Exception:
            old_items = None
    m_chg = re.search(r'const CPNS_CHANGELOG = (\{.*?\});', content, re.S)
    if m_chg:
        try:
            old_changelog = json.loads(m_chg.group(1))
        except Exception:
            old_changelog = None
    return old_items, old_changelog


def build_changelog(old_items, new_items, updated_at: str) -> dict:
    if not old_items:
        return {"updated_at": updated_at, "added": [], "removed": [], "quota_changed": []}
    old_map = {x["id"]: x for x in old_items}
    new_map = {x["id"]: x for x in new_items}

    def brief(x):
        return {
            "id": x["id"],
            "nama_jabatan": x["nama_jabatan"],
            "instansi": x["instansi"],
            "lokasi_formasi": x["lokasi_formasi"],
            "jumlah": x["jumlah"],
        }

    added = [brief(new_map[k]) for k in new_map if k not in old_map]
    removed = [brief(old_map[k]) for k in old_map if k not in new_map]
    quota_changed = []
    for k in new_map:
        if k in old_map and (new_map[k].get("jumlah") or 0) != (old_map[k].get("jumlah") or 0):
            entry = brief(new_map[k])
            entry["old_jumlah"] = old_map[k].get("jumlah") or 0
            quota_changed.append(entry)

    return {
        "updated_at": updated_at,
        "added_total": len(added),
        "removed_total": len(removed),
        "quota_changed_total": len(quota_changed),
        "added": added[:50],
        "removed": removed[:50],
        "quota_changed": quota_changed[:50],
    }


def merge_extra_formasi(cpns_items: list[dict], extra_path: str = 'extra_formasi.json') -> list[dict]:
    """Gabungkan formasi suplemen manual selama instansi tersebut belum muncul di API SSCASN."""
    if not os.path.exists(extra_path):
        return cpns_items
    with open(extra_path, encoding='utf-8') as f:
        extra = json.load(f)
    api_instansi = {(x.get('instansi') or '').strip().lower() for x in cpns_items}
    merged = list(cpns_items)
    added = 0
    for item in extra:
        inst_key = (item.get('instansi') or '').strip().lower()
        if inst_key and inst_key in api_instansi:
            continue
        item_copy = dict(item)
        item_copy['kategori_jabatan'] = detect_kategori_jabatan(item_copy)
        merged.append(item_copy)
        added += 1
    if added:
        print(f"Merged {added} supplemental entries from {extra_path}")
    return merged


old_items, old_changelog = load_existing_data_and_changelog('cpns_data.js')

if src_file:
    with open(src_file, encoding='utf-8') as f:
        all_data = json.load(f)
    items = all_data['data']
    cpns = [x for x in items if (x.get('jenis_pengadaan') or '').upper() == 'CPNS']
    slimmed = [slim(x) for x in cpns]
elif old_items is not None:
    extra_ids = set()
    if os.path.exists('extra_formasi.json'):
        with open('extra_formasi.json', encoding='utf-8') as f:
            extra_ids = {x.get('id') for x in json.load(f) if x.get('id')}
    slimmed = []
    for x in old_items:
        if x.get('id') not in extra_ids and not str(x.get('id') or '').startswith('manual-'):
            item_copy = dict(x)
            item_copy['kategori_jabatan'] = detect_kategori_jabatan(item_copy)
            slimmed.append(item_copy)
else:
    raise FileNotFoundError("Tidak ditemukan sscasn_formasi.json, sscasn_formasi_raw.json, atau cpns_data.js")

slimmed = merge_extra_formasi(slimmed)
slimmed.sort(key=lambda x: x["id"])

wib = timezone(timedelta(hours=7))
updated_at = datetime.now(wib).strftime('%d %b %Y, %H:%M WIB')

new_json = json.dumps(slimmed, ensure_ascii=False, separators=(',', ':'))
new_hash = hashlib.sha256(new_json.encode('utf-8')).hexdigest()

old_hash = None
if old_items is not None:
    old_sorted = sorted(old_items, key=lambda x: x.get("id", ""))
    old_json = json.dumps(old_sorted, ensure_ascii=False, separators=(',', ':'))
    old_hash = hashlib.sha256(old_json.encode('utf-8')).hexdigest()

if old_hash == new_hash and old_changelog is not None:
    changelog = old_changelog
else:
    changelog = build_changelog(old_items, slimmed, updated_at)

os.makedirs('cpns_vercel', exist_ok=True)
targets = ['cpns_data.js', os.path.join('cpns_vercel', 'cpns_data.js')]

pengumuman_data = []
if os.path.exists('instansi_pengumuman.json'):
    with open('instansi_pengumuman.json', 'r', encoding='utf-8') as f:
        pengumuman_data = json.load(f)
pengumuman_json = json.dumps(pengumuman_data, ensure_ascii=False, separators=(',', ':'))

for target in targets:
    with open(target, 'w', encoding='utf-8') as f:
        f.write(f'const CPNS_UPDATED_AT = {json.dumps(updated_at)};\n')
        f.write(f'const CPNS_CHANGELOG = {json.dumps(changelog, ensure_ascii=False, separators=(",", ":"))};\n')
        f.write(f'const CPNS_PENGUMUMAN = {pengumuman_json};\n')
        f.write(f'const CPNS_DATA = {new_json};\n')

print(f"Saved {len(slimmed)} CPNS records and {len(pengumuman_data)} instansi announcements to {', '.join(targets)}")
print(f"Syarat tags summary: {sum(1 for x in slimmed if x['syarat_tags'])} formasi punya tag syarat khusus")
