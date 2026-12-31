//! 旧版 BIFF `.xls` 工作簿只读解析（calamine）。
//!
//! 只负责把工作表转成与 `.xlsx` 相同的 `Vec<Vec<String>>` 单元格矩阵，
//! 之后的表头识别、时间清洗、配方加载全部复用 `external_table.rs` 的同一套逻辑。

use crate::error::CoreError;
use calamine::{Data, Reader, SheetType, SheetVisible, Xls, Xlsb};
use std::io::Cursor;

pub struct BinarySheet {
    pub name: String,
    pub hidden: bool,
    pub rows: Vec<Vec<String>>,
}

pub fn read_binary(raw: &[u8], binary_zip: bool) -> Result<(Vec<BinarySheet>, bool), CoreError> {
    let reader = Cursor::new(raw);
    if binary_zip {
        let book = Xlsb::new(reader).map_err(|e| {
            CoreError::bad_config(format!(
                "无法读取 XLSB 工作簿，请检查文件或另存为 .xlsx（{e}）"
            ))
        })?;
        let epoch = book.has_1904_epoch();
        read_sheets(book, epoch)
    } else {
        let book = Xls::new(reader).map_err(|e| CoreError::bad_config(format!("无法读取 XLS 工作簿，请检查旧版格式或是否有打开密码，必要时另存为未加密的 .xlsx（{e}）")))?;
        let epoch = book.has_1904_epoch();
        read_sheets(book, epoch)
    }
}

fn read_sheets<'a, R: Reader<Cursor<&'a [u8]>>>(
    mut book: R,
    epoch: bool,
) -> Result<(Vec<BinarySheet>, bool), CoreError>
where
    R::Error: std::fmt::Display,
{
    let mut out = Vec::new();
    for sheet in book.sheets_metadata().to_vec() {
        if sheet.typ != SheetType::WorkSheet {
            continue;
        }
        let range = book
            .worksheet_range(&sheet.name)
            .map_err(|e| CoreError::bad_config(format!("读取工作表「{}」失败：{e}", sheet.name)))?;
        let rows = range
            .rows()
            .map(|row| row.iter().map(cell_text).collect())
            .collect();
        out.push(BinarySheet {
            name: sheet.name,
            hidden: sheet.visible != SheetVisible::Visible,
            rows,
        });
    }
    Ok((out, epoch))
}

fn cell_text(cell: &Data) -> String {
    match cell {
        Data::Empty => String::new(),
        Data::String(s) => s.clone(),
        Data::Int(i) => i.to_string(),
        Data::Float(f) => format!("{f}"),
        Data::Bool(b) => {
            if *b {
                "TRUE".to_string()
            } else {
                "FALSE".to_string()
            }
        }
        // 与 `.xlsx` 管线一致：日期保持 Excel 序列号（自动识别 excel_serial_1900）。
        Data::DateTime(dt) => format!("{}", dt.as_f64()),
        Data::DateTimeIso(s) | Data::DurationIso(s) => s.clone(),
        Data::Error(_) => String::new(),
    }
}
