//! Stage C (C1–C3): Native Rust Excel (`.xlsx`) & messy CSV streaming parser, previewer,
//! cleaning engine, and robust timestamp recognizer.
//!
//! Keeps full file decoding inside Rust; GUI preview is
//! strictly capped at <= 50 raw rows regardless of file size.

mod delimited;
mod excel;
use crate::input_format::{self, Format};
use std::path::Path;

use chrono::{NaiveDate, NaiveDateTime, NaiveTime, TimeZone, Timelike, Utc};
use serde::{Deserialize, Serialize};

use crate::error::CoreError;

const MAX_PREVIEW_ROWS_CAP: usize = 50;

// ---------------------------------------------------------------------------
// Minimal SHA-256 (FIPS 180-4) so we need zero extra crates for header/file fingerprints
// ---------------------------------------------------------------------------
pub(crate) fn sha256_hex(data: &[u8]) -> String {
    const K: [u32; 64] = [
        0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4,
        0xab1c5ed5, 0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe,
        0x9bdc06a7, 0xc19bf174, 0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f,
        0x4a7484aa, 0x5cb0a9dc, 0x76f988da, 0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7,
        0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967, 0x27b70a85, 0x2e1b2138, 0x4d2c6dfc,
        0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85, 0xa2bfe8a1, 0xa81a664b,
        0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070, 0x19a4c116,
        0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
        0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7,
        0xc67178f2,
    ];
    let mut h: [u32; 8] = [
        0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab,
        0x5be0cd19,
    ];
    let bit_len = (data.len() as u64).wrapping_mul(8);
    let mut buf = data.to_vec();
    buf.push(0x80);
    while (buf.len() % 64) != 56 {
        buf.push(0);
    }
    buf.extend_from_slice(&bit_len.to_be_bytes());

    for chunk in buf.chunks_exact(64) {
        let mut w = [0u32; 64];
        for i in 0..16 {
            w[i] = u32::from_be_bytes([
                chunk[i * 4],
                chunk[i * 4 + 1],
                chunk[i * 4 + 2],
                chunk[i * 4 + 3],
            ]);
        }
        for i in 16..64 {
            let s0 = w[i - 15].rotate_right(7) ^ w[i - 15].rotate_right(18) ^ (w[i - 15] >> 3);
            let s1 = w[i - 2].rotate_right(17) ^ w[i - 2].rotate_right(19) ^ (w[i - 2] >> 10);
            w[i] = w[i - 16]
                .wrapping_add(s0)
                .wrapping_add(w[i - 7])
                .wrapping_add(s1);
        }
        let [mut a, mut b, mut c, mut d, mut e, mut f, mut g, mut hh] = h;
        for i in 0..64 {
            let s1 = e.rotate_right(6) ^ e.rotate_right(11) ^ e.rotate_right(25);
            let ch = (e & f) ^ ((!e) & g);
            let t1 = hh
                .wrapping_add(s1)
                .wrapping_add(ch)
                .wrapping_add(K[i])
                .wrapping_add(w[i]);
            let s0 = a.rotate_right(2) ^ a.rotate_right(13) ^ a.rotate_right(22);
            let maj = (a & b) ^ (a & c) ^ (b & c);
            let t2 = s0.wrapping_add(maj);
            hh = g;
            g = f;
            f = e;
            e = d.wrapping_add(t1);
            d = c;
            c = b;
            b = a;
            a = t1.wrapping_add(t2);
        }
        for (slot, delta) in h.iter_mut().zip([a, b, c, d, e, f, g, hh]) {
            *slot = slot.wrapping_add(delta);
        }
    }
    let mut hex = String::with_capacity(64);
    for word in h {
        hex.push_str(&format!("{word:08x}"));
    }
    hex
}

pub(crate) fn compute_header_fingerprint(file_kind: &str, headers: &[String]) -> String {
    let mut norm = String::from(file_kind);
    for h in headers {
        norm.push('\x1f');
        norm.push_str(h.trim().to_lowercase().as_str());
    }
    sha256_hex(norm.as_bytes())
}

// ---------------------------------------------------------------------------
// Cleaning & Timestamp parsing
// ---------------------------------------------------------------------------
#[derive(Debug, Clone, Deserialize, Serialize)]
pub struct CleaningConfig {
    #[serde(default = "default_true")]
    pub strip_backticks: bool,
    #[serde(default = "default_true")]
    pub strip_quotes: bool,
    #[serde(default = "default_true")]
    pub strip_whitespace: bool,
    #[serde(default = "default_true")]
    pub skip_empty_rows: bool,
    #[serde(default = "default_comment_prefixes")]
    pub comment_prefixes: Vec<String>,
    /// 剥离时间字符串末尾的单位后缀（如 `s` / `sec` / `seconds`），仅当前一个字符是数字时生效。
    #[serde(default = "default_true")]
    pub strip_time_suffix: bool,
    #[serde(default)]
    pub decimal_comma: bool,
}

fn default_true() -> bool {
    true
}

fn default_comment_prefixes() -> Vec<String> {
    vec!["#".to_string(), "//".to_string()]
}

impl Default for CleaningConfig {
    fn default() -> Self {
        Self {
            strip_backticks: true,
            strip_quotes: true,
            strip_whitespace: true,
            skip_empty_rows: true,
            comment_prefixes: default_comment_prefixes(),
            strip_time_suffix: true,
            decimal_comma: false,
        }
    }
}

/// 剥离时间值末尾的单位后缀（`s` / `sec` / `secs` / `second` / `seconds`）。
/// 只有后缀前一个非空字符是数字时才剥离，避免误伤普通文本（如 `status` / `12ms`）。
pub(crate) fn strip_trailing_time_unit(s: &str) -> Option<&str> {
    let trimmed = s.trim_end();
    let lower = trimmed.to_ascii_lowercase();
    for suffix in ["seconds", "second", "secs", "sec", "s"] {
        if lower.ends_with(suffix) && trimmed.len() > suffix.len() {
            let head = trimmed[..trimmed.len() - suffix.len()].trim_end();
            if head.chars().last().is_some_and(|c| c.is_ascii_digit()) {
                return Some(head);
            }
        }
    }
    None
}

pub(crate) fn clean_cell(raw: &str, cfg: &CleaningConfig) -> String {
    let mut s = raw.to_string();
    if cfg.strip_whitespace {
        s = s.trim().to_string();
    }
    // Strip wrapping backticks / paired quotes (repeat twice for nested ` "..." `)
    for _ in 0..2 {
        if cfg.strip_backticks && s.len() >= 2 && s.starts_with('`') && s.ends_with('`') {
            s = s[1..s.len() - 1].to_string();
        }
        if cfg.strip_quotes && s.len() >= 2 {
            let b = s.as_bytes();
            if (b[0] == b'"' && b[b.len() - 1] == b'"')
                || (b[0] == b'\'' && b[b.len() - 1] == b'\'')
            {
                s = s[1..s.len() - 1].to_string();
            }
        }
        if cfg.strip_whitespace {
            s = s.trim().to_string();
        }
    }
    if cfg.strip_time_suffix {
        // 最多剥两轮，容忍 "33.0s sec" 这类拼接写法。
        for _ in 0..2 {
            match strip_trailing_time_unit(&s) {
                Some(head) => s = head.to_string(),
                None => break,
            }
        }
    }
    if cfg.decimal_comma && s.contains(',') && !s.contains('.') {
        let decimal = s.replace(',', ".");
        if decimal.parse::<f64>().is_ok() {
            return decimal;
        }
    }
    s
}

pub(crate) fn is_comment_or_empty_row(row: &[String], cfg: &CleaningConfig) -> bool {
    let first_non_empty = row.iter().map(|c| c.trim()).find(|c| !c.is_empty());
    let Some(first) = first_non_empty else {
        return cfg.skip_empty_rows;
    };
    cfg.comment_prefixes
        .iter()
        .any(|p| !p.is_empty() && first.starts_with(p.as_str()))
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ParsedTimeKind {
    AbsoluteUnixS,
    RelativeS,
}

fn parse_naive_datetime_flexible(s: &str, format_hint: &str) -> Option<f64> {
    let trimmed = s.trim();
    if trimmed.is_empty() {
        return None;
    }
    let fmts: &[&str] = match format_hint {
        "iso" => &[
            "%Y-%m-%d %H:%M:%S%.f",
            "%Y-%m-%dT%H:%M:%S%.f",
            "%Y-%m-%d %H:%M:%S",
            "%Y-%m-%dT%H:%M:%S",
        ],
        "slash_ymd" => &[
            "%Y/%m/%d %H:%M:%S%.f",
            "%Y/%m/%d %H:%M:%S",
            "%Y/%m/%dT%H:%M:%S%.f",
        ],
        "compact_ymd" => &["%Y%m%d%H%M%S%.f", "%Y%m%d%H%M%S", "%Y%m%d_%H%M%S%.f"],
        _ => &[
            "%Y-%m-%d %H:%M:%S%.f",
            "%Y-%m-%dT%H:%M:%S%.f",
            "%Y/%m/%d %H:%M:%S%.f",
            "%Y-%m-%d %H:%M:%S",
            "%Y/%m/%d %H:%M:%S",
            "%Y%m%d%H%M%S%.f",
            "%Y%m%d%H%M%S",
        ],
    };
    for f in fmts {
        if let Ok(ndt) = NaiveDateTime::parse_from_str(trimmed, f) {
            let dt = Utc.from_utc_datetime(&ndt);
            return Some(dt.timestamp() as f64 + dt.timestamp_subsec_nanos() as f64 * 1e-9);
        }
    }
    None
}

fn parse_time_of_day_seconds(s: &str) -> Option<f64> {
    let t = s.trim();
    if let Ok(v) = t.parse::<f64>() {
        if v.is_finite() && (0.0..1.0).contains(&v) {
            return Some(v * 86400.0);
        }
    }
    for f in ["%H:%M:%S%.f", "%H:%M:%S", "%H:%M"] {
        if let Ok(nt) = NaiveTime::parse_from_str(t, f) {
            let secs = nt.num_seconds_from_midnight() as f64 + nt.nanosecond() as f64 * 1e-9;
            return Some(secs);
        }
    }
    None
}

fn parse_date_only_unix(s: &str, date1904: bool) -> Option<f64> {
    let t = s.trim();
    if let Ok(v) = t.parse::<f64>() {
        if v.is_finite() && (20000.0..=80000.0).contains(&v) {
            let base = if date1904 { 24107.0 } else { 25569.0 };
            return Some((v.floor() - base) * 86400.0);
        }
    }
    for f in ["%Y-%m-%d", "%Y/%m/%d", "%Y%m%d"] {
        if let Ok(nd) = NaiveDate::parse_from_str(t, f) {
            if let Some(ndt) = nd.and_hms_opt(0, 0, 0) {
                return Some(Utc.from_utc_datetime(&ndt).timestamp() as f64);
            }
        }
    }
    None
}

fn elapsed_hms(text: &str) -> Option<f64> {
    let mut fields = text.split(':');
    let h = fields.next()?.parse::<u64>().ok()?;
    let m = fields.next()?.parse::<u32>().ok()?;
    let s = fields.next()?.parse::<f64>().ok()?;
    if fields.next().is_some() || m >= 60 || !(0.0..60.0).contains(&s) {
        return None;
    }
    Some(h as f64 * 3600.0 + m as f64 * 60.0 + s)
}

// Auto must not reinterpret a running counter as a calendar date once it reaches 20,000 s.
#[derive(Default)]
pub(crate) struct TimeColumn {
    relative: bool,
    unit: Option<&'static str>,
}

fn elapsed_unit(name: &str) -> Option<&'static str> {
    let n = name.trim().to_lowercase();
    if ["(ms)", "[ms]", "_ms", "毫秒", "（ms）"]
        .iter()
        .any(|u| n.ends_with(u))
    {
        Some("relative_ms")
    } else if ["(s)", "[s]", "_s", "秒", "（s）"]
        .iter()
        .any(|u| n.ends_with(u))
    {
        Some("relative_s")
    } else {
        None
    }
}

impl TimeColumn {
    pub fn header(&mut self, name: &str) {
        self.unit = elapsed_unit(name);
    }
    pub fn parse(
        &mut self,
        raw: &str,
        date: Option<&str>,
        fmt: &str,
        epoch: bool,
        tz: i64,
        cfg: &CleaningConfig,
    ) -> Option<(f64, ParsedTimeKind)> {
        let (ts, kind) = parse_timestamp_cell(raw, date, fmt, epoch, tz, cfg)?;
        if fmt == "auto" && date.is_none() {
            if self.relative || self.unit.is_some() {
                if let Ok(v) = clean_cell(raw, cfg).parse::<f64>() {
                    if self.relative || v.abs() < 9e8 {
                        self.relative = true;
                        let scale = if self.unit == Some("relative_ms") {
                            0.001
                        } else {
                            1.0
                        };
                        return Some((v * scale, ParsedTimeKind::RelativeS));
                    }
                }
            }
            if kind == ParsedTimeKind::RelativeS {
                self.relative = true;
            }
        }
        Some((ts, kind))
    }
}

pub(crate) fn parse_timestamp_cell(
    raw: &str,
    date_raw: Option<&str>,
    fmt: &str,
    date1904: bool,
    tz_offset_s: i64,
    cleaning: &CleaningConfig,
) -> Option<(f64, ParsedTimeKind)> {
    let cleaned = clean_cell(raw, cleaning);
    if cleaned.is_empty() {
        return None;
    }

    // Dual-column Date + Time merge
    if let Some(d_raw) = date_raw {
        let d_clean = clean_cell(d_raw, cleaning);
        if !d_clean.is_empty() {
            if let (Some(d_unix), Some(tod_s)) = (
                parse_date_only_unix(&d_clean, date1904),
                parse_time_of_day_seconds(&cleaned),
            ) {
                return Some((
                    d_unix + tod_s - tz_offset_s as f64,
                    ParsedTimeKind::AbsoluteUnixS,
                ));
            }
            let combined = format!("{d_clean} {cleaned}");
            if let Some(u) = parse_naive_datetime_flexible(&combined, "auto") {
                return Some((u - tz_offset_s as f64, ParsedTimeKind::AbsoluteUnixS));
            }
        }
        return None;
    }

    if matches!(fmt, "iso" | "auto" | "") {
        if let Ok(dt) = chrono::DateTime::parse_from_rfc3339(&cleaned) {
            return Some((
                dt.timestamp() as f64 + dt.timestamp_subsec_nanos() as f64 * 1e-9,
                ParsedTimeKind::AbsoluteUnixS,
            ));
        }
    }
    if matches!(fmt, "relative_hms" | "auto" | "") && cleaned.contains(':') {
        if let Some(t) = elapsed_hms(&cleaned) {
            return Some((t, ParsedTimeKind::RelativeS));
        }
        if fmt == "relative_hms" {
            return None;
        }
    } else if fmt == "relative_hms" {
        return None;
    }
    if let Some(pattern) = fmt.strip_prefix("custom:") {
        // 类似 Excel 的「自定义时间格式」：与预览走同一个解析函数。
        return crate::excel_time_format::parse_excel_datetime(&cleaned, pattern)
            .map(|u| (u - tz_offset_s as f64, ParsedTimeKind::AbsoluteUnixS));
    }
    match fmt {
        "iso" | "slash_ymd" | "compact_ymd" => parse_naive_datetime_flexible(&cleaned, fmt)
            .map(|u| (u - tz_offset_s as f64, ParsedTimeKind::AbsoluteUnixS)),
        "excel_serial_1900" => {
            let v: f64 = cleaned.parse().ok()?;
            if v.is_finite() && (20000.0..=80000.0).contains(&v) {
                Some((
                    (v - 25569.0) * 86400.0 - tz_offset_s as f64,
                    ParsedTimeKind::AbsoluteUnixS,
                ))
            } else {
                None
            }
        }
        "excel_serial_1904" => {
            let v: f64 = cleaned.parse().ok()?;
            if v.is_finite() && (20000.0..=80000.0).contains(&v) {
                Some((
                    (v - 24107.0) * 86400.0 - tz_offset_s as f64,
                    ParsedTimeKind::AbsoluteUnixS,
                ))
            } else {
                None
            }
        }
        "unix_s" => {
            let v: f64 = cleaned.parse().ok()?;
            if v.is_finite() && (9e8..=3e10).contains(&v) {
                Some((v, ParsedTimeKind::AbsoluteUnixS))
            } else {
                None
            }
        }
        "unix_ms" => {
            let v: f64 = cleaned.parse().ok()?;
            if v.is_finite() && (9e11..=3e13).contains(&v) {
                Some((v * 1e-3, ParsedTimeKind::AbsoluteUnixS))
            } else {
                None
            }
        }
        "unix_us" => {
            let v: f64 = cleaned.parse().ok()?;
            if v.is_finite() && (9e14..=3e16).contains(&v) {
                Some((v * 1e-6, ParsedTimeKind::AbsoluteUnixS))
            } else {
                None
            }
        }
        "relative_s" => {
            let v: f64 = cleaned.parse().ok()?;
            v.is_finite().then_some((v, ParsedTimeKind::RelativeS))
        }
        "relative_ms" => {
            let v: f64 = cleaned.parse().ok()?;
            v.is_finite()
                .then_some((v * 1e-3, ParsedTimeKind::RelativeS))
        }
        _ => {
            // Auto detection (never misclassify ordinary small floats as absolute Excel/Unix dates!)
            if let Some(u) = parse_naive_datetime_flexible(&cleaned, "auto") {
                return Some((u - tz_offset_s as f64, ParsedTimeKind::AbsoluteUnixS));
            }
            if let Ok(v) = cleaned.parse::<f64>() {
                if v.is_finite() {
                    if (9e14..=3e16).contains(&v) {
                        return Some((v * 1e-6, ParsedTimeKind::AbsoluteUnixS));
                    }
                    if (9e11..=3e13).contains(&v) {
                        return Some((v * 1e-3, ParsedTimeKind::AbsoluteUnixS));
                    }
                    if (9e8..=3e10).contains(&v) {
                        return Some((v, ParsedTimeKind::AbsoluteUnixS));
                    }
                    if (20000.0..=80000.0).contains(&v) {
                        let base = if date1904 { 24107.0 } else { 25569.0 };
                        return Some((
                            (v - base) * 86400.0 - tz_offset_s as f64,
                            ParsedTimeKind::AbsoluteUnixS,
                        ));
                    }
                    // Not an absolute (Unix / Excel) timestamp: treat as a relative
                    // second offset, exactly like the explicit "relative_s" format.
                    // Bench logs commonly start at 0.000; auto must not reject them.
                    return Some((v, ParsedTimeKind::RelativeS));
                }
            }
            None
        }
    }
}

// ---------------------------------------------------------------------------
// Public API Structs: Inspect & Load
// ---------------------------------------------------------------------------
#[derive(Debug, Clone, Serialize)]
pub struct ExternalSheetMeta {
    pub name: String,
    pub index: usize,
    pub valid_rows: usize,
    pub total_rows: usize,
}

#[derive(Debug, Clone, Serialize)]
pub struct TimeCandidate {
    pub col_index: usize,
    pub date_col_index: Option<usize>,
    pub name: String,
    pub format: String,
    pub is_relative: bool,
    pub success_rate: f64,
    pub monotonic_rate: f64,
    pub score: f64,
    pub sample_raw: String,
    pub sample_parsed: String,
    pub ambiguous: bool,
    pub warning: Option<String>,
}

#[derive(Debug, Clone, Serialize)]
pub struct ExternalInspectResult {
    pub file_path: String,
    pub file_kind: String,
    pub file_sha256: String,
    pub file_size: u64,
    pub encoding: String,
    pub has_bom: bool,
    pub delimiter: String,
    pub date1904: bool,
    pub sheets: Vec<ExternalSheetMeta>,
    pub selected_sheet: Option<String>,
    pub preview_rows: Vec<Vec<String>>,
    pub suggested_header_row: usize,
    pub header_columns: Vec<String>,
    pub header_fingerprint: String,
    pub time_candidates: Vec<TimeCandidate>,
}

fn suggest_header_row(rows: &[Vec<String>], cfg: &CleaningConfig) -> usize {
    for (idx, row) in rows.iter().enumerate() {
        if is_comment_or_empty_row(row, cfg) {
            continue;
        }
        let non_empty: Vec<String> = row
            .iter()
            .map(|c| clean_cell(c, cfg))
            .filter(|c| !c.is_empty())
            .collect();
        if non_empty.len() < 2 {
            continue;
        }
        // A header row typically has non-numeric text labels
        let text_count = non_empty
            .iter()
            .filter(|c| c.parse::<f64>().is_err())
            .count();
        if text_count >= 2 && (text_count * 2 >= non_empty.len()) {
            return idx;
        }
    }
    0
}

fn detect_time_candidates(
    rows: &[Vec<String>],
    header_row: usize,
    date1904: bool,
    cfg: &CleaningConfig,
) -> Vec<TimeCandidate> {
    let headers = rows.get(header_row).cloned().unwrap_or_default();
    let data_rows: Vec<&Vec<String>> = rows
        .iter()
        .skip(header_row + 1)
        .filter(|r| !is_comment_or_empty_row(r, cfg))
        .collect();
    if data_rows.is_empty() {
        return Vec::new();
    }
    let max_cols = headers
        .len()
        .max(data_rows.iter().map(|r| r.len()).max().unwrap_or(0));

    let abs_formats = [
        ("iso", false),
        ("slash_ymd", false),
        ("compact_ymd", false),
        ("unix_us", false),
        ("unix_ms", false),
        ("unix_s", false),
        (
            if date1904 {
                "excel_serial_1904"
            } else {
                "excel_serial_1900"
            },
            false,
        ),
    ];

    let mut cands: Vec<TimeCandidate> = Vec::new();

    // 1. Single-column absolute & relative time scoring
    for col in 0..max_cols {
        let col_name = headers
            .get(col)
            .map(|h| clean_cell(h, cfg))
            .unwrap_or_else(|| format!("Col{col}"));
        let low_name = col_name.to_lowercase();
        let name_looks_time = [
            "time", "date", "stamp", "ts", "时间", "日期", "时刻", "时长", "耗时", "elapsed",
            "duration",
        ]
        .iter()
        .any(|k| low_name.contains(k));

        if data_rows
            .iter()
            .all(|r| r.get(col).is_none_or(|v| v.trim().is_empty()))
        {
            continue;
        }
        let unit = elapsed_unit(&col_name);
        let mut best_abs: Option<TimeCandidate> = None;
        for &(fmt_name, is_rel) in &abs_formats {
            if unit.is_some() && fmt_name.starts_with("excel_") {
                continue;
            }
            let mut vals = Vec::new();
            let mut first_raw = String::new();
            for r in &data_rows {
                let raw = r.get(col).map(|s| s.as_str()).unwrap_or("");
                if let Some((t, _)) = parse_timestamp_cell(raw, None, fmt_name, date1904, 0, cfg) {
                    if first_raw.is_empty() {
                        first_raw = raw.to_string();
                    }
                    vals.push(t);
                }
            }
            let sr = vals.len() as f64 / data_rows.len() as f64;
            if sr < 0.7 {
                continue;
            }
            let mono = if vals.len() >= 2 {
                let inc = vals.windows(2).filter(|w| w[1] >= w[0]).count();
                inc as f64 / (vals.len() - 1) as f64
            } else {
                1.0
            };
            let is_numeric_abs = fmt_name.starts_with("unix_") || fmt_name.starts_with("excel_");
            // Guard against misidentifying ordinary voltages/counters unless column looks like time or monotonic
            if is_numeric_abs && mono < 0.85 && !name_looks_time {
                continue;
            }
            let bonus =
                if name_looks_time { 0.25 } else { 0.0 } + if !is_numeric_abs { 0.15 } else { 0.0 };
            let score = sr * 0.5 + mono * 0.35 + bonus;
            let ambiguous = is_numeric_abs && !name_looks_time;
            let warning = if ambiguous {
                Some(format!(
                    "列 '{col_name}' 识别为数值时间戳 ({fmt_name})，请人工核对非普通测量数值"
                ))
            } else {
                None
            };
            let sample_parsed = vals
                .first()
                .and_then(|&u| {
                    let secs = u.floor() as i64;
                    let nanos = ((u - secs as f64) * 1e9).round().clamp(0.0, 999_999_999.0) as u32;
                    Utc.timestamp_opt(secs, nanos)
                        .single()
                        .map(|dt| dt.format("%Y-%m-%d %H:%M:%S%.3f").to_string())
                })
                .unwrap_or_default();
            let cand = TimeCandidate {
                col_index: col,
                date_col_index: None,
                name: col_name.clone(),
                format: fmt_name.to_string(),
                is_relative: is_rel,
                success_rate: sr,
                monotonic_rate: mono,
                score,
                sample_raw: first_raw,
                sample_parsed,
                ambiguous,
                warning,
            };
            if best_abs
                .as_ref()
                .map(|b| cand.score > b.score)
                .unwrap_or(true)
            {
                best_abs = Some(cand);
            }
        }
        if let Some(c) = best_abs {
            cands.push(c);
            continue;
        }

        // Check relative time candidate (only if name looks like time or strictly increasing small numbers)
        if name_looks_time {
            let fmt = if data_rows
                .iter()
                .any(|r| r.get(col).is_some_and(|s| elapsed_hms(s.trim()).is_some()))
            {
                "relative_hms"
            } else {
                unit.unwrap_or(if low_name.contains("ms") {
                    "relative_ms"
                } else {
                    "relative_s"
                })
            };
            let mut vals = Vec::new();
            let mut first_raw = String::new();
            for r in &data_rows {
                let raw = r.get(col).map(|s| s.as_str()).unwrap_or("");
                if let Some((t, _)) = parse_timestamp_cell(raw, None, fmt, date1904, 0, cfg) {
                    if first_raw.is_empty() {
                        first_raw = raw.to_string();
                    }
                    vals.push(t);
                }
            }
            let sr = vals.len() as f64 / data_rows.len() as f64;
            if sr >= 0.8 {
                let mono = if vals.len() >= 2 {
                    vals.windows(2).filter(|w| w[1] >= w[0]).count() as f64
                        / (vals.len() - 1) as f64
                } else {
                    1.0
                };
                if mono >= 0.9 {
                    cands.push(TimeCandidate {
                        col_index: col,
                        date_col_index: None,
                        name: col_name,
                        format: fmt.to_string(),
                        is_relative: true,
                        success_rate: sr,
                        monotonic_rate: mono,
                        score: sr * 0.45 + mono * 0.30 + 0.1,
                        sample_raw: first_raw,
                        sample_parsed: format!("+{:.3}s", vals.first().copied().unwrap_or(0.0)),
                        ambiguous: false,
                        warning: Some("仅含相对时间，请配置绝对起点或手动 Δt 对齐".to_string()),
                    });
                }
            }
        }
    }

    // 2. Dual-column `Date + Time` pair detection
    let time_columns: Vec<usize> = (0..max_cols)
        .filter(|&i| {
            let name = headers.get(i).map(|s| s.to_lowercase()).unwrap_or_default();
            name.contains("time")
                || name.contains("时间")
                || name.contains("时刻")
                || data_rows.iter().any(|r| {
                    r.get(i)
                        .is_some_and(|s| s.contains(':') && parse_time_of_day_seconds(s).is_some())
                })
        })
        .collect();
    for dcol in 0..max_cols {
        if headers.get(dcol).and_then(|s| elapsed_unit(s)).is_some() {
            continue;
        }
        let mut d_ok = 0usize;
        for r in &data_rows {
            let raw = r.get(dcol).map(|s| clean_cell(s, cfg)).unwrap_or_default();
            if parse_date_only_unix(&raw, date1904).is_some() {
                d_ok += 1;
            }
        }
        if (d_ok as f64 / data_rows.len() as f64) < 0.8 {
            continue;
        }
        for &tcol in &time_columns {
            if tcol == dcol {
                continue;
            }
            let mut vals = Vec::new();
            let mut first_raw = String::new();
            for r in &data_rows {
                let dr = r.get(dcol).map(|s| s.as_str()).unwrap_or("");
                let tr = r.get(tcol).map(|s| s.as_str()).unwrap_or("");
                if let Some((t, _)) = parse_timestamp_cell(tr, Some(dr), "auto", date1904, 0, cfg) {
                    if first_raw.is_empty() {
                        first_raw = format!("{dr} {tr}");
                    }
                    vals.push(t);
                }
            }
            let sr = vals.len() as f64 / data_rows.len() as f64;
            if sr < 0.8 {
                continue;
            }
            let mono = if vals.len() >= 2 {
                vals.windows(2).filter(|w| w[1] >= w[0]).count() as f64 / (vals.len() - 1) as f64
            } else {
                1.0
            };
            let dn = headers
                .get(dcol)
                .map(|h| clean_cell(h, cfg))
                .unwrap_or_else(|| format!("Col{dcol}"));
            let tn = headers
                .get(tcol)
                .map(|h| clean_cell(h, cfg))
                .unwrap_or_else(|| format!("Col{tcol}"));
            let sample_parsed = vals
                .first()
                .and_then(|&u| {
                    let secs = u.floor() as i64;
                    let nanos = ((u - secs as f64) * 1e9).round().clamp(0.0, 999_999_999.0) as u32;
                    Utc.timestamp_opt(secs, nanos)
                        .single()
                        .map(|dt| dt.format("%Y-%m-%d %H:%M:%S%.3f").to_string())
                })
                .unwrap_or_default();
            cands.push(TimeCandidate {
                col_index: tcol,
                date_col_index: Some(dcol),
                name: format!("{dn} + {tn}"),
                format: "auto".to_string(),
                is_relative: false,
                success_rate: sr,
                monotonic_rate: mono,
                score: sr * 0.5 + mono * 0.35 + 0.30,
                sample_raw: first_raw,
                sample_parsed,
                ambiguous: false,
                warning: None,
            });
        }
    }

    cands.sort_by(|a, b| {
        b.score
            .partial_cmp(&a.score)
            .unwrap_or(std::cmp::Ordering::Equal)
            .then_with(|| a.col_index.cmp(&b.col_index))
    });
    cands
}

pub fn inspect_external_table_impl(
    path: &Path,
    requested_sheet: Option<&str>,
    max_preview_rows: usize,
) -> Result<ExternalInspectResult, CoreError> {
    inspect_with_csv_options(path, requested_sheet, max_preview_rows, "auto", "auto")
}

/// Same CSV dialect as load_external_source_impl, including explicit recipe settings.
pub(crate) fn inspect_with_csv_options(
    path: &Path,
    requested_sheet: Option<&str>,
    max_preview_rows: usize,
    encoding_hint: &str,
    delimiter_hint: &str,
) -> Result<ExternalInspectResult, CoreError> {
    if !path.is_file() {
        return Err(CoreError::blf_open(format!(
            "找不到外部数据文件：{}",
            path.display()
        )));
    }
    let raw_bytes = std::fs::read(path)
        .map_err(|e| CoreError::blf_open(format!("读取外部数据文件失败：{e}")))?;
    let file_size = raw_bytes.len() as u64;
    let file_sha256 = sha256_hex(&raw_bytes);
    let preview_cap = max_preview_rows.clamp(1, MAX_PREVIEW_ROWS_CAP);
    let cfg = CleaningConfig::default();
    let format = input_format::sniff(path, &raw_bytes);
    if matches!(format, Format::Xls | Format::Xlsb | Format::Ooxml) {
        let mut book = excel::Book::open(&raw_bytes, format)?;
        let date1904 = book.date1904;
        let (sheet_metas, selected, preview_rows) = book.preview(requested_sheet, preview_cap)?;
        let selected_name = sheet_metas[selected].name.clone();
        let header_row = suggest_header_row(&preview_rows, &cfg);
        let header_columns: Vec<String> = preview_rows
            .get(header_row)
            .map(|r| r.iter().map(|c| clean_cell(c, &cfg)).collect())
            .unwrap_or_default();
        let header_fp = compute_header_fingerprint("xlsx", &header_columns);
        let time_candidates = detect_time_candidates(&preview_rows, header_row, date1904, &cfg);

        Ok(ExternalInspectResult {
            file_path: path.to_string_lossy().to_string(),
            file_kind: "xlsx".to_string(),
            file_sha256,
            file_size,
            encoding: "utf-8".to_string(),
            has_bom: false,
            delimiter: String::new(),
            date1904,
            sheets: sheet_metas,
            selected_sheet: Some(selected_name),
            preview_rows,
            suggested_header_row: header_row,
            header_columns,
            header_fingerprint: header_fp,
            time_candidates,
        })
    } else {
        check_text_format(format)?;
        let table = delimited::Table::open(&raw_bytes, encoding_hint, delimiter_hint)?;
        let preview_rows = table
            .rows()
            .take(preview_cap)
            .collect::<Result<Vec<_>, _>>()?;
        let header_row = suggest_header_row(&preview_rows, &cfg);
        let header_columns: Vec<String> = preview_rows
            .get(header_row)
            .map(|r| r.iter().map(|c| clean_cell(c, &cfg)).collect())
            .unwrap_or_default();
        let header_fp = compute_header_fingerprint("csv", &header_columns);
        let time_candidates = detect_time_candidates(&preview_rows, header_row, false, &cfg);

        Ok(ExternalInspectResult {
            file_path: path.to_string_lossy().to_string(),
            file_kind: "csv".to_string(),
            file_sha256,
            file_size,
            encoding: table.encoding,
            has_bom: table.bom,
            delimiter: table.delimiter.to_string(),
            date1904: false,
            sheets: Vec::new(),
            selected_sheet: None,
            preview_rows,
            suggested_header_row: header_row,
            header_columns,
            header_fingerprint: header_fp,
            time_candidates,
        })
    }
}

// ---------------------------------------------------------------------------
// Full streaming load according to a declarative spec/recipe
// ---------------------------------------------------------------------------
#[derive(Debug, Clone, Deserialize, Serialize)]
pub struct ExternalColumnSpec {
    pub index: usize,
    pub key: String,
    pub name: String,
    #[serde(default)]
    pub unit: String,
}

#[derive(Debug, Clone, Deserialize)]
pub struct ExternalLoadSpec {
    pub source_id: String,
    pub path: String,
    #[serde(default)]
    pub sheet_name: Option<String>,
    #[serde(default = "default_auto")]
    pub encoding: String,
    #[serde(default = "default_auto")]
    pub delimiter: String,
    #[serde(default)]
    pub header_row: usize,
    #[serde(default)]
    pub data_start_row: Option<usize>,
    #[serde(default)]
    pub cleaning: CleaningConfig,
    pub time_col_index: usize,
    #[serde(default)]
    pub date_col_index: Option<usize>,
    #[serde(default = "default_auto")]
    pub time_format: String,
    #[serde(default)]
    pub timezone_offset_s: i64,
    #[serde(default)]
    pub origin_unix_s: Option<f64>,
    #[serde(default)]
    pub time_offset_s: f64,
    pub columns: Vec<ExternalColumnSpec>,
}

fn default_auto() -> String {
    "auto".to_string()
}

#[derive(Debug, Clone)]
pub struct LoadedExternalColumn {
    pub key: String,
    pub name: String,
    pub unit: String,
    pub raw_times: Vec<f64>,
    pub values: Vec<f64>,
    pub failed_count: u64,
}

#[derive(Debug, Clone)]
pub struct LoadedExternalSource {
    pub source_id: String,
    pub file_path: String,
    pub file_sha256: String,
    pub sheet_name: Option<String>,
    pub total_rows: u64,
    pub parsed_rows: u64,
    pub failed_time_rows: u64,
    pub is_relative: bool,
    pub origin_unix_s: Option<f64>,
    pub time_offset_s: f64,
    pub columns: Vec<LoadedExternalColumn>,
    pub(crate) table: Option<TableTimeline>,
}

#[derive(Debug, Clone)]
pub(crate) struct TableTimeline {
    pub spec: ExternalLoadSpec,
    pub shift: f64,
    pub start: f64,
    pub end: f64,
}

/// Use exactly the same sheet, CSV dialect and row order for plotting and state matching.
pub(crate) fn visit_external_rows(
    spec: &ExternalLoadSpec,
    raw_bytes: &[u8],
    mut process_row: impl FnMut(usize, Vec<String>, bool),
) -> Result<Option<String>, CoreError> {
    let path = Path::new(&spec.path);
    let format = input_format::sniff(path, raw_bytes);
    if matches!(format, Format::Xls | Format::Xlsb | Format::Ooxml) {
        let mut book = excel::Book::open(raw_bytes, format)?;
        let date1904 = book.date1904;
        let index = book.select(spec.sheet_name.as_deref())?;
        let mut r_idx = 0;
        book.visit(index, |row| {
            process_row(r_idx, row, date1904);
            r_idx += 1;
        })?;
        Ok(Some(book.sheets[index].name.clone()))
    } else {
        check_text_format(format)?;
        let table = delimited::Table::open(raw_bytes, &spec.encoding, &spec.delimiter)?;
        for (idx, row) in table.rows().enumerate() {
            process_row(idx, row?, false);
        }
        Ok(None)
    }
}

fn check_text_format(format: Format) -> Result<(), CoreError> {
    if matches!(format, Format::Blf | Format::Mdf) {
        return Err(CoreError::bad_config(
            "检测到二进制日志，请从 BLF / MDF 日志入口添加",
        ));
    }
    Ok(())
}

pub fn load_external_table_impl(
    spec: &ExternalLoadSpec,
    session_abs_origin_s: Option<f64>,
    session_raw_t_min: Option<f64>,
) -> Result<LoadedExternalSource, CoreError> {
    if spec.columns.is_empty() {
        return Err(CoreError::bad_config("外部数据导入至少需要选择 1 个数值列"));
    }
    let path = Path::new(&spec.path);
    if !path.is_file() {
        return Err(CoreError::blf_open(format!(
            "找不到外部数据文件：{}",
            path.display()
        )));
    }
    let raw_bytes = std::fs::read(path)
        .map_err(|e| CoreError::blf_open(format!("读取外部数据文件失败：{e}")))?;
    let file_sha256 = sha256_hex(&raw_bytes);
    let data_start = spec.data_start_row.unwrap_or(spec.header_row + 1);
    let mut cols_out: Vec<LoadedExternalColumn> = spec
        .columns
        .iter()
        .map(|c| LoadedExternalColumn {
            key: c.key.clone(),
            name: c.name.clone(),
            unit: c.unit.clone(),
            raw_times: Vec::new(),
            values: Vec::new(),
            failed_count: 0,
        })
        .collect();

    let mut total_rows: u64 = 0;
    let mut parsed_rows: u64 = 0;
    let mut failed_time_rows: u64 = 0;
    let mut failed_time_samples: Vec<String> = Vec::new();
    let mut time_col_header: Option<String> = None;
    let mut detected_kind: Option<ParsedTimeKind> = None;
    let mut min_raw_t = f64::INFINITY;
    let mut max_raw_t = f64::NEG_INFINITY;

    let mut time_column = TimeColumn::default();
    let process_row = |row_idx: usize, row: Vec<String>, d1904: bool| {
        if row_idx == spec.header_row {
            if let Some(name) = row.get(spec.time_col_index) {
                time_column.header(name);
            }
            time_col_header = row
                .get(spec.time_col_index)
                .map(|s| clean_cell(s, &spec.cleaning).trim().to_string())
                .filter(|s| !s.is_empty());
        }
        if row_idx < data_start {
            return;
        }
        if is_comment_or_empty_row(&row, &spec.cleaning) {
            return;
        }
        total_rows += 1;
        let t_raw = row
            .get(spec.time_col_index)
            .map(|s| s.as_str())
            .unwrap_or("");
        let d_raw = spec
            .date_col_index
            .and_then(|di| row.get(di).map(|s| s.as_str()));
        let Some((ts, kind)) = time_column.parse(
            t_raw,
            d_raw,
            &spec.time_format,
            d1904,
            spec.timezone_offset_s,
            &spec.cleaning,
        ) else {
            failed_time_rows += 1;
            if failed_time_samples.len() < 3 {
                let t_clean = clean_cell(t_raw, &spec.cleaning);
                let sample = match d_raw {
                    Some(d) => {
                        let d_clean = clean_cell(d, &spec.cleaning);
                        if d_clean.is_empty() {
                            t_clean
                        } else {
                            format!("{d_clean} {t_clean}")
                        }
                    }
                    None => t_clean,
                };
                let sample = sample.trim().to_string();
                let sample = if sample.chars().count() > 80 {
                    format!("{}…", sample.chars().take(80).collect::<String>())
                } else {
                    sample
                };
                failed_time_samples.push(sample);
            }
            return;
        };
        if detected_kind.is_none() {
            detected_kind = Some(kind);
        }
        parsed_rows += 1;
        min_raw_t = min_raw_t.min(ts);
        max_raw_t = max_raw_t.max(ts);
        for (c_spec, c_out) in spec.columns.iter().zip(cols_out.iter_mut()) {
            let raw_v = row.get(c_spec.index).map(|s| s.as_str()).unwrap_or("");
            let cleaned_v = clean_cell(raw_v, &spec.cleaning);
            if cleaned_v.is_empty() {
                c_out.failed_count += 1;
                continue;
            }
            match cleaned_v.parse::<f64>() {
                Ok(v) if v.is_finite() => {
                    c_out.raw_times.push(ts);
                    c_out.values.push(v);
                }
                _ => {
                    c_out.failed_count += 1;
                }
            }
        }
    };

    let selected_sheet = visit_external_rows(spec, &raw_bytes, process_row)?;

    if parsed_rows == 0 {
        let sheet_desc = selected_sheet
            .as_deref()
            .map(|s| format!("工作表「{s}」"))
            .unwrap_or_else(|| "CSV（无工作表）".to_string());
        let col_desc = match time_col_header.as_deref() {
            Some(h) if !h.is_empty() => format!("{}「{h}」", spec.time_col_index),
            _ => spec.time_col_index.to_string(),
        };
        let date_desc = match spec.date_col_index {
            Some(di) => format!("，日期列 {di}"),
            None => String::new(),
        };
        let fmt_desc = if spec.time_format.starts_with("custom:") {
            format!("自定义 `{}`", spec.time_format)
        } else {
            format!("`{}`", spec.time_format)
        };
        let samples = if failed_time_samples.is_empty() {
            "（无）".to_string()
        } else {
            failed_time_samples
                .iter()
                .map(|s| format!("{s:?}"))
                .collect::<Vec<_>>()
                .join("、")
        };
        return Err(CoreError::bad_config(format!(
            "外部数据文件未解析出任何有效时间行：{sheet_desc}，时间列 {col_desc}{date_desc}，时间格式 {fmt_desc}，数据行成功 {parsed_rows} / 失败 {failed_time_rows} 行，失败时间样例：{samples}。请检查表头行、清洗规则或时间列格式"
        )));
    }

    let is_relative = matches!(detected_kind, Some(ParsedTimeKind::RelativeS));
    let ext_origin_unix = if !is_relative {
        Some(min_raw_t)
    } else {
        spec.origin_unix_s
    };

    // Convert raw timestamps into PlotSession's exact native `t_raw` coordinate frame
    // (before adding user manual `time_offset_s`):
    // - If session has wall clock (`abs_orig` & `raw_min`):
    //   an external absolute timestamp `t_unix` maps to `raw_min + (t_unix - abs_orig)`.
    // - If session has no wall clock:
    //   external absolute timestamps are zero-based at their own start (`t_unix - min_raw_t`).
    // - If external is relative:
    //   uses `origin_unix_s` if provided on a wall-clock session, else anchors at `raw_min` (or 0.0).
    let base_shift = match (
        is_relative,
        session_abs_origin_s,
        session_raw_t_min,
        spec.origin_unix_s,
    ) {
        (false, Some(sess_orig), Some(raw_min), _) => raw_min - sess_orig,
        (false, Some(sess_orig), None, _) => -sess_orig,
        (false, None, Some(raw_min), _) => raw_min - min_raw_t,
        (false, None, None, _) => -min_raw_t,
        (true, Some(sess_orig), Some(raw_min), Some(ext_orig)) => raw_min + (ext_orig - sess_orig),
        (true, Some(sess_orig), None, Some(ext_orig)) => ext_orig - sess_orig,
        (true, _, Some(raw_min), _) => raw_min,
        (true, _, None, _) => 0.0,
    };

    for col in &mut cols_out {
        for t in &mut col.raw_times {
            *t += base_shift;
        }
        // Sort by timestamp if slightly out of order
        if col.raw_times.windows(2).any(|w| w[1] < w[0]) {
            let mut pairs: Vec<(f64, f64)> = col
                .raw_times
                .iter()
                .copied()
                .zip(col.values.iter().copied())
                .collect();
            pairs.sort_by(|a, b| a.0.total_cmp(&b.0));
            col.raw_times = pairs.iter().map(|p| p.0).collect();
            col.values = pairs.iter().map(|p| p.1).collect();
        }
    }

    Ok(LoadedExternalSource {
        source_id: spec.source_id.clone(),
        file_path: path.to_string_lossy().to_string(),
        file_sha256,
        sheet_name: selected_sheet,
        total_rows,
        parsed_rows,
        failed_time_rows,
        is_relative,
        origin_unix_s: ext_origin_unix,
        time_offset_s: spec.time_offset_s,
        columns: cols_out,
        table: Some(TableTimeline {
            spec: spec.clone(),
            shift: base_shift,
            start: min_raw_t + base_shift,
            end: max_raw_t + base_shift,
        }),
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use rust_xlsxwriter::Workbook;

    #[test]
    fn external_csv_messy_bom_comments_backticks_and_bad_values() {
        let tmp = tempfile::tempdir().unwrap();
        let p = tmp.path().join("bench.csv");
        let content = "\u{FEFF}# Lab Bench Log v1\n\n// Device: Chroma\n`Timestamp`,`PackVolt`,`PackCurr`\n`2026-01-01 00:00:00.000`,`400.5`,`10.0`\n`2026-01-01 00:00:01.000`,`401.2`,`bad_val`\n`2026-01-01 00:00:02.000`,`402.0`,`20.5`\n";
        std::fs::write(&p, content).unwrap();

        let insp = inspect_external_table_impl(&p, None, 50).unwrap();
        assert_eq!(insp.file_kind, "csv");
        assert!(insp.has_bom);
        assert_eq!(insp.suggested_header_row, 3);
        assert_eq!(
            insp.header_columns,
            vec!["Timestamp", "PackVolt", "PackCurr"]
        );
        assert!(!insp.time_candidates.is_empty());
        assert_eq!(insp.time_candidates[0].col_index, 0);
        assert!(!insp.time_candidates[0].is_relative);

        let spec = ExternalLoadSpec {
            source_id: "bench1".to_string(),
            path: p.to_string_lossy().to_string(),
            sheet_name: None,
            encoding: "auto".to_string(),
            delimiter: "auto".to_string(),
            header_row: 3,
            data_start_row: Some(4),
            cleaning: CleaningConfig::default(),
            time_col_index: 0,
            date_col_index: None,
            time_format: "iso".to_string(),
            timezone_offset_s: 0,
            origin_unix_s: None,
            time_offset_s: 0.0,
            columns: vec![
                ExternalColumnSpec {
                    index: 1,
                    key: "ext/bench1/PackVolt".to_string(),
                    name: "PackVolt".to_string(),
                    unit: "V".to_string(),
                },
                ExternalColumnSpec {
                    index: 2,
                    key: "ext/bench1/PackCurr".to_string(),
                    name: "PackCurr".to_string(),
                    unit: "A".to_string(),
                },
            ],
        };
        let loaded = load_external_table_impl(&spec, None, None).unwrap();
        assert_eq!(loaded.parsed_rows, 3);
        assert_eq!(loaded.columns[0].values, vec![400.5, 401.2, 402.0]);
        assert_eq!(loaded.columns[1].values, vec![10.0, 20.5]);
        assert_eq!(loaded.columns[1].failed_count, 1);
    }

    #[test]
    fn external_xlsx_multi_sheet_auto_selects_largest_sheet_and_excel_serial() {
        let tmp = tempfile::tempdir().unwrap();
        let p = tmp.path().join("multi.xlsx");
        let mut wb = Workbook::new();
        let s1 = wb.add_worksheet().set_name("Summary").unwrap();
        s1.write_string(0, 0, "Info").unwrap();
        s1.write_string(0, 1, "Value").unwrap();
        s1.write_string(1, 0, "Operator").unwrap();
        s1.write_string(1, 1, "Lab").unwrap();

        let s2 = wb.add_worksheet().set_name("ChannelData").unwrap();
        s2.write_string(0, 0, "DateTime").unwrap();
        s2.write_string(0, 1, "Temp").unwrap();
        // 46023.0 = 2026-01-01 00:00:00 in Excel 1900 serial
        for i in 0..10 {
            s2.write_number(i + 1, 0, 46023.0 + (i as f64) / 86400.0)
                .unwrap();
            s2.write_number(i + 1, 1, 25.0 + i as f64).unwrap();
        }
        wb.save(&p).unwrap();

        let insp = inspect_external_table_impl(&p, None, 50).unwrap();
        assert_eq!(insp.file_kind, "xlsx");
        assert_eq!(insp.selected_sheet.as_deref(), Some("ChannelData"));
        assert_eq!(insp.sheets.len(), 2);
        assert!(!insp.time_candidates.is_empty());
        assert_eq!(insp.time_candidates[0].format, "excel_serial_1900");
    }

    #[test]
    fn external_csv_auto_time_format_accepts_small_relative_seconds() {
        let tmp = tempfile::tempdir().unwrap();
        let p = tmp.path().join("bench_rel.csv");
        std::fs::write(&p, "Time(s),Voltage\n0.000,4.00\n0.001,4.01\n0.002,4.02\n").unwrap();

        let spec = ExternalLoadSpec {
            source_id: "bench_auto".to_string(),
            path: p.to_string_lossy().to_string(),
            sheet_name: None,
            encoding: "auto".to_string(),
            delimiter: "auto".to_string(),
            header_row: 0,
            data_start_row: Some(1),
            cleaning: CleaningConfig::default(),
            time_col_index: 0,
            date_col_index: None,
            time_format: "auto".to_string(),
            timezone_offset_s: 0,
            origin_unix_s: None,
            time_offset_s: 0.0,
            columns: vec![ExternalColumnSpec {
                index: 1,
                key: "ext/bench_auto/Voltage".to_string(),
                name: "Voltage".to_string(),
                unit: "V".to_string(),
            }],
        };
        let loaded = load_external_table_impl(&spec, None, None).unwrap();
        assert_eq!(loaded.parsed_rows, 3);
        assert!(loaded.is_relative);
        assert_eq!(loaded.columns[0].values, vec![4.0, 4.01, 4.02]);
    }
}
