use crate::{error::CoreError, external_xls, input_format::Format};
use quick_xml::{
    events::{BytesStart, Event},
    Reader, XmlVersion,
};
use std::collections::HashMap;
use std::io::{Cursor, Read};

// OOXML producers (notably Open XML SDK) may prefix every element.
// Read local names in all parts, including the cells and shared strings.
fn xml_error(e: impl std::fmt::Display) -> CoreError {
    CoreError::bad_config(format!("无法解析 .xlsx 内部 XML：{e}"))
}

fn xml_part(bytes: &[u8]) -> Result<std::borrow::Cow<'_, str>, CoreError> {
    let enc = if bytes.starts_with(b"\xff\xfe") || bytes.starts_with(b"<\0") {
        encoding_rs::UTF_16LE
    } else if bytes.starts_with(b"\xfe\xff") || bytes.starts_with(b"\0<") {
        encoding_rs::UTF_16BE
    } else {
        encoding_rs::UTF_8
    };
    let (text, errors) = enc.decode_with_bom_removal(bytes);
    if errors {
        return Err(xml_error("字符编码无效"));
    }
    Ok(text)
}

fn xml_attr(tag: &BytesStart<'_>, name: &str) -> Result<Option<String>, CoreError> {
    for attr in tag.attributes() {
        let attr = attr.map_err(xml_error)?;
        if attr.key.local_name().as_ref() == name {
            return Ok(Some(
                attr.normalized_value(XmlVersion::Implicit1_0)
                    .map_err(xml_error)?
                    .into_owned(),
            ));
        }
    }
    Ok(None)
}

fn append_xml_text(out: &mut String, event: Event<'_>) -> Result<(), CoreError> {
    match event {
        Event::Text(t) => out.push_str(&t.xml10_content()),
        Event::CData(t) => out.push_str(&t.xml10_content()),
        Event::GeneralRef(r) => {
            if let Some(ch) = r.resolve_char_ref().map_err(xml_error)? {
                out.push(ch);
            } else {
                out.push_str(
                    quick_xml::escape::resolve_predefined_entity(&r.xml10_content())
                        .ok_or_else(|| xml_error("未知字符实体"))?,
                );
            }
        }
        _ => {}
    }
    Ok(())
}

fn col_ref_to_index(cell_ref: &str) -> Option<usize> {
    let mut col: usize = 0;
    let mut saw = false;
    for ch in cell_ref.trim().trim_start_matches('$').bytes() {
        if ch.is_ascii_alphabetic() {
            saw = true;
            let v = (ch.to_ascii_uppercase() - b'A') as usize + 1;
            col = col.checked_mul(26)?.checked_add(v)?;
        } else {
            break;
        }
    }
    if saw && col > 0 {
        Some(col - 1)
    } else {
        None
    }
}

fn parse_shared_strings(bytes: &[u8]) -> Result<Vec<String>, CoreError> {
    let xml = xml_part(bytes)?;
    let mut reader = Reader::from_str(&xml);
    reader.config_mut().expand_empty_elements = true;
    let mut out = Vec::new();
    let mut combined = String::new();
    let mut closed = false;
    let mut in_text = false;
    let mut phonetic = false;
    loop {
        match reader.read_event().map_err(xml_error)? {
            Event::Start(tag) if tag.local_name().as_ref() == "rPh" => phonetic = true,
            Event::End(tag) if tag.local_name().as_ref() == "rPh" => phonetic = false,
            Event::Start(tag) if tag.local_name().as_ref() == "t" && !phonetic => in_text = true,
            Event::End(tag) if tag.local_name().as_ref() == "t" => in_text = false,
            Event::End(tag) if tag.local_name().as_ref() == "si" => {
                out.push(std::mem::take(&mut combined));
            }
            Event::End(tag) if tag.local_name().as_ref() == "sst" => closed = true,
            Event::Eof if closed => return Ok(out),
            Event::Eof => return Err(xml_error("共享字符串表 XML 不完整")),
            e if in_text => append_xml_text(&mut combined, e)?,
            _ => {}
        }
    }
}

fn stream_xlsx_sheet_rows(
    bytes: &[u8],
    shared: &[String],
    mut cb: impl FnMut(Vec<String>),
) -> Result<(), CoreError> {
    let xml = xml_part(bytes)?;
    let mut reader = Reader::from_str(&xml);
    reader.config_mut().expand_empty_elements = true;
    let mut cells = Vec::new();
    let mut col = 0;
    let mut kind = String::new();
    let mut value = String::new();
    let mut capture = false;
    let mut in_row = false;
    let mut in_cell = false;
    let mut phonetic = false;
    let mut next_col = 0;
    let mut closed = false;
    loop {
        match reader.read_event().map_err(xml_error)? {
            Event::Start(tag) => match tag.local_name().as_ref() {
                "row" => {
                    in_row = true;
                    next_col = 0;
                }
                "rPh" => phonetic = true,
                "c" if in_row => {
                    in_cell = true;
                    col = match xml_attr(&tag, "r")? {
                        Some(r) if !r.is_empty() => {
                            col_ref_to_index(&r).ok_or_else(|| xml_error("无效的单元格列坐标"))?
                        }
                        _ => next_col,
                    };
                    if col >= 16384 {
                        return Err(xml_error("单元格列超出 Excel 范围 XFD"));
                    }
                    next_col = col + 1;
                    kind = xml_attr(&tag, "t")?.unwrap_or_default();
                    value.clear();
                }
                "v" if in_cell => capture = true,
                "t" if in_cell && !phonetic && kind == "inlineStr" => capture = true,
                _ => {}
            },
            Event::End(tag) => match tag.local_name().as_ref() {
                "t" | "v" => capture = false,
                "rPh" => phonetic = false,
                "worksheet" => closed = true,
                "c" if in_cell => {
                    in_cell = false;
                    if col >= cells.len() {
                        cells.resize(col + 1, String::new());
                    }
                    cells[col] = if kind == "s" && !value.trim().is_empty() {
                        value
                            .trim()
                            .parse::<usize>()
                            .ok()
                            .and_then(|idx| shared.get(idx))
                            .cloned()
                            .ok_or_else(|| xml_error("共享字符串索引无效或缺少共享字符串表"))?
                    } else if kind == "e" {
                        String::new()
                    } else if kind == "b" && value.trim().eq_ignore_ascii_case("true") {
                        "1".into()
                    } else if kind == "b" && value.trim().eq_ignore_ascii_case("false") {
                        "0".into()
                    } else {
                        std::mem::take(&mut value)
                    };
                }
                "row" => {
                    in_row = false;
                    cb(std::mem::take(&mut cells));
                }
                _ => {}
            },
            Event::Eof if closed => return Ok(()),
            Event::Eof => return Err(xml_error("工作表缺失或 XML 不完整")),
            e if capture => append_xml_text(&mut value, e)?,
            _ => {}
        }
    }
}

struct Package<'a> {
    zip: zip::ZipArchive<Cursor<&'a [u8]>>,
    parts: HashMap<String, usize>,
}
fn package_error(e: impl std::fmt::Display) -> CoreError {
    CoreError::bad_config(format!(
        "Excel 压缩包无法读取，请检查文件是否完整或另存为未加密的 .xlsx（{e}）"
    ))
}
const LIMIT: u64 = 256 * 1024 * 1024;

impl<'a> Package<'a> {
    fn open(raw: &'a [u8]) -> Result<Self, CoreError> {
        let zip = zip::ZipArchive::new(Cursor::new(raw)).map_err(package_error)?;
        if (raw.len() as u64).saturating_sub(zip.central_directory_start())
            > 32 * 1024 * 1024 + 65557
        {
            return Err(package_error("ZIP 中央目录过大"));
        }
        let mut parts = HashMap::new();
        for (i, name) in zip.file_names().enumerate() {
            let name = name.map_err(package_error)?.replace('\\', "/");
            if name.ends_with('/') {
                continue;
            }
            let key = name
                .trim_start_matches('/')
                .trim_start_matches("./")
                .to_ascii_lowercase();
            if parts.insert(key, i).is_some() {
                return Err(package_error("压缩包中有重名文件"));
            }
        }
        Ok(Self { zip, parts })
    }
    fn lookup(&self, path: &str) -> Option<usize> {
        self.parts
            .get(&path.to_ascii_lowercase())
            .copied()
            .or_else(|| {
                let decoded = percent_encoding::percent_decode_str(path)
                    .decode_utf8()
                    .ok()?;
                self.parts.get(&decoded.to_ascii_lowercase()).copied()
            })
    }
    fn read(&mut self, path: &str) -> Result<Vec<u8>, CoreError> {
        let idx = self
            .lookup(path)
            .ok_or_else(|| package_error(format!("缺少内部文件 {path}")))?;
        let entry = self.zip.by_index(idx).map_err(package_error)?;
        let size = entry.size();
        if size > LIMIT {
            return Err(package_error("单个内部文件超过 256 MiB，请拆分工作表"));
        }
        let mut out = Vec::with_capacity(size.min(4 * 1024 * 1024) as usize);
        entry
            .take(size + 1)
            .read_to_end(&mut out)
            .map_err(package_error)?;
        if out.len() as u64 != size {
            return Err(package_error("内部文件长度不符"));
        }
        Ok(out)
    }
    fn relationships(&mut self, part: &str) -> Result<HashMap<String, Relationship>, CoreError> {
        let (base, file) = part
            .rsplit_once('/')
            .map_or(("", part), |(dir, name)| (&part[..dir.len() + 1], name));
        let rels = format!("{base}_rels/{file}.rels");
        let mut items = HashMap::new();
        if self.lookup(&rels).is_none() {
            return Ok(items);
        }
        let bytes = self.read(&rels)?;
        let xml = xml_part(&bytes)?;
        let mut reader = Reader::from_str(&xml);
        loop {
            match reader.read_event().map_err(xml_error)? {
                Event::Start(t) | Event::Empty(t) if t.local_name().as_ref() == "Relationship" => {
                    let (Some(id), Some(target)) = (xml_attr(&t, "Id")?, xml_attr(&t, "Target")?)
                    else {
                        continue;
                    };
                    let kind = xml_attr(&t, "Type")?.unwrap_or_default();
                    let kind = kind.rsplit('/').next().unwrap_or_default().to_string();
                    let external = xml_attr(&t, "TargetMode")?
                        .is_some_and(|m| m.eq_ignore_ascii_case("external"));
                    // Only resolve internal parts used for table reads. Never open external targets.
                    if !matches!(
                        kind.as_str(),
                        "worksheet" | "officeDocument" | "sharedStrings" | ""
                    ) || external
                    {
                        items.insert(id, Relationship { kind, target: None });
                        continue;
                    }
                    let target = target.replace('\\', "/");
                    let mut components: Vec<&str> = if target.starts_with('/') {
                        Vec::new()
                    } else {
                        base.split('/').filter(|v| !v.is_empty()).collect()
                    };
                    for seg in target.split('/') {
                        match seg {
                            "" | "." => {}
                            ".." => {
                                components
                                    .pop()
                                    .ok_or_else(|| xml_error("内部路径越过工作簿根目录"))?;
                            }
                            _ => components.push(seg),
                        }
                    }
                    let mut full = components.join("/");
                    if self.lookup(&full).is_none()
                        && target.starts_with("xl/")
                        && self.lookup(&target).is_some()
                    {
                        full = target;
                    }
                    items.insert(
                        id,
                        Relationship {
                            kind,
                            target: Some(full),
                        },
                    );
                }
                Event::Eof => return Ok(items),
                _ => {}
            }
        }
    }
}
struct Relationship {
    kind: String,
    target: Option<String>,
}
pub(super) struct Sheet {
    pub name: String,
    hidden: bool,
    target: String,
}
enum Source<'a> {
    Xml(Package<'a>, Vec<String>),
    Binary(Vec<external_xls::BinarySheet>),
}
pub(super) struct Book<'a> {
    source: Source<'a>,
    pub sheets: Vec<Sheet>,
    pub date1904: bool,
}
use super::{is_comment_or_empty_row, CleaningConfig, ExternalSheetMeta};
type Preview = (Vec<ExternalSheetMeta>, usize, Vec<Vec<String>>);

impl<'a> Book<'a> {
    pub fn open(raw: &'a [u8], format: Format) -> Result<Self, CoreError> {
        let prefix = if raw.starts_with(b"PK") {
            String::new()
        } else {
            String::from_utf8_lossy(&raw[..raw.len().min(256)]).to_ascii_lowercase()
        };
        if prefix.contains("<html") || prefix.contains("<table") || prefix.contains("<?xml") {
            return Err(CoreError::bad_config(
                "检测到 HTML 或 XML 文本表格，请在 Excel 中另存为 .xlsx 或 CSV",
            ));
        }
        let book = if format == Format::Xls {
            Self::binary(raw, false)?
        } else {
            let pkg = Package::open(raw)?;
            if pkg.lookup("xl/workbook.bin").is_some() {
                Self::binary(raw, true)?
            } else {
                Self::xml(pkg)?
            }
        };
        if book.sheets.is_empty() {
            return Err(xml_error("未找到可读取的数据工作表，请检查是否仅包含图表"));
        }
        Ok(book)
    }
    fn binary(raw: &[u8], zip: bool) -> Result<Self, CoreError> {
        let (data, date1904) = external_xls::read_binary(raw, zip)?;
        let sheets = data
            .iter()
            .map(|d| Sheet {
                name: d.name.clone(),
                hidden: d.hidden,
                target: String::new(),
            })
            .collect();
        Ok(Self {
            source: Source::Binary(data),
            sheets,
            date1904,
        })
    }
    fn xml(mut pkg: Package<'a>) -> Result<Self, CoreError> {
        let root = pkg.relationships("")?;
        let part = root
            .values()
            .find(|r| r.kind == "officeDocument")
            .and_then(|r| r.target.as_deref())
            .unwrap_or("xl/workbook.xml");
        let rels = pkg.relationships(part)?;
        let shared_part = rels
            .values()
            .find(|r| r.kind == "sharedStrings")
            .and_then(|r| r.target.as_deref())
            .unwrap_or("xl/sharedStrings.xml");
        let shared = if pkg.lookup(shared_part).is_some() {
            parse_shared_strings(&pkg.read(shared_part)?)?
        } else {
            Vec::new()
        };
        let bytes = pkg.read(part)?;
        let xml = xml_part(&bytes)?;
        let mut reader = Reader::from_str(&xml);
        reader.config_mut().expand_empty_elements = true;
        let mut sheets = Vec::new();
        let mut date1904 = false;
        let mut closed = false;
        let mut in_sheets = false;
        loop {
            match reader.read_event().map_err(xml_error)? {
                Event::Start(tag) => match tag.local_name().as_ref() {
                    "workbookPr" => {
                        date1904 = xml_attr(&tag, "date1904")?
                            .is_some_and(|s| s == "1" || s.eq_ignore_ascii_case("true"))
                    }
                    "sheets" => in_sheets = true,
                    "sheet" if in_sheets => {
                        let name =
                            xml_attr(&tag, "name")?.ok_or_else(|| xml_error("缺少工作表名称"))?;
                        let hidden = matches!(
                            xml_attr(&tag, "state")?.as_deref(),
                            Some("hidden" | "veryHidden")
                        );
                        let id = xml_attr(&tag, "id")?;
                        let target = match id.as_ref().and_then(|id| rels.get(id)) {
                            Some(r) if !matches!(r.kind.as_str(), "worksheet" | "") => continue,
                            Some(r) => r
                                .target
                                .clone()
                                .ok_or_else(|| xml_error("工作表指向外部文件"))?,
                            None if rels.is_empty() => {
                                format!("xl/worksheets/sheet{}.xml", sheets.len() + 1)
                            }
                            None => return Err(xml_error(format!("工作表「{name}」缺少对应关系"))),
                        };
                        if pkg.lookup(&target).is_none() {
                            return Err(xml_error(format!("工作表「{name}」引用的内部文件不存在")));
                        }
                        sheets.push(Sheet {
                            name,
                            hidden,
                            target,
                        });
                    }
                    _ => {}
                },
                Event::End(tag) if tag.local_name().as_ref() == "sheets" => in_sheets = false,
                Event::End(tag) if tag.local_name().as_ref() == "workbook" => closed = true,
                Event::Eof => break,
                _ => {}
            }
        }
        if !closed {
            return Err(xml_error("工作簿 XML 不完整"));
        }
        Ok(Self {
            source: Source::Xml(pkg, shared),
            sheets,
            date1904,
        })
    }
    pub fn visit(
        &mut self,
        index: usize,
        mut cb: impl FnMut(Vec<String>),
    ) -> Result<(), CoreError> {
        match &mut self.source {
            Source::Xml(pkg, shared) => {
                stream_xlsx_sheet_rows(&pkg.read(&self.sheets[index].target)?, shared, cb)
            }
            Source::Binary(sheets) => {
                for row in &sheets[index].rows {
                    cb(row.clone())
                }
                Ok(())
            }
        }
    }
    fn named(&self, name: &str) -> Result<usize, CoreError> {
        self.sheets
            .iter()
            .position(|s| s.name == name)
            .ok_or_else(|| CoreError::bad_config(format!("工作簿中不存在工作表：{name}")))
    }
    pub fn select(&mut self, name: Option<&str>) -> Result<usize, CoreError> {
        if let Some(name) = name.filter(|s| !s.is_empty()) {
            return self.named(name);
        }
        if self.sheets.len() == 1 {
            return Ok(0);
        }
        Ok(self.preview(None, 0)?.1)
    }
    pub fn preview(&mut self, name: Option<&str>, cap: usize) -> Result<Preview, CoreError> {
        let requested = name
            .filter(|s| !s.is_empty())
            .map(|s| self.named(s))
            .transpose()?;
        let cfg = CleaningConfig::default();
        let mut metas = Vec::new();
        let mut best = None;
        let mut selected = 0;
        let mut preview = Vec::new();
        for index in 0..self.sheets.len() {
            let (mut total_rows, mut valid_rows) = (0, 0);
            let mut rows = Vec::new();
            self.visit(index, |row| {
                total_rows += 1;
                if row.iter().filter(|s| !s.trim().is_empty()).nth(1).is_some()
                    && !is_comment_or_empty_row(&row, &cfg)
                {
                    valid_rows += 1;
                }
                if rows.len() < cap && requested.is_none_or(|i| i == index) {
                    rows.push(row)
                }
            })?;
            let sheet = &self.sheets[index];
            let score = (valid_rows > 0 && !sheet.hidden, valid_rows);
            if requested.map_or(best.is_none_or(|b| score > b), |i| i == index) {
                best = Some(score);
                selected = index;
                preview = rows;
            }
            metas.push(ExternalSheetMeta {
                name: sheet.name.clone(),
                index,
                total_rows,
                valid_rows,
            });
        }
        Ok((metas, selected, preview))
    }
}
