"""
Spatial, fuzzy-matched, table-aware electricity bill understanding engine.

Built to handle diverse real-world bill formats:
- Narrow thermal receipts with bilingual headers (BESCOM, TANGEDCO, etc.)
- Multi-column utility statements (PG&E, MSEDCL, KSEB, etc.)
- Digital native PDFs and tilted/noisy smartphone captures
"""

from dataclasses import dataclass, field
from datetime import datetime
from difflib import SequenceMatcher
import re
from typing import Dict, List, Optional, Tuple

from app.schemas.bill import ExtractedField, FieldConfidenceStatus, StructuredBillData
from app.services.ocr_engine import OcrToken

# Canonical provider patterns (explicit + regional clues when header is in non-Latin script)
PROVIDER_PATTERNS: List[Tuple[str, re.Pattern[str]]] = [
    ("TANGEDCO (TNPDCL)", re.compile(r"\b(tangedco|tnpdcl|tneb|tamil\s*nadu\s*(?:generation|electricity|power))\b", re.I)),
    ("BESCOM", re.compile(r"\b(bescom|8escom|bangalore\s*electricity|bengaluru\s*electricity)\b", re.I)),
    ("MSEDCL", re.compile(r"\b(msedcl|mahavitaran|mahadiscom)\b", re.I)),
    ("TATA Power", re.compile(r"\b(tata\s*power)\b", re.I)),
    ("Adani Electricity", re.compile(r"\b(adani\s*electricity)\b", re.I)),
    ("BSES Delhi", re.compile(r"\b(bses|brpl|bypl|tpddl)\b", re.I)),
    ("KSEB", re.compile(r"\b(kseb|kerala\s*state\s*electricity)\b", re.I)),
    ("TSSPDCL / TGSPDCL", re.compile(r"\b(tsspdcl|tgspdcl|tsnpdcl|tgnpdcl)\b", re.I)),
    ("CESC", re.compile(r"\b(cesc)\b", re.I)),
    ("PG&E", re.compile(r"\b(pg&e|pg\s*&\s*e|pacific\s*gas\s*(?:and|&)\s*electric)\b", re.I)),
]

REGIONAL_DISCOM_CLUES: List[Tuple[str, re.Pattern[str]]] = [
    ("BESCOM", re.compile(r"\b(bangalore|bengaluru|malleswaram|malleshwaram|gok\s*su[bh]sidy|lt2a2|lt[\s\-]?2\(?a\)?)\b", re.I)),
    ("TANGEDCO (TNPDCL)", re.compile(r"\b(chennai|coimbatore|madurai|trichy|salem|tamil\s*nadu|tnerc|white\s*meter|lt[\s\-]?ia)\b", re.I)),
    ("MSEDCL", re.compile(r"\b(mumbai|pune|nagpur|nashik|thane|maharashtra|merc)\b", re.I)),
    ("TSSPDCL / TGSPDCL", re.compile(r"\b(hyderabad|secunderabad|warangal|telangana)\b", re.I)),
    ("KSEB", re.compile(r"\b(kochi|thiruvananthapuram|kozhikode|kerala)\b", re.I)),
]

# Fuzzy label dictionary: canonical key -> list of representative labels/abbreviations
LABEL_VOCABULARY: Dict[str, List[str]] = {
    "consumer_name": ["consumer name", "customer name", "account holder", "service for"],
    "name_and_address": ["name and address", "consumer name and address", "name address"],
    "consumer_number": [
        "account id", "account no", "account number", "consumer no", "consumer number",
        "consumer id", "service no", "service number", "sc no", "usc no", "ca no", "bp no",
    ],
    "rr_number": ["rr number", "rr no"],
    "service_address": ["service address", "installation address", "premises", "address"],
    "tariff_category": ["tariff category", "tariff code", "tariff", "category", "supply type"],
    "sanctioned_load": ["sanctioned load", "sanct load", "sancl load", "connected load", "contract demand"],
    "billing_period": ["billing period", "bill period", "assessment period", "bill month"],
    "reading_date": ["reading date", "bill date", "statement date"],
    "due_date": ["due date"],
    "billing_days": ["billing days", "no of days", "bill days", "days billed"],
    "current_reading": ["pres rdg", "pres rog", "present reading", "current reading", "final reading", "closing reading"],
    "previous_reading": ["prev rdg", "previous reading", "initial reading", "opening reading"],
    "constant": ["constant", "mf", "multiplying factor"],
    "units_consumed": ["consumption", "units consumed", "billed units", "total units", "net units", "energy consumed"],
    "fixed_charges": ["fixed charges", "fixed cost", "minimum charges"],
    "energy_charges": ["energy charges", "consumption charges", "cc charges", "current electric charges"],
    "demand_charges": ["demand charges", "md charges"],
    "fac": ["f a c", "fac", "fuel adjustment"],
    "rebates": ["rebates tod charges", "rebates", "tod charges", "subsidy"],
    "pf_penalty": ["pf penalty", "power factor penalty"],
    "md_penalty": ["ex load md penalty", "excess load penalty", "md penalty"],
    "interest": ["interest"],
    "others": ["others", "other charges", "meter rent", "surcharge"],
    "tax": ["tax", "tex", "electricity tax", "duty", "taxes"],
    "current_bill_amount": [
        "current bill amt", "curr bill amt", "cbam", "cuenlbnam", "curbillamt",
        "bill amount", "total current charges",
    ],
    "arrears": ["arrears", "areara", "previous balance"],
    "credits": ["credits adj", "credits and adj", "credits"],
    "gok_subsidy": ["gok subsidy", "govt subsidy"],
    "net_amt_due": [
        "net amt due", "neamd", "nemde", "netamtdue", "total amount payable",
        "total amount due", "net payable", "amount payable", "total bill amount",
    ],
    "stop_block": ["recorded md", "power factor", "average", "bill number", "meter sl no", "mtr rdr code", "sub divn"],
}


@dataclass
class SpatialCell:
    x1: float
    x2: float
    text: str
    confidence: float


@dataclass
class SpatialRow:
    y_mid: float
    cells: List[SpatialCell] = field(default_factory=list)

    @property
    def full_text(self) -> str:
        return " | ".join(c.text for c in self.cells if c.text)

    @property
    def mean_conf(self) -> float:
        confs = [c.confidence for c in self.cells if c.confidence > 0]
        return sum(confs) / len(confs) if confs else 0.75


def _conf_status(conf: float) -> FieldConfidenceStatus:
    if conf >= 0.80:
        return "high"
    if conf >= 0.55:
        return "medium"
    if conf > 0.0:
        return "low"
    return "missing"


def _clean_numeric_token(raw: str) -> Optional[float]:
    """Parse numeric value tolerating commas and blurred hyphen-decimal like '491-87' -> 491.87."""
    s = raw.strip()
    # Fix OCR '491-87' -> '491.87' (positive decimal where dot was read as hyphen), preserve leading negative '-103.33'
    s = re.sub(r"(?<=\d)-(?=\d{2}\b)", ".", s)
    # Remove spaces inside split decimals like '23769 . 42'
    s = re.sub(r"\s+", "", s)
    s = s.replace(",", "")
    # Match optional sign + digits + optional decimal
    m = re.search(r"-?\d+(?:\.\d+)?", s)
    if not m:
        return None
    try:
        return float(m.group(0))
    except ValueError:
        return None


def _extract_numbers_in_text(text: str) -> List[float]:
    """Extract all numbers from a text string, repairing blurred '.' -> '-' / ':' and merged decimals."""
    repaired = re.sub(r"(?<=\d)[-;:](?=\d{2}\b)", ".", text)
    repaired = re.sub(r"(?<=\.\d{2})(?=\d+\.\d{2}\b)", " ", repaired)
    repaired = repaired.replace(",", "")
    nums: List[float] = []
    for m in re.finditer(r"-?\d+(?:\.\d+)?", repaired):
        try:
            nums.append(float(m.group(0)))
        except ValueError:
            continue
    return nums


def _build_rows_from_tokens(tokens: List[OcrToken]) -> List[SpatialRow]:
    """Group OcrTokens into spatial rows and column cells using normalized 0..1000 coordinates."""
    if not tokens:
        return []

    all_rows: List[SpatialRow] = []
    for p_idx in sorted({t.page for t in tokens}):
        p_tokens = sorted([t for t in tokens if t.page == p_idx], key=lambda t: (t.y_mid, t.x1))
        raw_rows: List[List[OcrToken]] = []
        for tok in p_tokens:
            placed = False
            for row in reversed(raw_rows[-4:]):
                row_y = sum(r.y_mid for r in row) / len(row)
                row_h = sum(r.height for r in row) / len(row)
                if abs(tok.y_mid - row_y) <= 0.55 * max(tok.height, row_h):
                    row.append(tok)
                    placed = True
                    break
            if not placed:
                raw_rows.append([tok])

        for r_toks in raw_rows:
            r_toks.sort(key=lambda r: r.x1)
            cells: List[SpatialCell] = []
            cur_texts = [r_toks[0].text]
            cur_confs = [r_toks[0].confidence]
            cur_x1 = r_toks[0].x1
            cur_x2 = r_toks[0].x2

            for tok in r_toks[1:]:
                if (tok.x1 - cur_x2) > 42.0:
                    cells.append(
                        SpatialCell(
                            x1=cur_x1,
                            x2=cur_x2,
                            text=" ".join(cur_texts).strip(),
                            confidence=sum(cur_confs) / len(cur_confs),
                        )
                    )
                    cur_texts = [tok.text]
                    cur_confs = [tok.confidence]
                    cur_x1 = tok.x1
                    cur_x2 = tok.x2
                else:
                    cur_texts.append(tok.text)
                    cur_confs.append(tok.confidence)
                    cur_x2 = max(cur_x2, tok.x2)

            cells.append(
                SpatialCell(
                    x1=cur_x1,
                    x2=cur_x2,
                    text=" ".join(cur_texts).strip(),
                    confidence=sum(cur_confs) / len(cur_confs),
                )
            )
            y_avg = sum(t.y_mid for t in r_toks) / len(r_toks)
            all_rows.append(SpatialRow(y_mid=y_avg + p_idx * 1000.0, cells=cells))

    return all_rows


def _build_rows_from_text(raw_text: str) -> List[SpatialRow]:
    rows: List[SpatialRow] = []
    for idx, line in enumerate(raw_text.replace("\r\n", "\n").splitlines()):
        cleaned = line.strip()
        if not cleaned:
            continue
        parts = [p.strip() for p in cleaned.split("|") if p.strip()]
        cells: List[SpatialCell] = []
        width_step = 1000.0 / max(1, len(parts))
        for c_idx, part in enumerate(parts):
            cells.append(
                SpatialCell(
                    x1=c_idx * width_step,
                    x2=(c_idx + 1) * width_step,
                    text=part,
                    confidence=0.85,
                )
            )
        rows.append(SpatialRow(y_mid=float(idx * 20), cells=cells))
    return rows


def _clean_bilingual_label_fragment(text: str) -> str:
    """
    Strip regional script / garbled non-English prefix before '/' when English label follows
    (e.g. 'xo5g/AccountD:1100157649' -> 'AccountD:1100157649', '/CuenlBnAm23769.42' -> 'CuenlBnAm23769.42').
    """
    stripped = text.strip().lstrip("/\\|•·- ")
    if "/" in stripped and not re.search(r"\d{1,2}/\d{1,2}/\d{2,4}", stripped):
        parts = [p.strip() for p in stripped.split("/") if p.strip()]
        if len(parts) >= 2:
            right = parts[-1]
            if len(re.findall(r"[A-Za-z]", right)) >= 3:
                return right
    return stripped


def _split_label_and_value(text: str) -> Tuple[str, str]:
    """
    Split concatenated or colon-separated label/value strings:
    - 'AccountD:1100157649' -> ('AccountD', '1100157649')
    - 'ConsumerNo.BLR-8829104' -> ('ConsumerNo', 'BLR-8829104')
    - 'ConsumerNoBLR-8829104' -> ('ConsumerNo', 'BLR-8829104')
    - 'CBAm23769.42' -> ('CBAm', '23769.42')
    - 'xNeAmD29269.00' -> ('xNeAmD', '29269.00')
    """
    cleaned = _clean_bilingual_label_fragment(text)
    if ":" in cleaned and not re.match(r"^\d+:\d{2}$", cleaned.strip()):
        left, right = cleaned.split(":", 1)
        return left.strip(), right.strip()

    # Check glued alphanumeric code prefixes like ConsumerNo.BLR-8829104 or ConsumerNoBLR-8829104
    m_code = re.match(
        r"^((?:consumer|account|service|rr|usc|meter)\s*(?:no\.?|id|number))\s*\.?\s*([A-Z0-9\-/]{4,})$",
        cleaned,
        re.I,
    )
    if m_code and re.search(r"\d", m_code.group(2)):
        return m_code.group(1).strip(), m_code.group(2).strip()

    # Check concatenated letter-prefix followed directly by a decimal/long number or code
    m_concat = re.match(r"^([A-Za-z.\s]{3,28}?)\s*(\d[\d,.\-/A-Za-z]{2,})$", cleaned)
    if m_concat:
        return m_concat.group(1).strip(), m_concat.group(2).strip()

    return cleaned.strip(), ""


def _norm_alpha(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def _fuzzy_match_label(label_text: str) -> Tuple[Optional[str], float]:
    """Match a noisy/abbreviated OCR label against LABEL_VOCABULARY using exact + SequenceMatcher."""
    norm = _norm_alpha(label_text)
    if not norm or len(norm) < 2:
        return None, 0.0

    # Ignore pure numeric strings
    if re.fullmatch(r"[\d\s.]+", norm):
        return None, 0.0

    best_key: Optional[str] = None
    best_score = 0.0

    # Strip up to 3-char garbled leading junk token if multi-word or camel-prefix (e.g. 'xneamd', 'xs3axname')
    candidates = [norm]
    words = norm.split()
    if len(words) >= 2 and len(words[0]) <= 6:
        candidates.append(" ".join(words[1:]))
    if len(norm) > 6 and norm.startswith(("x", "o", "2", "w")):
        candidates.append(norm[1:])

    for key, aliases in LABEL_VOCABULARY.items():
        for alias in aliases:
            for cand in candidates:
                if cand == alias:
                    return key, 0.98
                if alias in cand and len(alias) >= 4:
                    score = 0.92 if len(cand) <= len(alias) + 8 else 0.84
                    if score > best_score:
                        best_key, best_score = key, score
                else:
                    ratio = SequenceMatcher(None, cand, alias).ratio()
                    # Also try matching suffix of candidate for leading OCR noise like 'xs3axnameandaddress'
                    if len(cand) > len(alias) + 2:
                        suffix_ratio = SequenceMatcher(None, cand[-len(alias) - 2 :], alias).ratio()
                        ratio = max(ratio, suffix_ratio * 0.96)
                    if ratio > best_score:
                        best_key, best_score = key, ratio

    if best_score >= 0.66:
        return best_key, round(best_score, 3)
    return None, 0.0


def _parse_date_range(text: str) -> Tuple[Optional[str], Optional[int], float]:
    """Extract DD/MM/YY(YY) - DD/MM/YY(YY) date range and compute exact billing days."""
    # Repair '/' -> '1' inside '01/09113' style OCR date glitches when paired with a valid date
    repaired_text = re.sub(r"(\d{2}/\d{2})1(\d{2})\b", r"\1/\2", text)
    m = re.search(
        r"(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})\s*(?:to|\-|–|\.)\s*(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})",
        repaired_text,
        re.I,
    )
    if not m:
        return None, None, 0.0

    d1_str, d2_str = m.group(1), m.group(2)
    for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%d/%m/%y", "%d-%m-%y", "%m/%d/%Y", "%m/%d/%y"):
        try:
            d1 = datetime.strptime(d1_str, fmt)
            d2 = datetime.strptime(d2_str, fmt)
            delta = abs((d2 - d1).days)
            if 10 <= delta <= 185:
                return f"{d1_str} - {d2_str}", delta, 0.90
        except ValueError:
            continue
    return f"{d1_str} - {d2_str}", None, 0.72


def _parse_sanctioned_load(text: str) -> Optional[float]:
    """Extract sanctioned load in kW, supporting '0.00HP+10.00KW', '5 kW', or HP-only values."""
    kw_match = re.search(r"(\d+(?:\.\d+)?)\s*k\s*w\b", text, re.I)
    if kw_match:
        return float(kw_match.group(1))
    hp_match = re.search(r"(\d+(?:\.\d+)?)\s*h\s*p\b", text, re.I)
    if hp_match:
        hp = float(hp_match.group(1))
        if hp > 0:
            return round(hp * 0.746, 2)
    nums = _extract_numbers_in_text(text)
    if nums:
        return nums[-1]
    return None


def _parse_tariff_category(text: str) -> Optional[str]:
    up = text.upper()
    if any(k in up for k in ("COMM", "LT-V", "LTV", "LT V", "LT-3", "LT3", "NON-DOM", "NON DOM")):
        return "Commercial"
    if any(k in up for k in ("IND", "LT-III", "LT3B", "HT-")):
        return "Industrial"
    if any(k in up for k in ("DOM", "MEST", "RESID", "LT-I", "LT-2", "LT2A", "LT 2", "1A")):
        return "Domestic"
    return None


def parse_electricity_bill_text(
    raw_text: str,
    mean_ocr_confidence: float = 0.85,
    tokens: Optional[List[OcrToken]] = None,
) -> Tuple[StructuredBillData, Dict[str, ExtractedField], float, bool, List[str]]:
    """
    Rebuilt Spatial + Fuzzy + Table-Aware electricity bill parser.
    Uses OcrToken layout coordinates when available, falling back seamlessly to line-based parsing.
    """
    rows = _build_rows_from_tokens(tokens) if tokens else _build_rows_from_text(raw_text)
    full_text = raw_text or "\n".join(r.full_text for r in rows)
    ocr_scale = max(0.50, min(1.0, mean_ocr_confidence if mean_ocr_confidence > 0 else 0.75))
    warnings: List[str] = []

    # Accumulators with (value, confidence, snippet)
    found: Dict[str, Tuple[Optional[str | float | int], float, Optional[str]]] = {}

    def record(key: str, val: Optional[str | float | int], conf: float, snip: Optional[str]) -> None:
        if val is None or val == "":
            return
        prev = found.get(key)
        if prev is None or conf > prev[1]:
            found[key] = (val, conf, snip[:120] if snip else None)

    # 1. Detect Electricity Provider (explicit patterns first, regional clues second)
    for label, pat in PROVIDER_PATTERNS:
        m = pat.search(full_text)
        if m:
            record("electricity_provider", label, round(0.95 * ocr_scale, 2), m.group(0))
            break
    if "electricity_provider" not in found:
        for label, pat in REGIONAL_DISCOM_CLUES:
            m = pat.search(full_text)
            if m:
                record("electricity_provider", label, round(0.84 * ocr_scale, 2), f"Inferred from: {m.group(0)}")
                break

    # 2. Row-by-row spatial & fuzzy extraction
    other_charge_components: List[Tuple[str, float, float]] = []  # (label_key, val, conf)
    arrears_val: Optional[float] = None
    constant_val: float = 1.0

    idx = 0
    n_rows = len(rows)
    while idx < n_rows:
        row = rows[idx]
        row_text = row.full_text
        row_conf = row.mean_conf

        # Check for any date range on this row (catches '/8mR:01/07/13-01/09/13' even when label is garbled)
        if "due" not in row_text.lower() and "read" not in row_text.lower():
            bp_str, days_cnt, bp_conf = _parse_date_range(row_text)
            if bp_str:
                record("billing_period", bp_str, round(bp_conf * ocr_scale, 2), row_text)
            if days_cnt:
                record("billing_days", days_cnt, round(0.90 * ocr_scale, 2), row_text)

        # Evaluate each cell (or left-label + right-cells pair)
        # First, if row has multiple cells, treat cell[0] as potential label and cell[1..] as value;
        # ALSO handle rows where cell[0] and cell[1] are independent key:val pairs (2-column bills!).
        cell_pairs: List[Tuple[str, str, float]] = []
        if len(row.cells) == 1:
            lbl, val_part = _split_label_and_value(row.cells[0].text)
            cell_pairs.append((lbl, val_part, row.cells[0].confidence))
        elif len(row.cells) == 2:
            # Could be [Label, Value] OR [Key1: Val1, Key2: Val2]
            lbl0, val0 = _split_label_and_value(row.cells[0].text)
            lbl1, val1 = _split_label_and_value(row.cells[1].text)
            key0, sc0 = _fuzzy_match_label(lbl0)
            key1, sc1 = _fuzzy_match_label(lbl1)
            if key0 and val0 and key1 and val1:
                cell_pairs.append((lbl0, val0, row.cells[0].confidence))
                cell_pairs.append((lbl1, val1, row.cells[1].confidence))
            elif key0 and not val0:
                cell_pairs.append((lbl0, row.cells[1].text, (row.cells[0].confidence + row.cells[1].confidence) / 2.0))
            else:
                cell_pairs.append((lbl0, val0 or row.cells[1].text, row_conf))
                if key1:
                    cell_pairs.append((lbl1, val1, row.cells[1].confidence))
        else:
            # Multi-cell row: join left non-numeric as label or check individual cells
            for c_i, cell in enumerate(row.cells):
                lbl, val_part = _split_label_and_value(cell.text)
                if not val_part and c_i + 1 < len(row.cells):
                    val_part = row.cells[-1].text
                cell_pairs.append((lbl, val_part, cell.confidence))

        for lbl, val_str, c_conf in cell_pairs:
            matched_key, match_score = _fuzzy_match_label(lbl)
            if not matched_key:
                continue
            eff_conf = round(min(0.96, match_score * max(0.70, c_conf)), 2)

            if matched_key == "name_and_address":
                # Collect next 1..4 rows below until hitting next labeled field
                block_lines: List[str] = []
                look = idx + 1
                while look < min(n_rows, idx + 5):
                    nxt_text = rows[look].full_text.strip()
                    nxt_lbl, _ = _split_label_and_value(rows[look].cells[0].text)
                    nxt_key, nxt_sc = _fuzzy_match_label(nxt_lbl)
                    if nxt_key and nxt_sc >= 0.72:
                        break
                    if nxt_text:
                        block_lines.append(nxt_text)
                    look += 1
                if block_lines:
                    first_line = block_lines[0].split(",")[0].strip() if "," in block_lines[0] else block_lines[0]
                    record("consumer_name", first_line, round(0.84 * ocr_scale, 2), block_lines[0])
                    record("service_address", " ".join(block_lines), round(0.84 * ocr_scale, 2), " ".join(block_lines))
                continue

            if matched_key == "consumer_name":
                name_val = val_str.strip(" |:-")
                if not name_val and idx + 1 < n_rows:
                    name_val = rows[idx + 1].full_text.strip()
                if name_val and len(name_val) >= 2:
                    record("consumer_name", name_val, eff_conf, row_text)

            elif matched_key == "service_address":
                if val_str:
                    record("service_address", val_str.strip(" |:-"), eff_conf, row_text)

            elif matched_key in ("consumer_number", "rr_number"):
                code = re.sub(r"[^A-Za-z0-9\-/ ]", "", val_str).strip()
                if code and re.search(r"\d", code):
                    # Primary consumer/account number beats RR number fallback
                    bonus = 0.0 if matched_key == "consumer_number" else -0.10
                    record("consumer_number", code, max(0.55, round(eff_conf + bonus, 2)), row_text)

            elif matched_key == "tariff_category":
                cat = _parse_tariff_category(val_str or row_text)
                if cat:
                    record("tariff_category", cat, eff_conf, row_text)

            elif matched_key == "sanctioned_load":
                load_kw = _parse_sanctioned_load(val_str or row_text)
                if load_kw is not None and 0 < load_kw < 5000:
                    record("sanctioned_load", load_kw, eff_conf, row_text)

            elif matched_key == "billing_period":
                bp_str, days_cnt, _ = _parse_date_range(val_str or row_text)
                if bp_str:
                    record("billing_period", bp_str, eff_conf, row_text)
                elif val_str:
                    record("billing_period", val_str.strip(" |:-"), eff_conf, row_text)
                if days_cnt:
                    record("billing_days", days_cnt, round(0.88 * ocr_scale, 2), row_text)

            elif matched_key == "billing_days":
                nums = _extract_numbers_in_text(val_str)
                if nums and 1 <= int(nums[0]) <= 366:
                    record("billing_days", int(nums[0]), eff_conf, row_text)

            elif matched_key == "constant":
                nums = _extract_numbers_in_text(val_str)
                if nums and 0.1 <= nums[0] <= 10000:
                    constant_val = nums[0]

            elif matched_key in ("current_reading", "previous_reading", "units_consumed"):
                nums = _extract_numbers_in_text(val_str)
                if nums:
                    record(matched_key, nums[-1], eff_conf, row_text)

            elif matched_key in ("fixed_charges", "energy_charges"):
                nums = _extract_numbers_in_text(val_str)
                # Single-row charge if numeric value is directly on the label row (not '(Unit, Rate, Amount)')
                if nums and "unit" not in row_text.lower() and "rate" not in row_text.lower():
                    record(matched_key, round(nums[-1], 2), eff_conf, row_text)
                else:
                    # Section table mode: sum rightmost Amount column of consecutive numeric rows
                    section_total = 0.0
                    section_rows = 0
                    look = idx + 1
                    while look < n_rows:
                        r_next = rows[look]
                        r_txt = r_next.full_text.strip()
                        # Stop if row starts a new labeled section
                        first_lbl, _ = _split_label_and_value(r_next.cells[0].text)
                        nxt_key, nxt_sc = _fuzzy_match_label(first_lbl)
                        if nxt_key and nxt_sc >= 0.65:
                            break
                        # Stop if row has letters (header/next section)
                        if re.search(r"[A-Za-z]{3,}", r_txt):
                            break
                        row_nums = _extract_numbers_in_text(r_txt)
                        if len(row_nums) >= 2:
                            section_total += row_nums[-1]
                            section_rows += 1
                            look += 1
                        else:
                            break
                    if section_rows > 0:
                        record(matched_key, round(section_total, 2), round(0.88 * ocr_scale, 2), f"{section_rows} slab rows summed")
                        idx = look - 1
                        break

            elif matched_key == "demand_charges":
                nums = _extract_numbers_in_text(val_str)
                if nums:
                    record("demand_charges", round(nums[-1], 2), eff_conf, row_text)

            elif matched_key in ("others", "tax", "interest", "rebates", "pf_penalty", "md_penalty", "fac"):
                nums = _extract_numbers_in_text(val_str)
                if nums:
                    val_num = nums[-1]
                    if matched_key == "rebates" and val_num > 0:
                        val_num = -val_num
                    other_charge_components.append((matched_key, val_num, eff_conf))

            elif matched_key == "current_bill_amount":
                nums = _extract_numbers_in_text(val_str)
                if nums:
                    record("current_bill_amount", round(nums[-1], 2), eff_conf, row_text)

            elif matched_key == "net_amt_due":
                nums = _extract_numbers_in_text(val_str)
                if nums:
                    record("net_amt_due", round(nums[-1], 2), eff_conf, row_text)

            elif matched_key == "arrears":
                nums = _extract_numbers_in_text(val_str)
                if nums:
                    arrears_val = nums[-1]

        idx += 1

    # 3. Fallback text regexes for formats where text wasn't caught by row labels
    if "billing_period" not in found:
        m_mon = re.search(
            r"\b((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*[\s\-]+\d{4})\b",
            full_text,
            re.I,
        )
        if m_mon:
            record("billing_period", m_mon.group(1), round(0.75 * ocr_scale, 2), m_mon.group(0))

    if "units_consumed" not in found:
        m_u = re.search(r"\b([\d,]+(?:\.\d+)?)\s*(?:kWh|KWH|Units)\b", full_text)
        if m_u:
            u = _clean_numeric_token(m_u.group(1))
            if u is not None:
                record("units_consumed", u, round(0.78 * ocr_scale, 2), m_u.group(0))

    if "tariff_category" not in found:
        cat = _parse_tariff_category(full_text)
        if cat:
            record("tariff_category", cat, round(0.74 * ocr_scale, 2), "Tariff keyword in bill text")

    # 4. Mathematical cross-verification: Reading <-> Consumption triangle
    curr_r = found.get("current_reading", (None,))[0]
    prev_r = found.get("previous_reading", (None,))[0]
    units_r = found.get("units_consumed", (None,))[0]

    # Even if BOTH reading labels were garbled (e.g. regional script), detect consecutive pair (Curr, Prev)
    # where (Curr - Prev) * constant == Consumption!
    if units_r is not None and (curr_r is None or prev_r is None):
        expected_diff = float(units_r) / max(0.1, constant_val)
        if expected_diff > 0:
            # Collect candidate standalone/rightmost reading values from rows before Fixed/Energy Charges
            reading_candidates: List[Tuple[int, float]] = []
            for r_i, r in enumerate(rows):
                r_low = r.full_text.lower()
                if any(stop in r_low for stop in ("fixed charge", "energy charge", "bill amt", "net amt")):
                    break
                r_nums = _extract_numbers_in_text(r.cells[-1].text if r.cells else r.full_text)
                if len(r_nums) == 1 and r_nums[0] >= 0:
                    reading_candidates.append((r_i, r_nums[0]))

            if curr_r is not None and prev_r is None:
                expected_prev = float(curr_r) - expected_diff
                if expected_prev >= 0:
                    for _, val in reading_candidates:
                        if abs(val - expected_prev) <= 1.0:
                            record(
                                "previous_reading",
                                round(val, 2),
                                round(0.92 * ocr_scale, 2),
                                f"Cross-verified: {curr_r} - {val} = {units_r}",
                            )
                            break
            elif curr_r is None and prev_r is None:
                for i_c in range(len(reading_candidates) - 1):
                    r_a_idx, val_a = reading_candidates[i_c]
                    r_b_idx, val_b = reading_candidates[i_c + 1]
                    if r_b_idx - r_a_idx <= 2 and abs((val_a - val_b) - expected_diff) <= 1.0:
                        record(
                            "current_reading",
                            round(val_a, 2),
                            round(0.90 * ocr_scale, 2),
                            f"Cross-verified: {val_a} - {val_b} = {units_r}",
                        )
                        record(
                            "previous_reading",
                            round(val_b, 2),
                            round(0.90 * ocr_scale, 2),
                            f"Cross-verified: {val_a} - {val_b} = {units_r}",
                        )
                        break

    if units_r is None and curr_r is not None and prev_r is not None and float(curr_r) >= float(prev_r):
        derived_u = round((float(curr_r) - float(prev_r)) * constant_val, 2)
        record("units_consumed", derived_u, 0.80, f"Derived from readings: {curr_r} - {prev_r}")
        warnings.append("Units consumed was derived from Current Reading minus Previous Reading; please confirm.")

    # 5. Aggregate other_charges cleanly (Taxes + Others + Interest + Penalties + Rebates)
    if other_charge_components:
        non_zero_sum = round(sum(v for _, v, _ in other_charge_components), 2)
        avg_other_conf = round(sum(c for _, _, c in other_charge_components) / len(other_charge_components), 2)
        if non_zero_sum >= 0:
            record(
                "other_charges",
                non_zero_sum,
                avg_other_conf,
                " + ".join(f"{k}:{v:g}" for k, v, _ in other_charge_components if v != 0),
            )

    # 6. Resolve Total Bill Amount (prefer Current Bill Amt when arrears exist; otherwise Net Amt Due)
    curr_amt_entry = found.get("current_bill_amount")
    net_due_entry = found.get("net_amt_due")
    if curr_amt_entry and curr_amt_entry[0] is not None:
        record("total_bill_amount", curr_amt_entry[0], curr_amt_entry[1], curr_amt_entry[2])
        if net_due_entry and net_due_entry[0] is not None and net_due_entry[0] != curr_amt_entry[0] and arrears_val:
            warnings.append(
                f"Used Current Bill Amount (Rs {float(curr_amt_entry[0]):,.2f}) instead of Net Amount Due "
                f"(Rs {float(net_due_entry[0]):,.2f}) because Rs {arrears_val:,.2f} in arrears were detected."
            )
    elif net_due_entry and net_due_entry[0] is not None:
        record("total_bill_amount", net_due_entry[0], net_due_entry[1], net_due_entry[2])

    # 7. Infer Billing Days when cycle keyword is present
    if "billing_days" not in found:
        if re.search(r"\bbi[\s\-]?monthly\b", full_text, re.I):
            record("billing_days", 60, 0.82, "bi-monthly cycle detected")
        elif re.search(r"\bmonthly\s*(?:statement|bill|cycle|assessment)\b", full_text, re.I):
            record("billing_days", 30, 0.74, "monthly statement detected")
        else:
            prov_str = str(found.get("electricity_provider", ("",))[0] or "")
            if "TANGEDCO" in prov_str:
                cat_str = str(found.get("tariff_category", ("Domestic",))[0] or "")
                days_default = 30 if cat_str in ("Commercial", "Industrial") else 60
                record("billing_days", days_default, 0.60, f"TANGEDCO {cat_str.lower()} default cycle")

    # Assemble StructuredBillData
    def val_of(k: str):
        return found[k][0] if k in found else None

    structured = StructuredBillData(
        consumer_name=str(val_of("consumer_name")) if val_of("consumer_name") is not None else None,
        consumer_number=str(val_of("consumer_number")) if val_of("consumer_number") is not None else None,
        electricity_provider=str(val_of("electricity_provider")) if val_of("electricity_provider") is not None else None,
        service_address=str(val_of("service_address")) if val_of("service_address") is not None else None,
        tariff_category=str(val_of("tariff_category") or "Domestic"),
        billing_period=str(val_of("billing_period")) if val_of("billing_period") is not None else None,
        previous_reading=float(val_of("previous_reading")) if val_of("previous_reading") is not None else None,
        current_reading=float(val_of("current_reading")) if val_of("current_reading") is not None else None,
        units_consumed=float(val_of("units_consumed")) if val_of("units_consumed") is not None else None,
        fixed_charges=float(val_of("fixed_charges")) if val_of("fixed_charges") is not None else None,
        energy_charges=float(val_of("energy_charges")) if val_of("energy_charges") is not None else None,
        demand_charges=float(val_of("demand_charges")) if val_of("demand_charges") is not None else None,
        other_charges=float(val_of("other_charges")) if val_of("other_charges") is not None else None,
        total_bill_amount=float(val_of("total_bill_amount")) if val_of("total_bill_amount") is not None else None,
        sanctioned_load=float(val_of("sanctioned_load")) if val_of("sanctioned_load") is not None else None,
        billing_days=int(val_of("billing_days")) if val_of("billing_days") is not None else None,
    )

    all_keys = [
        "consumer_name",
        "consumer_number",
        "electricity_provider",
        "service_address",
        "tariff_category",
        "billing_period",
        "previous_reading",
        "current_reading",
        "units_consumed",
        "fixed_charges",
        "energy_charges",
        "demand_charges",
        "other_charges",
        "total_bill_amount",
        "sanctioned_load",
        "billing_days",
    ]

    field_confidence: Dict[str, ExtractedField] = {}
    for k in all_keys:
        v = getattr(structured, k)
        if k in found and v is not None:
            _, c, snip = found[k]
            field_confidence[k] = ExtractedField(
                value=v,
                confidence=c,
                status=_conf_status(c),
                source_snippet=snip,
            )
        else:
            field_confidence[k] = ExtractedField(
                value=None if k != "tariff_category" else structured.tariff_category,
                confidence=0.0,
                status="missing",
                source_snippet=None,
            )

    critical_keys = ["units_consumed", "total_bill_amount", "billing_days"]
    critical_scores = [field_confidence[k].confidence for k in critical_keys]
    non_missing_scores = [f.confidence for f in field_confidence.values() if f.status != "missing"]
    overall_conf = round(
        0.65 * (sum(critical_scores) / len(critical_scores))
        + 0.35 * (sum(non_missing_scores) / max(1, len(non_missing_scores))),
        2,
    )

    if structured.units_consumed is None:
        warnings.append("Units Consumed (kWh) could not be extracted confidently. Please enter it before generating estimates.")
    if structured.total_bill_amount is None:
        warnings.append("Total Bill Amount could not be extracted confidently. Please confirm the bill amount.")
    if structured.billing_days is None:
        warnings.append("Billing Days not found on the bill. Please confirm whether the cycle is 30 days (monthly) or 60 days (bi-monthly).")
    if "tariff_category" not in found:
        warnings.append("Tariff Category was not explicitly detected; defaulted to Domestic for review.")

    needs_confirmation = (
        structured.units_consumed is None
        or structured.total_bill_amount is None
        or structured.billing_days is None
        or field_confidence["units_consumed"].confidence < 0.75
        or field_confidence["total_bill_amount"].confidence < 0.75
        or overall_conf < 0.75
    )

    return structured, field_confidence, overall_conf, needs_confirmation, warnings
