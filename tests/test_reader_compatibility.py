"""Content routing, dialect compatibility and actual native imports."""
import json
import zipfile

import pytest

import fast_blf_core as core
from gui import external_data_panel, external_preview, external_recipes
from gui.external_import_dialog import ExternalImportDialog
from tests.test_export_formula import _window, app  # noqa: F401
from tests.test_n2_v2_inspect import _write_blf_bytes
from tests.test_table_workbench import _nebula_book


@pytest.mark.parametrize("codec,encoding,unit", [
    ("utf-8-sig", "utf-8-sig", "温度"),
    ("utf-16-le", "utf-16le", "温度"),
    ("utf-16-be", "utf-16be", "温度"),
    ("gbk", "gb18030", "温度"),
    ("cp1252", "windows-1252", "°C"),
])
def test_text_dat_and_quoted_records(tmp_path, codec, encoding, unit):
    path = tmp_path / "记录.DAT"
    path.write_bytes((f'sep=;\r\nTime(s);{unit};note\r\n19999;1;"a;""b""\r\nc"\r\n'
                      '20000;2;ok\r\n20001;3;ok\r\n').encode(codec))
    assert core.probe_input_format(str(path)) == "csv"
    meta = core.inspect_external_table(str(path))
    assert (meta["encoding"], meta["delimiter"]) == (encoding, ";")
    assert meta["preview_rows"][1][2] == 'a;"b"\r\nc'
    assert meta["header_columns"][1] == unit
    recipe = external_recipes.make_default_recipe_from_inspect(meta)
    recipe["time_config"]["format"] = "auto"
    rec = external_data_panel.ExternalSourceRecord("t", str(path), recipe)
    session = core.open_empty_plot_session(str(tmp_path / "cache"))
    try:
        external_data_panel.ExternalSourceManager().add_or_update(rec, session)
        assert rec.is_relative and rec.parsed_rows == 3, rec.error_message
        assert rec.signals[0]["count"] == 3
        query = dict(conditions=[dict(source_id="t", index=2, op="eq", value='a;"b"\r\nc')])
        assert session.state_ranges(json.dumps(query)) == [(0., 1.)]
    finally:
        session.close()


def test_gui_encoding_separator_and_decimal(app, tmp_path):
    path = tmp_path / "run.txt"
    path.write_bytes("时间|电流\r0,0|3,4\r0,5|4,6\r".encode("utf-16"))
    dlg = ExternalImportDialog(file_path=path)
    try:
        assert dlg.csv_delimiter.currentData() == "|"
        assert dlg._inspect["has_bom"]
        dlg.chk_decimal.click()
        ev = dlg._evaluate_preview()
        assert ev["ok_time"] == 2 and not ev["fail_values"]
        assert ev["rows"][2]["parsed_seconds"] == .5
        recipe = external_recipes.validate_recipe(dlg.build_recipe())
        assert recipe["cleaning"]["decimal_comma"]
        assert recipe["encoding"] == "utf-16le"
    finally:
        dlg.close()


@pytest.mark.parametrize("codec,text", [("big5", "電流"), ("shift_jis", "電流"), ("euc-kr", "전류")])
def test_explicit_text_encoding(tmp_path, codec, text):
    p = tmp_path / "export.tsv"
    p.write_bytes(f"Time\t{text}\n0\t42\n".encode(codec))
    assert core.inspect_external_table(str(p), encoding=codec)["header_columns"][1] == text


def test_duration_timezone_and_malformed_text(tmp_path):
    p = tmp_path / "run.csv"
    p.write_text('时长;温度\n23:59:59.99;20\n26:00:01.2;21\n', encoding="utf8")
    info = core.inspect_external_table(str(p))
    assert info["time_candidates"][0]["format"] == "relative_hms"
    spec = external_preview.build_preview_spec(header_row=0, timezone_offset_s=3600)
    ev = external_preview.evaluate_preview(info["preview_rows"], spec)
    assert ev["rows"][2]["parsed_seconds"] == pytest.approx(93601.2)
    ev = external_preview.evaluate_preview([["t"], ["1970-01-01T01:00:00+01:00"]], spec)
    assert ev["rows"][1]["parsed_seconds"] == 0
    p.write_text('t,v\n1,"no end\n2,3', encoding="utf8")
    with pytest.raises(Exception, match="双引号未闭合"):
        core.inspect_external_table(str(p))


def test_disguised_blf_and_utf16_dbc(tmp_path):
    path = tmp_path / "measurement.mdf"
    _write_blf_bytes(path, [(t, 1, 256, bytes([t])) for t in range(7)])
    assert core.probe_input_format(str(path)) == "blf"
    dbc = tmp_path / "bms.dbc"
    dbc.write_text('VERSION ""\nNS_ :\nBS_:\nBU_: BMS\nBO_ 256 Pack: 8 BMS\n'
                   ' SG_ Volt : 0|8@1+ (1,0) [0|255] "V" Vector__XXX\n', encoding="utf-16")
    result = core.scan([str(path)], {1: str(dbc)})
    assert result["files"][0]["ok"]
    assert result["channels"]["1"]["messages"][0]["signals"][0]["name"] == "Volt"


def test_gui_content_routing(app, tmp_path, monkeypatch):
    table, log = tmp_path / "table.dat", tmp_path / "wrong.csv"
    table.write_text("Time;V\n0;2\n", encoding="utf8")
    _write_blf_bytes(log, [(0, 1, 256, b"\0")])
    with _window(app, with_dbc=False) as w:
        seen = []
        monkeypatch.setattr(w, "import_external_data_paths", lambda paths: seen.extend(paths))
        assert w._handle_external_files_drop([str(table), str(log)])
        assert seen == [str(table)] and str(log.resolve()) in w.entry_by_path


def test_ooxml_relationships_hidden_chart_and_sparse_cells(tmp_path):
    path = tmp_path / "export.XLSM"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("_rels/.rels", '<Relationships><Relationship Type="a/officeDocument" Id="doc" Target="/Book/W.xml"/></Relationships>')
        z.writestr("Book/W.xml", '<workbook xmlns:r="rel"><sheets><sheet name="chart" r:id="C"/>'
                   '<sheet name="hidden" state="veryHidden" r:id="H"/><sheet name="data" r:id="D"/></sheets></workbook>')
        z.writestr("Book/_rels/W.xml.rels", '<Relationships>'
                   '<Relationship Id="C" Type="a/chartsheet" Target="chart.xml"/>'
                   '<Relationship Id="H" Type="a/worksheet" Target="hidden.xml"/>'
                   '<Relationship Id="D" Type="a/worksheet" Target="../Sheets/Data%201.xml"/>'
                   '<Relationship Id="S" Type="a/sharedStrings" Target="/Book/Strings.xml"/></Relationships>')
        z.writestr("Book/Strings.xml", '<sst><si><r><t>电</t></r><r><t>流</t></r><rPh><t>pinyin</t></rPh></si></sst>')
        z.writestr("Book/hidden.xml", '<worksheet><sheetData>' + '<row><c><v>1</v></c><c><v>2</v></c></row>' * 6
                   + '</sheetData></worksheet>')
        z.writestr("sheets\\Data 1.xml", '<worksheet><sheetData>'
                   '<row><c t="str"><v>Time(s)</v></c><c r="AMK1" t="s"><v>0</v></c></row>'
                   '<row><c><v>0</v></c><c/><c t="e"><v>#N/A</v></c><c t="b"><v>true</v></c>'
                   '<c r="$AMK$2"><f>3+4</f><v>7</v></c></row></sheetData></worksheet>')
    meta = core.inspect_external_table(str(path))
    assert meta["selected_sheet"] == "data"
    assert [s["name"] for s in meta["sheets"]] == ["hidden", "data"]
    assert meta["preview_rows"][1][:4] == ["0", "", "", "1"]
    assert meta["preview_rows"][1][-1] == "7" and meta["header_columns"][-1] == "电流"
    recipe = external_recipes.make_default_recipe_from_inspect(meta)
    assert recipe["columns"][-1]["index"] > 1023


def test_mislabeled_ooxml_and_broken_rel(tmp_path):
    path = tmp_path / "export.xls"
    _nebula_book(path)
    assert core.inspect_external_table(str(path))["selected_sheet"] == "S4"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("xl/workbook.xml", '<workbook><sheets><sheet name="data" id="a"/></sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels", '<Relationships><Relationship Id="a" Target="missing.xml"/></Relationships>')
    with pytest.raises(Exception, match="内部文件不存在"):
        core.inspect_external_table(str(path))


def test_xlsb_bundle_and_epoch(tmp_path):
    import struct

    def record(kind, data=b""):
        tag = bytes([kind]) if kind < 128 else bytes([128 | (kind & 127), kind >> 7])
        return tag + bytes([len(data)]) + data

    def text(value):
        return struct.pack("<I", len(value)) + value.encode("utf-16le")

    path = tmp_path / "run.xlsb"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("xl/_rels/workbook.bin.rels",
                   '<Relationships><Relationship Id="id1" Target="worksheets/data.bin"/></Relationships>')
        z.writestr("xl/workbook.bin", record(0x83) + record(0x99, b"\1" + bytes(11))
                   + record(0x8F) + record(0x9C, struct.pack("<II", 0, 1) + text("id1") + text("数据"))
                   + record(0x90) + record(0x84))
        sheet = record(0x81) + record(0x94, struct.pack("<4I", 0, 2, 0, 1)) + record(0x91)
        for i, row in enumerate([["Time", "U"], [42000, 3.5], [42001, 3.6]]):
            sheet += record(0, struct.pack("<I", i) + bytes(13))
            for col, value in enumerate(row):
                head = struct.pack("<II", col, 0)
                sheet += record(6, head + text(value)) if isinstance(value, str) else record(5, head + struct.pack("<d", value))
        z.writestr("xl/worksheets/data.bin", sheet + record(0x92) + record(0x82))
    info = core.inspect_external_table(str(path))
    assert info["date1904"] and info["selected_sheet"] == "数据"
    assert info["preview_rows"][1] == ["42000", "3.5"]
    assert info["time_candidates"][0]["format"] == "excel_serial_1904"


@pytest.mark.parametrize("layout", ["flat", "aligned", "unpadded"])
def test_blf_container_variants(tmp_path, layout):
    import struct
    import zlib
    path = tmp_path / "direct.blf"
    _write_blf_bytes(path, [(t, 1, 256, bytes([t])) for t in range(6)])
    raw = path.read_bytes()
    body = bytearray()
    for pos in range(176, len(raw), 48):
        obj = raw[pos:pos+48]
        if layout == "flat":
            body += obj
        else:
            payload = zlib.compress(obj)
            size = 32 + len(payload)
            body += struct.pack("<4sHHIIH6xI4x", b"LOBJ", 16, 1, size, 10, 2, len(obj)) + payload
            if layout == "aligned":
                body += bytes((-size) % 4)
    header = bytearray(raw[:144])
    struct.pack_into("<Q", header, 16, len(header) + len(body))
    path.write_bytes(header + body)
    scan = core.scan([str(path)], {})
    assert scan["files"][0]["ok"], scan["files"]
    assert scan["channels"]["1"]["messages"][0]["frame_count"] == 6
