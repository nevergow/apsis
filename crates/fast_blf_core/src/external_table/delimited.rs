//! One logical-record iterator for dialect detection, preview and full imports.
use crate::{error::CoreError, input_format};
use encoding_rs::{Encoding, GB18030, UTF_8, WINDOWS_1252};
use std::{borrow::Cow, collections::HashMap};

pub(super) struct Table<'a> {
    text: Cow<'a, str>,
    offset: usize,
    pub encoding: String,
    pub bom: bool,
    pub delimiter: char,
}
const SEPARATORS: [char; 4] = [',', '\t', ';', '|'];

impl<'a> Table<'a> {
    pub fn open(raw: &'a [u8], requested: &str, delimiter: &str) -> Result<Self, CoreError> {
        let auto = requested.is_empty() || requested.eq_ignore_ascii_case("auto");
        let bom = Encoding::for_bom(raw);
        let mut enc = if auto {
            if let Some((e, _)) = bom {
                e
            } else if let Some(e) = input_format::utf16(raw) {
                e
            } else if std::str::from_utf8(raw).is_ok() {
                UTF_8
            } else {
                input_format::legacy_encoding(raw)
            }
        } else if requested.eq_ignore_ascii_case("utf-8-sig") {
            UTF_8
        } else {
            Encoding::for_label(requested.as_bytes())
                .ok_or_else(|| CoreError::bad_config(format!("不支持的文本编码 {requested}")))?
        };
        let (mut text, errors) = enc.decode_with_bom_removal(raw);
        if errors {
            if auto && enc == GB18030 {
                enc = WINDOWS_1252;
                text = enc.decode_without_bom_handling(raw).0;
            } else {
                return Err(CoreError::bad_config(format!(
                    "无法按 {} 完整解码，请检查编码或文件是否被截断",
                    enc.name()
                )));
            }
        }
        if text.contains('\0') {
            return Err(CoreError::bad_config(
                "表格中含空字节，请检查编码或文件是否为二进制日志",
            ));
        }
        let encoding = if enc == UTF_8 && bom.is_some() {
            "utf-8-sig".into()
        } else {
            enc.name().to_ascii_lowercase()
        };
        let first = text.split(['\r', '\n']).next().unwrap_or("");
        let directive = first
            .get(..4)
            .filter(|x| x.eq_ignore_ascii_case("sep="))
            .and_then(|_| first[4..].parse::<char>().ok())
            .filter(|c| SEPARATORS.contains(c));
        let offset = if directive.is_some() {
            let rest = &text[first.len()..];
            first.len()
                + if rest.starts_with("\r\n") {
                    2
                } else {
                    usize::from(!rest.is_empty())
                }
        } else {
            0
        };
        let delimiter = if delimiter.is_empty() || delimiter == "auto" {
            directive.unwrap_or_else(|| detect(&text[offset..]))
        } else {
            delimiter
                .parse::<char>()
                .ok()
                .filter(|c| SEPARATORS.contains(c))
                .ok_or_else(|| CoreError::bad_config("不支持的表格分隔符"))?
        };
        Ok(Self {
            text,
            offset,
            encoding,
            bom: bom.is_some(),
            delimiter,
        })
    }
    pub fn rows(&self) -> Rows<'_> {
        Rows::new(&self.text[self.offset..], self.delimiter)
    }
}

fn detect(s: &str) -> char {
    let mut best = (',', (0, 0, 0));
    let mut end = s.len().min(128 * 1024);
    while !s.is_char_boundary(end) {
        end -= 1
    }
    for sep in SEPARATORS {
        let mut counts = HashMap::new();
        let mut total = 0;
        for row in Rows::new(&s[..end], sep).take(60).map_while(Result::ok) {
            if row.len() < 2
                || row[0].trim_start().starts_with(['#'])
                || row[0].trim_start().starts_with("//")
            {
                continue;
            }
            total += 1;
            *counts.entry(row.len()).or_insert(0) += 1;
        }
        // Prefer regular widths. Counting raw commas mistakes decimal commas for delimiters.
        for (width, n) in counts {
            let score = (n, total, width);
            if score > best.1 {
                best = (sep, score)
            }
        }
    }
    best.0
}

pub(super) struct Rows<'a> {
    chars: std::iter::Peekable<std::str::Chars<'a>>,
    sep: char,
    record: usize,
}
impl<'a> Rows<'a> {
    fn new(s: &'a str, sep: char) -> Self {
        Self {
            chars: s.chars().peekable(),
            sep,
            record: 0,
        }
    }
}
impl Iterator for Rows<'_> {
    type Item = Result<Vec<String>, CoreError>;
    fn next(&mut self) -> Option<Self::Item> {
        self.chars.peek()?;
        self.record += 1;
        let mut row = Vec::new();
        let mut field = String::new();
        let mut quoted = false;
        while let Some(c) = self.chars.next() {
            match c {
                '"' if quoted => {
                    if self.chars.next_if_eq(&'"').is_some() {
                        field.push('"')
                    } else {
                        quoted = false
                    }
                }
                _ if quoted => field.push(c),
                '"' if field.trim().is_empty() => {
                    field.clear();
                    quoted = true;
                }
                '\n' => break,
                '\r' => {
                    self.chars.next_if_eq(&'\n');
                    break;
                }
                _ if c == self.sep => row.push(std::mem::take(&mut field)),
                _ => field.push(c),
            }
        }
        if quoted {
            return Some(Err(CoreError::bad_config(format!(
                "表格第 {} 条记录的双引号未闭合，请检查分隔符或文件是否被截断",
                self.record
            ))));
        }
        row.push(field);
        Some(Ok(row))
    }
}
