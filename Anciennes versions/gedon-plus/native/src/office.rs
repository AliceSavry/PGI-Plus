//! Small, self-contained Office Open XML and PDF writers used by the four
//! embedded workshops. No external service or library is contacted.

use std::collections::BTreeMap;
use std::io::{Cursor, Write};
use std::path::Path;
use zip::write::SimpleFileOptions;
use zip::{CompressionMethod, ZipWriter};

fn add(zip: &mut ZipWriter<Cursor<Vec<u8>>>, name: &str, body: &str) -> Result<(), String> {
    let options = SimpleFileOptions::default().compression_method(CompressionMethod::Deflated);
    zip.start_file(name, options)
        .map_err(|e| format!("Archive ZIP : {e}"))?;
    zip.write_all(body.as_bytes())
        .map_err(|e| format!("Archive ZIP : {e}"))?;
    Ok(())
}

fn add_bytes(zip: &mut ZipWriter<Cursor<Vec<u8>>>, name: &str, body: &[u8]) -> Result<(), String> {
    let options = SimpleFileOptions::default().compression_method(CompressionMethod::Deflated);
    zip.start_file(name, options)
        .map_err(|e| format!("Archive ZIP : {e}"))?;
    zip.write_all(body)
        .map_err(|e| format!("Archive ZIP : {e}"))?;
    Ok(())
}

pub fn xml_escape(input: &str) -> String {
    input
        .replace('&', "&amp;")
        .replace('<', "&lt;")
        .replace('>', "&gt;")
        .replace('"', "&quot;")
        .replace('\'', "&apos;")
}

fn inline_runs(text: &str, bold_all: bool) -> String {
    let mut out = String::new();
    let mut bold = bold_all;
    let mut italic = false;
    let mut buf = String::new();
    let bytes: Vec<char> = text.chars().collect();
    let mut i = 0;
    while i < bytes.len() {
        if i + 1 < bytes.len() && bytes[i] == '*' && bytes[i + 1] == '*' {
            if !buf.is_empty() {
                out.push_str(&run(&buf, bold, italic));
                buf.clear();
            }
            bold = !bold;
            i += 2;
            continue;
        }
        if bytes[i] == '*' {
            if !buf.is_empty() {
                out.push_str(&run(&buf, bold, italic));
                buf.clear();
            }
            italic = !italic;
            i += 1;
            continue;
        }
        buf.push(bytes[i]);
        i += 1;
    }
    if !buf.is_empty() {
        out.push_str(&run(&buf, bold, italic));
    }
    out
}

fn run(text: &str, bold: bool, italic: bool) -> String {
    let props = if bold || italic {
        let mut p = String::from("<w:rPr>");
        if bold {
            p.push_str("<w:b/>");
        }
        if italic {
            p.push_str("<w:i/>");
        }
        p.push_str("</w:rPr>");
        p
    } else {
        String::new()
    };
    format!(
        "<w:r>{props}<w:t xml:space=\"preserve\">{}</w:t></w:r>",
        xml_escape(text)
    )
}

fn paragraph(text: &str, style: Option<&str>, bold_all: bool) -> String {
    let ppr = match style {
        Some(style) => format!("<w:pPr><w:pStyle w:val=\"{style}\"/></w:pPr>"),
        None => String::new(),
    };
    format!("<w:p>{ppr}{}</w:p>", inline_runs(text, bold_all))
}

fn table_xml(rows: &[Vec<String>]) -> String {
    let mut out = String::from(
        "<w:tbl><w:tblPr><w:tblStyle w:val=\"TableGrid\"/><w:tblW w:w=\"0\" w:type=\"auto\"/><w:tblBorders><w:top w:val=\"single\" w:sz=\"4\" w:color=\"DBE3EE\"/><w:left w:val=\"single\" w:sz=\"4\" w:color=\"DBE3EE\"/><w:bottom w:val=\"single\" w:sz=\"4\" w:color=\"DBE3EE\"/><w:right w:val=\"single\" w:sz=\"4\" w:color=\"DBE3EE\"/><w:insideH w:val=\"single\" w:sz=\"4\" w:color=\"DBE3EE\"/><w:insideV w:val=\"single\" w:sz=\"4\" w:color=\"DBE3EE\"/></w:tblBorders></w:tblPr>",
    );
    for (ri, row) in rows.iter().enumerate() {
        out.push_str("<w:tr>");
        for cell in row {
            out.push_str("<w:tc><w:tcPr><w:tcW w:w=\"0\" w:type=\"auto\"/></w:tcPr>");
            out.push_str(&paragraph(cell, None, ri == 0));
            out.push_str("</w:tc>");
        }
        out.push_str("</w:tr>");
    }
    out.push_str("</w:tbl>");
    out
}

pub fn docx_bytes(
    title: &str,
    body: &str,
    header: &str,
    footer: &str,
    fields: &[(String, String)],
) -> Result<Vec<u8>, String> {
    let mut body = body.to_string();
    for (key, value) in fields {
        body = body.replace(&format!("{{{{{key}}}}}"), value);
    }
    let mut paragraphs = String::new();
    paragraphs.push_str(&paragraph(title, Some("Title"), true));
    let lines: Vec<&str> = body.lines().collect();
    let mut i = 0;
    while i < lines.len() {
        let line = lines[i].trim_end();
        if line.trim_start().starts_with('|') && line.matches('|').count() >= 2 {
            let mut rows = Vec::new();
            while i < lines.len() && lines[i].trim_start().starts_with('|') {
                let raw = lines[i].trim().trim_matches('|');
                if !raw
                    .chars()
                    .all(|c| c == '-' || c == ':' || c == ' ' || c == '|')
                {
                    let cells: Vec<String> = raw.split('|').map(|s| s.trim().to_string()).collect();
                    rows.push(cells);
                }
                i += 1;
            }
            if !rows.is_empty() {
                paragraphs.push_str(&table_xml(&rows));
            }
            continue;
        }
        if let Some(rest) = line.strip_prefix("## ") {
            paragraphs.push_str(&paragraph(rest, Some("Heading2"), true));
        } else if let Some(rest) = line.strip_prefix("# ") {
            paragraphs.push_str(&paragraph(rest, Some("Heading1"), true));
        } else if let Some(rest) = line.strip_prefix("- ") {
            paragraphs.push_str(&paragraph(
                &format!("• {rest}"),
                Some("ListParagraph"),
                false,
            ));
        } else if let Some(rest) = line.strip_prefix("> ") {
            paragraphs.push_str(&paragraph(rest, Some("Quote"), false));
        } else if line.trim().is_empty() {
            paragraphs.push_str("<w:p/>");
        } else {
            paragraphs.push_str(&paragraph(line, None, false));
        }
        i += 1;
    }
    let header = format!(
        "<w:hdr xmlns:w=\"http://schemas.openxmlformats.org/wordprocessingml/2006/main\">{}{}</w:hdr>",
        if header.trim().is_empty() {
            "<w:p/>".to_string()
        } else {
            paragraph(header, None, false)
        },
        "<w:p><w:pPr><w:jc w:val=\"right\"/></w:pPr><w:r><w:t xml:space=\"preserve\">GED&amp;ON Plus</w:t></w:r></w:p>"
    );
    let footer = format!(
        "<w:ftr xmlns:w=\"http://schemas.openxmlformats.org/wordprocessingml/2006/main\">{}{}<w:p><w:pPr><w:jc w:val=\"center\"/></w:pPr><w:fldSimple w:instr=\" PAGE \"><w:r><w:t>1</w:t></w:r></w:fldSimple></w:p></w:ftr>",
        if footer.trim().is_empty() {
            "<w:p/>".to_string()
        } else {
            paragraph(footer, None, false)
        },
        ""
    );
    let header_ref = "<w:headerReference w:type=\"default\" r:id=\"rIdHeader\"/>".to_string();
    let footer_ref = "<w:footerReference w:type=\"default\" r:id=\"rIdFooter\"/>".to_string();
    let document = format!(
        "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?><w:document xmlns:w=\"http://schemas.openxmlformats.org/wordprocessingml/2006/main\" xmlns:r=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships\"><w:body>{paragraphs}<w:sectPr>{header_ref}{footer_ref}<w:pgSz w:w=\"11906\" w:h=\"16838\"/><w:pgMar w:top=\"1440\" w:right=\"1440\" w:bottom=\"1440\" w:left=\"1440\" w:header=\"708\" w:footer=\"708\" w:gutter=\"0\"/></w:sectPr></w:body></w:document>"
    );
    let styles = r#"<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Aptos" w:hAnsi="Aptos"/><w:sz w:val="22"/><w:lang w:val="fr-FR"/></w:rPr></w:rPrDefault></w:docDefaults><w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style><w:style w:type="paragraph" w:styleId="Title"><w:name w:val="Title"/><w:basedOn w:val="Normal"/><w:pPr><w:spacing w:after="240"/></w:pPr><w:rPr><w:b/><w:sz w:val="40"/><w:color w:val="1D2841"/></w:rPr></w:style><w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:basedOn w:val="Normal"/><w:pPr><w:spacing w:before="240" w:after="120"/></w:pPr><w:rPr><w:b/><w:sz w:val="30"/><w:color w:val="4B3A8C"/></w:rPr></w:style><w:style w:type="paragraph" w:styleId="Heading2"><w:name w:val="heading 2"/><w:basedOn w:val="Normal"/><w:pPr><w:spacing w:before="180" w:after="80"/></w:pPr><w:rPr><w:b/><w:sz w:val="25"/><w:color w:val="1D2841"/></w:rPr></w:style><w:style w:type="paragraph" w:styleId="ListParagraph"><w:name w:val="List Paragraph"/><w:basedOn w:val="Normal"/><w:pPr><w:ind w:left="360"/></w:pPr></w:style><w:style w:type="paragraph" w:styleId="Quote"><w:name w:val="Quote"/><w:basedOn w:val="Normal"/><w:pPr><w:ind w:left="360"/></w:pPr><w:rPr><w:i/><w:color w:val="657187"/></w:rPr></w:style><w:style w:type="table" w:styleId="TableGrid"><w:name w:val="Table Grid"/><w:tblPr><w:tblBorders><w:top w:val="single" w:sz="4" w:color="DBE3EE"/><w:left w:val="single" w:sz="4" w:color="DBE3EE"/><w:bottom w:val="single" w:sz="4" w:color="DBE3EE"/><w:right w:val="single" w:sz="4" w:color="DBE3EE"/><w:insideH w:val="single" w:sz="4" w:color="DBE3EE"/><w:insideV w:val="single" w:sz="4" w:color="DBE3EE"/></w:tblBorders></w:tblPr></w:style></w:styles>"#;
    let content_types = r#"<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/><Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/><Override PartName="/word/header1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.header+xml"/><Override PartName="/word/footer1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml"/></Types>"#;
    let rels = r#"<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>"#;
    let mut doc_rels = String::from(
        "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?><Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\"><Relationship Id=\"rIdStyles\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles\" Target=\"styles.xml\"/>",
    );
    if !header.is_empty() {
        doc_rels.push_str("<Relationship Id=\"rIdHeader\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/header\" Target=\"header1.xml\"/>");
    }
    if !footer.is_empty() {
        doc_rels.push_str("<Relationship Id=\"rIdFooter\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/footer\" Target=\"footer1.xml\"/>");
    }
    doc_rels.push_str("</Relationships>");

    let mut zip = ZipWriter::new(Cursor::new(Vec::new()));
    add(&mut zip, "[Content_Types].xml", content_types)?;
    add(&mut zip, "_rels/.rels", rels)?;
    add(&mut zip, "word/document.xml", &document)?;
    add(&mut zip, "word/styles.xml", styles)?;
    add(&mut zip, "word/_rels/document.xml.rels", &doc_rels)?;
    if !header.is_empty() {
        add(&mut zip, "word/header1.xml", &header)?;
        add(
            &mut zip,
            "word/_rels/header1.xml.rels",
            "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?><Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\"/>",
        )?;
    }
    if !footer.is_empty() {
        add(&mut zip, "word/footer1.xml", &footer)?;
        add(
            &mut zip,
            "word/_rels/footer1.xml.rels",
            "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?><Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\"/>",
        )?;
    }
    Ok(zip.finish().map_err(|e| e.to_string())?.into_inner())
}

pub struct CellExport {
    pub reference: String,
    pub display: String,
    pub formula: Option<String>,
}

pub struct SheetExport {
    pub name: String,
    pub cells: Vec<CellExport>,
}

pub fn xlsx_bytes(sheets: &[SheetExport]) -> Result<Vec<u8>, String> {
    let mut zip = ZipWriter::new(Cursor::new(Vec::new()));
    let mut ct = String::from(
        "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?><Types xmlns=\"http://schemas.openxmlformats.org/package/2006/content-types\"><Default Extension=\"rels\" ContentType=\"application/vnd.openxmlformats-package.relationships+xml\"/><Default Extension=\"xml\" ContentType=\"application/xml\"/><Override PartName=\"/xl/workbook.xml\" ContentType=\"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml\"/><Override PartName=\"/xl/styles.xml\" ContentType=\"application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml\"/>",
    );
    for i in 1..=sheets.len() {
        ct.push_str(&format!("<Override PartName=\"/xl/worksheets/sheet{i}.xml\" ContentType=\"application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml\"/>"));
    }
    ct.push_str("</Types>");
    add(&mut zip, "[Content_Types].xml", &ct)?;
    add(
        &mut zip,
        "_rels/.rels",
        "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?><Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\"><Relationship Id=\"rId1\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument\" Target=\"xl/workbook.xml\"/></Relationships>",
    )?;
    let mut sheets_xml = String::new();
    let mut rels = String::from(
        "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?><Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\">",
    );
    for (i, sheet) in sheets.iter().enumerate() {
        let n = i + 1;
        sheets_xml.push_str(&format!(
            "<sheet name=\"{}\" sheetId=\"{n}\" r:id=\"rId{n}\"/>",
            xml_escape(&sheet.name)
        ));
        rels.push_str(&format!(
            "<Relationship Id=\"rId{n}\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet\" Target=\"worksheets/sheet{n}.xml\"/>"
        ));
        let mut cells_xml = String::new();
        let mut by_row: BTreeMap<u32, Vec<&CellExport>> = BTreeMap::new();
        for cell in &sheet.cells {
            if let Some(row) = row_of(&cell.reference) {
                by_row.entry(row).or_default().push(cell);
            }
        }
        for (row, mut cells) in by_row {
            cells.sort_by_key(|c| col_of(&c.reference).unwrap_or(0));
            cells_xml.push_str(&format!("<row r=\"{row}\">"));
            for cell in cells {
                if cell.display.trim().is_empty() && cell.formula.is_none() {
                    continue;
                }
                let r = &cell.reference;
                let value_is_number = !cell.display.trim().is_empty()
                    && cell.display.trim().parse::<f64>().is_ok()
                    && !cell.display.contains(',');
                if let Some(formula) = &cell.formula {
                    cells_xml.push_str(&format!(
                        "<c r=\"{r}\"><f>{}</f>{}</c>",
                        xml_escape(formula.trim_start_matches('=')),
                        if value_is_number {
                            format!("<v>{}</v>", cell.display.trim())
                        } else {
                            String::new()
                        }
                    ));
                } else if value_is_number {
                    cells_xml.push_str(&format!("<c r=\"{r}\"><v>{}</v></c>", cell.display.trim()));
                } else {
                    cells_xml.push_str(&format!(
                        "<c r=\"{r}\" t=\"inlineStr\"><is><t xml:space=\"preserve\">{}</t></is></c>",
                        xml_escape(&cell.display)
                    ));
                }
            }
            cells_xml.push_str("</row>");
        }
        let sheet_xml = format!(
            "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?><worksheet xmlns=\"http://schemas.openxmlformats.org/spreadsheetml/2006/main\"><dimension ref=\"A1:H40\"/><sheetViews><sheetView workbookViewId=\"0\"><pane ySplit=\"1\" topLeftCell=\"A2\" activePane=\"bottomLeft\" state=\"frozen\"/></sheetView></sheetViews><sheetFormatPr defaultRowHeight=\"18\"/><cols><col min=\"1\" max=\"8\" width=\"16\" customWidth=\"1\"/></cols><sheetData>{cells_xml}</sheetData></worksheet>"
        );
        add(&mut zip, &format!("xl/worksheets/sheet{n}.xml"), &sheet_xml)?;
    }
    let workbook = format!(
        "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?><workbook xmlns=\"http://schemas.openxmlformats.org/spreadsheetml/2006/main\" xmlns:r=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships\"><sheets>{sheets_xml}</sheets><calcPr calcId=\"0\" fullCalcOnLoad=\"1\"/></workbook>"
    );
    add(&mut zip, "xl/workbook.xml", &workbook)?;
    rels.push_str("<Relationship Id=\"rIdStyles\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles\" Target=\"styles.xml\"/></Relationships>");
    add(&mut zip, "xl/_rels/workbook.xml.rels", &rels)?;
    add(
        &mut zip,
        "xl/styles.xml",
        "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?><styleSheet xmlns=\"http://schemas.openxmlformats.org/spreadsheetml/2006/main\"><fonts count=\"2\"><font><sz val=\"11\"/><name val=\"Aptos\"/></font><font><b/><sz val=\"11\"/><name val=\"Aptos\"/></font></fonts><fills count=\"2\"><fill><patternFill patternType=\"none\"/></fill><fill><patternFill patternType=\"gray125\"/></fill></fills><borders count=\"1\"><border><left/><right/><top/><bottom/><diagonal/></border></borders><cellStyleXfs count=\"1\"><xf numFmtId=\"0\" fontId=\"0\" fillId=\"0\" borderId=\"0\"/></cellStyleXfs><cellXfs count=\"1\"><xf numFmtId=\"0\" fontId=\"0\" fillId=\"0\" borderId=\"0\" xfId=\"0\"/></cellXfs></styleSheet>",
    )?;
    Ok(zip.finish().map_err(|e| e.to_string())?.into_inner())
}

fn row_of(reference: &str) -> Option<u32> {
    reference
        .chars()
        .filter(|c| c.is_ascii_digit())
        .collect::<String>()
        .parse()
        .ok()
}

fn col_of(reference: &str) -> Option<u32> {
    let letters: String = reference
        .chars()
        .filter(|c| c.is_ascii_alphabetic())
        .collect();
    let mut n = 0u32;
    for c in letters.chars() {
        n = n * 26 + (c.to_ascii_uppercase() as u32 - 'A' as u32 + 1);
    }
    if n == 0 {
        None
    } else {
        Some(n)
    }
}

pub fn pptx_bytes(
    title: &str,
    slides: &[(String, Vec<String>, String)],
) -> Result<Vec<u8>, String> {
    let mut zip = ZipWriter::new(Cursor::new(Vec::new()));
    let mut ct = String::from("<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?><Types xmlns=\"http://schemas.openxmlformats.org/package/2006/content-types\"><Default Extension=\"rels\" ContentType=\"application/vnd.openxmlformats-package.relationships+xml\"/><Default Extension=\"xml\" ContentType=\"application/xml\"/><Override PartName=\"/ppt/presentation.xml\" ContentType=\"application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml\"/><Override PartName=\"/ppt/slideMasters/slideMaster1.xml\" ContentType=\"application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml\"/><Override PartName=\"/ppt/slideLayouts/slideLayout1.xml\" ContentType=\"application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml\"/><Override PartName=\"/ppt/theme/theme1.xml\" ContentType=\"application/vnd.openxmlformats-officedocument.theme+xml\"/>");
    for i in 1..=slides.len() {
        ct.push_str(&format!("<Override PartName=\"/ppt/slides/slide{i}.xml\" ContentType=\"application/vnd.openxmlformats-officedocument.presentationml.slide+xml\"/>"));
    }
    ct.push_str("</Types>");
    add(&mut zip, "[Content_Types].xml", &ct)?;
    add(
        &mut zip,
        "_rels/.rels",
        "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?><Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\"><Relationship Id=\"rId1\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument\" Target=\"ppt/presentation.xml\"/></Relationships>",
    )?;
    let mut sld_ids = String::new();
    let mut pres_rels = String::from("<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?><Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\"><Relationship Id=\"rIdMaster\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster\" Target=\"slideMasters/slideMaster1.xml\"/><Relationship Id=\"rIdTheme\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme\" Target=\"theme/theme1.xml\"/>");
    for (i, _) in slides.iter().enumerate() {
        let n = i + 1;
        sld_ids.push_str(&format!(
            "<p:sldId id=\"{}\" r:id=\"rIdSlide{n}\"/>",
            255 + n
        ));
        pres_rels.push_str(&format!(
            "<Relationship Id=\"rIdSlide{n}\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide\" Target=\"slides/slide{n}.xml\"/>"
        ));
    }
    pres_rels.push_str("</Relationships>");
    add(&mut zip, "ppt/_rels/presentation.xml.rels", &pres_rels)?;
    let presentation = format!(
        "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?><p:presentation xmlns:a=\"http://schemas.openxmlformats.org/drawingml/2006/main\" xmlns:r=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships\" xmlns:p=\"http://schemas.openxmlformats.org/presentationml/2006/main\"><p:sldMasterIdLst><p:sldMasterId id=\"2147483648\" r:id=\"rIdMaster\"/></p:sldMasterIdLst><p:sldIdLst>{sld_ids}</p:sldIdLst><p:sldSz cx=\"12192000\" cy=\"6858000\"/><p:notesSz cx=\"6858000\" cy=\"9144000\"/></p:presentation>"
    );
    add(&mut zip, "ppt/presentation.xml", &presentation)?;
    let theme = r#"<?xml version="1.0" encoding="UTF-8" standalone="yes"?><a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="GEDON"><a:themeElements><a:clrScheme name="GEDON"><a:dk1><a:srgbClr val="1D2841"/></a:dk1><a:lt1><a:srgbClr val="FFFFFF"/></a:lt1><a:dk2><a:srgbClr val="3E2F69"/></a:dk2><a:lt2><a:srgbClr val="F6F1FB"/></a:lt2><a:accent1><a:srgbClr val="E5DAFF"/></a:accent1><a:accent2><a:srgbClr val="D5F2E6"/></a:accent2><a:accent3><a:srgbClr val="FFD9D2"/></a:accent3><a:accent4><a:srgbClr val="D8E9FF"/></a:accent4><a:accent5><a:srgbClr val="FFE6CF"/></a:accent5><a:accent6><a:srgbClr val="6C5CE7"/></a:accent6><a:hlink><a:srgbClr val="5B4AA8"/></a:hlink><a:folHlink><a:srgbClr val="8C5C9C"/></a:folHlink></a:clrScheme><a:fontScheme name="GEDON"><a:majorFont><a:latin typeface="Aptos Display"/></a:majorFont><a:minorFont><a:latin typeface="Aptos"/></a:minorFont></a:fontScheme><a:fmtScheme name="GEDON"><a:fillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:fillStyleLst><a:lnStyleLst><a:ln w="6350" cap="flat" cmpd="sng" algn="ctr"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:prstDash val="solid"/></a:ln></a:lnStyleLst><a:effectStyleLst><a:effectStyle><a:effectLst/></a:effectStyle></a:effectStyleLst><a:bgFillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:bgFillStyleLst></a:fmtScheme></a:themeElements></a:theme>"#;
    add(&mut zip, "ppt/theme/theme1.xml", theme)?;
    let master = r#"<?xml version="1.0" encoding="UTF-8" standalone="yes"?><p:sldMaster xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"><p:cSld><p:bg><p:bgPr><a:solidFill><a:srgbClr val="F6F1FB"/></a:solidFill><a:effectLst/></p:bgPr></p:bg><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr></p:spTree></p:cSld><p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/><p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst></p:sldMaster>"#;
    add(&mut zip, "ppt/slideMasters/slideMaster1.xml", master)?;
    add(
        &mut zip,
        "ppt/slideMasters/_rels/slideMaster1.xml.rels",
        "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?><Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\"><Relationship Id=\"rId1\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout\" Target=\"../slideLayouts/slideLayout1.xml\"/><Relationship Id=\"rId2\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme\" Target=\"../theme/theme1.xml\"/></Relationships>",
    )?;
    let layout = r#"<?xml version="1.0" encoding="UTF-8" standalone="yes"?><p:sldLayout xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" type="blank" preserve="1"><p:cSld name="Vierge"><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr></p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>"#;
    add(&mut zip, "ppt/slideLayouts/slideLayout1.xml", layout)?;
    add(
        &mut zip,
        "ppt/slideLayouts/_rels/slideLayout1.xml.rels",
        "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?><Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\"><Relationship Id=\"rId1\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster\" Target=\"../slideMasters/slideMaster1.xml\"/></Relationships>",
    )?;
    for (i, (slide_title, bullets, notes)) in slides.iter().enumerate() {
        let n = i + 1;
        let mut bullet_xml = String::new();
        let mut y = 2500000i64;
        for (bi, b) in bullets
            .iter()
            .filter(|b| !b.trim().is_empty())
            .take(6)
            .enumerate()
        {
            bullet_xml.push_str(&format!(
                "<p:sp><p:nvSpPr><p:cNvPr id=\"{}\" name=\"Puces {}\"/><p:cNvSpPr txBox=\"0\"/><p:nvPr/></p:nvSpPr><p:spPr><a:xfrm><a:off x=\"914400\" y=\"{y}\"/><a:ext cx=\"10363200\" cy=\"520000\"/></a:xfrm><a:prstGeom prst=\"rect\"><a:avLst/></a:prstGeom></p:spPr><p:txBody><a:bodyPr anchor=\"ctr\"/><a:lstStyle/><a:p><a:pPr marL=\"285750\"><a:buChar char=\"•\"/></a:pPr><a:r><a:rPr lang=\"fr-FR\" sz=\"2000\"/><a:t>{}</a:t></a:r></a:p></p:txBody></p:sp>",
                10 + n as u32 * 10 + bi as u32,
                bi + 1,
                xml_escape(b)
            ));
            y += 560000;
        }
        let slide = format!(
            "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?><p:sld xmlns:a=\"http://schemas.openxmlformats.org/drawingml/2006/main\" xmlns:r=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships\" xmlns:p=\"http://schemas.openxmlformats.org/presentationml/2006/main\"><p:cSld><p:bg><p:bgPr><a:solidFill><a:srgbClr val=\"FBFAFF\"/></a:solidFill><a:effectLst/></p:bgPr></p:bg><p:spTree><p:nvGrpSpPr><p:cNvPr id=\"1\" name=\"\"/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x=\"0\" y=\"0\"/><a:ext cx=\"0\" cy=\"0\"/><a:chOff x=\"0\" y=\"0\"/><a:chExt cx=\"0\" cy=\"0\"/></a:xfrm></p:grpSpPr><p:sp><p:nvSpPr><p:cNvPr id=\"2\" name=\"Titre\"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr><p:spPr><a:xfrm><a:off x=\"914400\" y=\"780000\"/><a:ext cx=\"10363200\" cy=\"1100000\"/></a:xfrm><a:prstGeom prst=\"rect\"><a:avLst/></a:prstGeom></p:spPr><p:txBody><a:bodyPr anchor=\"b\"/><a:lstStyle/><a:p><a:r><a:rPr lang=\"fr-FR\" sz=\"3800\" b=\"1\"><a:solidFill><a:srgbClr val=\"3E2F69\"/></a:solidFill></a:rPr><a:t>{}</a:t></a:r></a:p></p:txBody></p:sp><p:sp><p:nvSpPr><p:cNvPr id=\"3\" name=\"Sous-titre\"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr><p:spPr><a:xfrm><a:off x=\"914400\" y=\"1880000\"/><a:ext cx=\"10363200\" cy=\"420000\"/></a:xfrm><a:prstGeom prst=\"rect\"><a:avLst/></a:prstGeom></p:spPr><p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:r><a:rPr lang=\"fr-FR\" sz=\"1300\"><a:solidFill><a:srgbClr val=\"6C5CE7\"/></a:solidFill></a:rPr><a:t>{}</a:t></a:r></a:p></p:txBody></p:sp>{bullet_xml}</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>",
            xml_escape(slide_title),
            xml_escape(title)
        );
        add(&mut zip, &format!("ppt/slides/slide{n}.xml"), &slide)?;
        add(
            &mut zip,
            &format!("ppt/slides/_rels/slide{n}.xml.rels"),
            "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?><Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\"><Relationship Id=\"rId1\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout\" Target=\"../slideLayouts/slideLayout1.xml\"/></Relationships>",
        )?;
        let _ = notes;
    }
    Ok(zip.finish().map_err(|e| e.to_string())?.into_inner())
}

pub fn pdf_bytes(title: &str, pages: &[Vec<String>]) -> Vec<u8> {
    let pages: Vec<Vec<String>> = if pages.is_empty() {
        vec![vec![title.to_string()]]
    } else {
        pages.to_vec()
    };
    let n = pages.len();
    let font_obj = 3 + 2 * n;
    let mut objects: Vec<Vec<u8>> = Vec::new();
    objects.push(b"<< /Type /Catalog /Pages 2 0 R >>".to_vec());
    let kids: Vec<String> = (0..n).map(|i| format!("{} 0 R", 3 + 2 * i)).collect();
    objects.push(format!("<< /Type /Pages /Kids [{}] /Count {n} >>", kids.join(" ")).into_bytes());
    for (i, lines) in pages.iter().enumerate() {
        objects.push(format!(
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 {font_obj} 0 R >> >> /Contents {} 0 R >>",
            4 + 2 * i
        ).into_bytes());
        let mut stream = String::from("BT\n/F1 11 Tf\n");
        stream.push_str(&format!("50 790 Td\n({}) Tj\n", pdf_escape(title)));
        stream.push_str("0 -30 Td\n/F1 17 Tf\n");
        stream.push_str(&format!(
            "({}) Tj\n",
            pdf_escape(&format!("Page {}", i + 1))
        ));
        stream.push_str("0 -36 Td\n/F1 10 Tf\n");
        for line in lines.iter().take(38) {
            stream.push_str(&format!("({}) Tj\n0 -16 Td\n", pdf_escape(&latin1(line))));
        }
        stream.push_str("ET");
        let bytes = latin1_bytes(&stream);
        let mut obj = format!("<< /Length {} >>\nstream\n", bytes.len()).into_bytes();
        obj.extend_from_slice(&bytes);
        obj.extend_from_slice(b"\nendstream");
        objects.push(obj);
    }
    objects.push(
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"
            .to_vec(),
    );
    let mut out: Vec<u8> = Vec::new();
    out.extend_from_slice(b"%PDF-1.4\n%\xE2\xE3\xCF\xD3\n");
    let mut offsets = Vec::new();
    for (i, obj) in objects.iter().enumerate() {
        offsets.push(out.len());
        out.extend_from_slice(format!("{} 0 obj\n", i + 1).as_bytes());
        out.extend_from_slice(obj);
        out.extend_from_slice(b"\nendobj\n");
    }
    let xref = out.len();
    out.extend_from_slice(format!("xref\n0 {}\n", objects.len() + 1).as_bytes());
    out.extend_from_slice(b"0000000000 65535 f \n");
    for offset in offsets {
        out.extend_from_slice(format!("{offset:010} 00000 n \n").as_bytes());
    }
    out.extend_from_slice(
        format!(
            "trailer\n<< /Size {} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n",
            objects.len() + 1
        )
        .as_bytes(),
    );
    out
}

fn pdf_escape(s: &str) -> String {
    s.replace('\\', "\\\\")
        .replace('(', "\\(")
        .replace(')', "\\)")
        .replace('\n', " ")
}

fn latin1(s: &str) -> String {
    let mut out = String::new();
    for c in s.chars() {
        let mapped = match c {
            '€' => 0x80u8,
            '‚' => 0x82,
            'ƒ' => 0x83,
            '„' => 0x84,
            '…' => 0x85,
            '†' => 0x86,
            '‡' => 0x87,
            'ˆ' => 0x88,
            '‰' => 0x89,
            'Š' => 0x8a,
            '‹' => 0x8b,
            'Œ' => 0x8c,
            'Ž' => 0x8e,
            '‘' => 0x91,
            '’' => 0x92,
            '“' => 0x93,
            '”' => 0x94,
            '•' => 0x95,
            '–' => 0x96,
            '—' => 0x97,
            '˜' => 0x98,
            '™' => 0x99,
            'š' => 0x9a,
            '›' => 0x9b,
            'œ' => 0x9c,
            'ž' => 0x9e,
            'Ÿ' => 0x9f,
            c if (c as u32) <= 255 => c as u32 as u8,
            _ => b'?',
        };
        out.push(mapped as char);
    }
    out
}

fn latin1_bytes(s: &str) -> Vec<u8> {
    s.chars().map(|c| c as u32 as u8).collect()
}

pub fn write_temp(name: &str, bytes: &[u8]) -> Result<std::path::PathBuf, String> {
    let dir = crate::platform_fs::temp_dir();
    crate::platform_fs::create_dir_all(&dir).map_err(|e| e.to_string())?;
    let path = dir.join(format!("gedon-workshop-{}-{name}", uuid::Uuid::new_v4()));
    crate::platform_fs::write(&path, bytes).map_err(|e| e.to_string())?;
    Ok(path)
}
