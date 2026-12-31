//! Bounded content detection shared by GUI routing, log scans and table imports.
use encoding_rs::{Encoding, GB18030, UTF_16BE, UTF_16LE, UTF_8, WINDOWS_1252};
use std::{fs::File, io::Read, path::Path};

#[derive(Debug, PartialEq, Eq, Clone, Copy)]
pub enum Format {
    Blf,
    Mdf,
    Ooxml,
    Xls,
    Xlsb,
    Text,
    Unknown,
}

pub fn utf16(raw: &[u8]) -> Option<&'static Encoding> {
    if raw.starts_with(b"\xff\xfe") {
        return Some(UTF_16LE);
    }
    if raw.starts_with(b"\xfe\xff") {
        return Some(UTF_16BE);
    }
    // BOM-less UTF-16: require repeated ASCII code units in a consistent byte lane.
    let mut lanes = [0; 2];
    for pair in raw.chunks_exact(2).take(2048) {
        for i in 0..2 {
            if pair[i] == 0 && matches!(pair[1 - i], 9 | 10 | 13 | 32..=126) {
                lanes[i] += 1;
            }
        }
    }
    if lanes[1] >= 4 && lanes[1] > 8 * lanes[0] {
        Some(UTF_16LE)
    } else if lanes[0] >= 4 && lanes[0] > 8 * lanes[1] {
        Some(UTF_16BE)
    } else {
        None
    }
}

pub fn legacy_encoding(raw: &[u8]) -> &'static Encoding {
    if raw.windows(2).any(|p| p[0] >= 128 && p[1] >= 128) {
        GB18030
    } else {
        WINDOWS_1252
    }
}

pub fn sniff(path: &Path, raw: &[u8]) -> Format {
    use Format::*;
    let ext = path
        .extension()
        .and_then(|s| s.to_str())
        .unwrap_or("")
        .to_ascii_lowercase();
    if raw.starts_with(b"LOGG") {
        return Blf;
    }
    if raw.starts_with(b"MDF     ") || raw.starts_with(b"UnFinMF ") {
        return Mdf;
    }
    if raw.starts_with(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1") {
        return Xls;
    }
    if raw.starts_with(b"PK\x03\x04") || raw.starts_with(b"PK\x05\x06") {
        return if ext == "xlsb" { Xlsb } else { Ooxml };
    }
    // Only override a log/Excel suffix with strong evidence of a delimited table.
    let prefix = &raw[..raw.len().min(8192)];
    let encoding = utf16(prefix).unwrap_or(UTF_8);
    let (s, _) = encoding.decode_with_bom_removal(prefix);
    if !s
        .chars()
        .any(|c| c.is_control() && !matches!(c, '\r' | '\n' | '\t'))
    {
        let rows: Vec<_> = s
            .split(['\n', '\r'])
            .map(str::trim)
            .filter(|l| !l.is_empty() && !l.starts_with(['#', '<']))
            .take(12)
            .collect();
        if [',', ';', '\t', '|']
            .iter()
            .any(|&d| rows.iter().filter(|r| r.contains(d)).count() >= 2)
        {
            return Text;
        }
    }
    match ext.as_str() {
        "csv" | "tsv" | "txt" => Text,
        "xls" => Xls,
        "xlsb" => Xlsb,
        "xlsx" | "xlsm" => Ooxml,
        "dat" | "mdf" | "mf4" => Mdf,
        "blf" => Blf,
        _ => Unknown,
    }
}

pub fn probe(path: &Path) -> Format {
    let mut buf = [0; 8192];
    let n = File::open(path)
        .and_then(|mut f| f.read(&mut buf))
        .unwrap_or(0);
    sniff(path, &buf[..n])
}
