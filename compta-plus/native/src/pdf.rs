//! Minimal PDF writer (for demo invoices) and an in-app text preview extractor.

use flate2::read::ZlibDecoder;
use std::io::Read;

fn cp1252(c: char) -> u8 {
    match c {
        '€' => 0x80,
        '‚' => 0x82,
        'ƒ' => 0x83,
        '„' => 0x84,
        '…' => 0x85,
        '†' => 0x86,
        '‡' => 0x87,
        'ˆ' => 0x88,
        '‰' => 0x89,
        'Œ' => 0x8c,
        '‘' => 0x91,
        '’' => 0x92,
        '“' => 0x93,
        '”' => 0x94,
        '•' => 0x95,
        '–' => 0x96,
        '—' => 0x97,
        'œ' => 0x9c,
        'Ÿ' => 0x9f,
        '\u{202f}' | '\u{00a0}' => b' ',
        c if (c as u32) < 256 => c as u8,
        _ => b'?',
    }
}

fn pdf_string(text: &str) -> String {
    let mut out = String::from("(");
    for c in text.chars() {
        let b = cp1252(c);
        match b {
            b'(' => out.push_str("\\("),
            b')' => out.push_str("\\)"),
            b'\\' => out.push_str("\\\\"),
            32..=126 => out.push(b as char),
            _ => out.push_str(&format!("\\{:03o}", b)),
        }
    }
    out.push(')');
    out
}

fn text_cmd(x: f32, y: f32, size: f32, bold: bool, text: &str, color: (f32, f32, f32)) -> String {
    format!(
        "BT {:.3} {:.3} {:.3} rg /{} {:.2} Tf {:.2} {:.2} Td {} Tj ET\n",
        color.0,
        color.1,
        color.2,
        if bold { "F2" } else { "F1" },
        size,
        x,
        y,
        pdf_string(text)
    )
}

fn rect(x: f32, y: f32, w: f32, h: f32, color: (f32, f32, f32)) -> String {
    format!(
        "q {:.3} {:.3} {:.3} rg {:.2} {:.2} {:.2} {:.2} re f Q\n",
        color.0, color.1, color.2, x, y, w, h
    )
}

fn line(x0: f32, y0: f32, x1: f32, y1: f32, color: (f32, f32, f32), width: f32) -> String {
    format!(
        "q {:.3} {:.3} {:.3} RG {:.2} w {:.2} {:.2} m {:.2} {:.2} l S Q\n",
        color.0, color.1, color.2, width, x0, y0, x1, y1
    )
}

pub struct InvoiceData {
    pub title: String,
    pub number: String,
    pub date: String,
    pub due: String,
    pub seller: String,
    pub seller_details: Vec<String>,
    pub buyer: String,
    pub buyer_details: Vec<String>,
    pub lines: Vec<(String, String, String, String, String)>, // description, qty, unit, vat, total
    pub total_ht: String,
    pub total_tva: String,
    pub total_ttc: String,
    pub vat_detail: String,
    pub note: String,
}

/// A simple, valid, one-page invoice PDF with an uncompressible text layer.
pub fn invoice_pdf(d: &InvoiceData) -> Vec<u8> {
    let navy = (0.09, 0.14, 0.24);
    let accent = (0.05, 0.45, 0.42);
    let grey = (0.38, 0.40, 0.45);
    let light = (0.95, 0.95, 0.93);
    let white = (1.0, 1.0, 1.0);

    let mut c = String::new();
    c.push_str(&rect(0.0, 742.0, 595.0, 100.0, navy));
    c.push_str(&rect(42.0, 790.0, 34.0, 34.0, accent));
    c.push_str(&text_cmd(47.0, 801.0, 18.0, true, "CP", white));
    c.push_str(&text_cmd(88.0, 806.0, 20.0, true, "Compta Plus", white));
    c.push_str(&text_cmd(88.0, 787.0, 9.0, false, "PGI Plus — démonstration", (0.72, 0.78, 0.82)));
    c.push_str(&text_cmd(380.0, 812.0, 16.0, true, &d.title, white));
    c.push_str(&text_cmd(380.0, 792.0, 9.0, false, &format!("N° {}", d.number), (0.85, 0.88, 0.9)));
    c.push_str(&text_cmd(380.0, 778.0, 9.0, false, &format!("Date {}", d.date), (0.85, 0.88, 0.9)));

    c.push_str(&text_cmd(42.0, 700.0, 10.0, true, "ÉMETTEUR", accent));
    c.push_str(&text_cmd(42.0, 684.0, 11.0, true, &d.seller, navy));
    let mut y = 668.0;
    for l in &d.seller_details {
        c.push_str(&text_cmd(42.0, y, 8.5, false, l, grey));
        y -= 12.0;
    }
    c.push_str(&text_cmd(330.0, 700.0, 10.0, true, "CLIENT", accent));
    c.push_str(&text_cmd(330.0, 684.0, 11.0, true, &d.buyer, navy));
    y = 668.0;
    for l in &d.buyer_details {
        c.push_str(&text_cmd(330.0, y, 8.5, false, l, grey));
        y -= 12.0;
    }

    c.push_str(&text_cmd(42.0, 605.0, 8.5, false, &format!("Échéance : {}", d.due), grey));
    c.push_str(&rect(42.0, 570.0, 511.0, 22.0, navy));
    c.push_str(&text_cmd(50.0, 578.0, 8.5, true, "DÉSIGNATION", white));
    c.push_str(&text_cmd(300.0, 578.0, 8.5, true, "QTÉ", white));
    c.push_str(&text_cmd(345.0, 578.0, 8.5, true, "P.U.", white));
    c.push_str(&text_cmd(410.0, 578.0, 8.5, true, "TVA", white));
    c.push_str(&text_cmd(470.0, 578.0, 8.5, true, "TOTAL HT", white));
    y = 548.0;
    for (i, l) in d.lines.iter().enumerate() {
        if i % 2 == 1 {
            c.push_str(&rect(42.0, y - 6.0, 511.0, 20.0, light));
        }
        c.push_str(&text_cmd(50.0, y, 9.0, false, &l.0, navy));
        c.push_str(&text_cmd(300.0, y, 9.0, false, &l.1, grey));
        c.push_str(&text_cmd(345.0, y, 9.0, false, &l.2, grey));
        c.push_str(&text_cmd(410.0, y, 9.0, false, &l.3, grey));
        c.push_str(&text_cmd(470.0, y, 9.0, false, &l.4, navy));
        y -= 22.0;
    }
    c.push_str(&line(42.0, y + 4.0, 553.0, y + 4.0, (0.82, 0.82, 0.8), 0.8));

    let ty = y - 30.0;
    c.push_str(&text_cmd(330.0, ty + 40.0, 9.0, false, "Total HT", grey));
    c.push_str(&text_cmd(470.0, ty + 40.0, 9.0, false, &d.total_ht, navy));
    c.push_str(&text_cmd(330.0, ty + 24.0, 9.0, false, "TVA", grey));
    c.push_str(&text_cmd(470.0, ty + 24.0, 9.0, false, &d.total_tva, navy));
    c.push_str(&rect(326.0, ty - 6.0, 227.0, 24.0, navy));
    c.push_str(&text_cmd(334.0, ty + 2.0, 10.0, true, "TOTAL TTC", white));
    c.push_str(&text_cmd(470.0, ty + 2.0, 10.0, true, &d.total_ttc, white));
    c.push_str(&text_cmd(42.0, ty + 18.0, 8.5, false, &d.vat_detail, grey));

    c.push_str(&rect(0.0, 0.0, 595.0, 84.0, light));
    c.push_str(&line(42.0, 60.0, 553.0, 60.0, (0.82, 0.82, 0.8), 0.7));
    c.push_str(&text_cmd(42.0, 44.0, 8.0, false, &d.note, grey));
    c.push_str(&text_cmd(
        42.0,
        26.0,
        7.5,
        false,
        "Document fictif de démonstration — aucune valeur comptable ou fiscale. Compta Plus / PGI Plus.",
        grey,
    ));
    c.push_str(&text_cmd(42.0, 14.0, 7.0, false, "Page 1 / 1", (0.6, 0.62, 0.65)));

    let content = c.as_bytes();
    let objects: Vec<Vec<u8>> = vec![
        b"<< /Type /Catalog /Pages 2 0 R >>".to_vec(),
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>".to_vec(),
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R /F2 5 0 R >> >> /Contents 6 0 R >>".to_vec(),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>".to_vec(),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>".to_vec(),
        format!(
            "<< /Length {} >>\nstream\nENDCONTENT\nendstream",
            content.len()
        )
        .into_bytes(),
    ];
    let mut out: Vec<u8> = b"%PDF-1.4\n%\xE2\xE3\xCF\xD3\n".to_vec();
    let mut offsets: Vec<usize> = Vec::new();
    for i in 0..objects.len() {
        offsets.push(out.len());
        out.extend_from_slice(format!("{} 0 obj\n", i + 1).as_bytes());
        if i == 5 {
            out.extend_from_slice(format!("<< /Length {} >>\nstream\n", content.len()).as_bytes());
            out.extend_from_slice(content);
            out.extend_from_slice(b"\nendstream");
        } else {
            out.extend_from_slice(&objects[i]);
        }
        out.extend_from_slice(b"\nendobj\n");
    }
    let xref = out.len();
    out.extend_from_slice(format!("xref\n0 {}\n0000000000 65535 f \n", offsets.len() + 1).as_bytes());
    for off in &offsets {
        out.extend_from_slice(format!("{:010} 00000 n \n", off).as_bytes());
    }
    out.extend_from_slice(
        format!(
            "trailer\n<< /Size {} /Root 1 0 R >>\nstartxref\n{}\n%%EOF\n",
            offsets.len() + 1,
            xref
        )
        .as_bytes(),
    );
    out
}

// ------------------------------------------------------------- text preview

fn unescape_pdf(s: &[u8]) -> String {
    let mut out = Vec::new();
    let mut i = 0;
    while i < s.len() {
        match s[i] {
            b'\\' if i + 1 < s.len() => {
                i += 1;
                match s[i] {
                    b'n' => out.push(b'\n'),
                    b'r' => out.push(b'\r'),
                    b't' => out.push(b'\t'),
                    b'b' => out.push(8),
                    b'f' => out.push(12),
                    b'(' => out.push(b'('),
                    b')' => out.push(b')'),
                    b'\\' => out.push(b'\\'),
                    b'0'..=b'7' => {
                        let mut v = 0u32;
                        let mut k = 0;
                        while k < 3 && i < s.len() && (b'0'..=b'7').contains(&s[i]) {
                            v = v * 8 + (s[i] - b'0') as u32;
                            i += 1;
                            k += 1;
                        }
                        i -= 1;
                        out.push(v as u8);
                    }
                    c => out.push(c),
                }
            }
            c => out.push(c),
        }
        i += 1;
    }
    // PDF strings are byte strings in WinAnsiEncoding for our documents.
    let mut text = String::new();
    for b in out {
        let c = match b {
            0x80 => '€',
            0x82 => '‚',
            0x83 => 'ƒ',
            0x84 => '„',
            0x85 => '…',
            0x86 => '†',
            0x87 => '‡',
            0x88 => 'ˆ',
            0x89 => '‰',
            0x8a => 'Š',
            0x8b => '‹',
            0x8c => 'Œ',
            0x8e => 'Ž',
            0x91 => '‘',
            0x92 => '’',
            0x93 => '“',
            0x94 => '”',
            0x95 => '•',
            0x96 => '–',
            0x97 => '—',
            0x98 => '˜',
            0x99 => '™',
            0x9a => 'š',
            0x9b => '›',
            0x9c => 'œ',
            0x9e => 'ž',
            0x9f => 'Ÿ',
            0xa0..=0xff => char::from(b),
            _ => b as char,
        };
        text.push(c);
    }
    text
}

fn extract_strings(stream: &[u8]) -> Vec<String> {
    let mut out = Vec::new();
    let mut i = 0;
    let mut in_text = false;
    while i < stream.len() {
        // BT ... ET text blocks
        if stream[i] == b'B' && stream.get(i + 1) == Some(&b'T') {
            in_text = true;
            i += 2;
            continue;
        }
        if stream[i] == b'E' && stream.get(i + 1) == Some(&b'T') {
            in_text = false;
            i += 2;
            continue;
        }
        if in_text && stream[i] == b'(' {
            let start = i + 1;
            let mut depth = 1;
            let mut j = start;
            while j < stream.len() && depth > 0 {
                if stream[j] == b'\\' {
                    j += 2;
                    continue;
                }
                if stream[j] == b'(' {
                    depth += 1;
                } else if stream[j] == b')' {
                    depth -= 1;
                }
                j += 1;
            }
            if depth == 0 {
                out.push(unescape_pdf(&stream[start..j - 1]));
            }
            i = j;
            continue;
        }
        i += 1;
    }
    out
}

fn decompress(data: &[u8]) -> Option<Vec<u8>> {
    let mut d = ZlibDecoder::new(data);
    let mut out = Vec::new();
    d.read_to_end(&mut out).ok()?;
    Some(out)
}

#[derive(Clone, Debug)]
pub struct PdfText {
    pub pages: usize,
    pub lines: Vec<String>,
    pub note: String,
}

/// Best-effort text extraction so a PDF can be read inside the app. Scanned
/// documents have no text layer and fall back to opening the original.
pub fn pdf_text(data: &[u8]) -> PdfText {
    let pages = count_occurrences(data, b"/Type /Page ");
    let mut lines = Vec::new();
    let mut i = 0;
    while let Some(pos) = find_from(data, b"stream", i) {
        let mut start = pos + 6;
        if data.get(start) == Some(&b'\r') {
            start += 1;
        }
        if data.get(start) == Some(&b'\n') {
            start += 1;
        }
        let end = find_from(data, b"endstream", start).unwrap_or(data.len());
        let raw = &data[start..end];
        let decoded = if raw.starts_with(b"\x78\x9c")
            || raw.starts_with(b"\x78\xda")
            || raw.starts_with(b"\x78\x01")
        {
            decompress(raw).unwrap_or_else(|| raw.to_vec())
        } else {
            raw.to_vec()
        };
        let text = extract_strings(&decoded);
        if !text.is_empty() {
            lines.extend(text);
        }
        i = end + 9;
    }
    let note = if lines.is_empty() {
        if pages > 0 {
            "Ce PDF ne contient pas de couche texte (document scanné ou protégé). Ouvrez l'original pour le consulter.".into()
        } else {
            "Aperçu PDF indisponible : ce fichier n'est pas un PDF lisible.".into()
        }
    } else {
        "Aperçu texte du PDF (la mise en page d'origine reste dans le fichier joint).".into()
    };
    PdfText { pages: pages.max(1), lines, note }
}

fn find_from(hay: &[u8], needle: &[u8], from: usize) -> Option<usize> {
    if from >= hay.len() {
        return None;
    }
    hay[from..]
        .windows(needle.len())
        .position(|w| w == needle)
        .map(|p| p + from)
}

fn count_occurrences(hay: &[u8], needle: &[u8]) -> usize {
    let mut count = 0;
    let mut i = 0;
    while let Some(p) = find_from(hay, needle, i) {
        count += 1;
        i = p + needle.len();
    }
    count
}
