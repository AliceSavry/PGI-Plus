//! PDFCraft's local reading engine.
//!
//! The original workspace imports PDFs by scanning objects for Flate streams and
//! reading the text operators (chunk `1f26uytiw24q1.js`, `async function eR` at
//! 0x1a535). This module keeps those rules (magic check, no scanned pages, the
//! OCR refusal) and adds what the person asked for: a page-by-page reader,
//! object streams, ToUnicode maps and page-tree ordering. It is a clean-room
//! implementation from the PDF format; no PdfCraft code is copied.
//!
//! Limits, stated in the UI too: text only (no image or layout rendering), no
//! OCR, no password decryption, no LZW/JPX filters. A PDF that only contains
//! page images yields the original's clear "OCR needed" message.

use std::collections::{BTreeMap, HashMap, HashSet};
use std::fs;
use std::io::Read;
use std::path::Path;

pub const MAX_PDF_BYTES: u64 = 64 * 1024 * 1024;
const MAX_STREAM_BYTES: usize = 64 * 1024 * 1024;
pub const MAX_OBJECTS: usize = 20_000;
pub const MAX_PAGES: usize = 2_000;

#[derive(Clone, Debug, Default, PartialEq)]
pub struct PdfPage {
    pub number: usize,
    pub text: String,
}

#[derive(Clone, Debug, Default)]
pub struct ExtractedPdf {
    pub title: String,
    pub pages: Vec<PdfPage>,
    pub warnings: Vec<String>,
    pub bytes: usize,
}

impl ExtractedPdf {
    pub fn character_count(&self) -> usize {
        self.pages.iter().map(|p| p.text.chars().count()).sum()
    }
    pub fn empty_page_count(&self) -> usize {
        self.pages.iter().filter(|p| p.text.trim().is_empty()).count()
    }
}

/// Read one PDF from disk. The file is never modified.
pub fn extract(path: &Path) -> Result<ExtractedPdf, String> {
    let meta = fs::metadata(path).map_err(|e| format!("Fichier illisible : {e}"))?;
    if meta.len() > MAX_PDF_BYTES {
        return Err(format!(
            "Fichier PDF trop volumineux ({} Mo). PDFCraft lit les fichiers jusqu'à {} Mo.",
            (meta.len() as f64 / 1_048_576.0).round() as u64,
            MAX_PDF_BYTES / 1_048_576
        ));
    }
    let data = fs::read(path).map_err(|e| format!("Fichier illisible : {e}"))?;
    let fallback = path.file_stem().map(|s| s.to_string_lossy().to_string()).unwrap_or_else(|| "Document PDF".into());
    extract_bytes(&data, &fallback)
}

pub fn extract_bytes(data: &[u8], fallback_title: &str) -> Result<ExtractedPdf, String> {
    if data.len() > MAX_PDF_BYTES as usize {
        return Err(format!("Fichier PDF trop volumineux ({} Mo maximum).", MAX_PDF_BYTES / 1_048_576));
    }
    if !data.starts_with(b"%PDF") && !data.windows(4).take(1024).any(|w| w == b"%PDF") {
        return Err("Ce fichier n'est pas un PDF valide.".into());
    }
    let mut warnings = Vec::new();
    let mut objects = parse_objects(data, &mut warnings);
    expand_object_streams(&mut objects, &mut warnings);
    if is_encrypted(data, &objects) {
        return Err("Ce PDF est protégé par un mot de passe. Déverrouillez-le avant l'import dans PDFCraft.".into());
    }
    let mut pages = collect_pages(&objects, &mut warnings);
    if pages.is_empty() {
        pages = fallback_pages(&objects, &mut warnings);
    }
    let mut out_pages = Vec::new();
    for (idx, page) in pages.iter().enumerate() {
        let text = page_text(page, &objects).unwrap_or_default();
        if !text.trim().is_empty() {
            out_pages.push(PdfPage { number: idx + 1, text });
        } else {
            out_pages.push(PdfPage { number: idx + 1, text: String::new() });
        }
    }
    if out_pages.is_empty() {
        return Err("Aucun texte n'a pu être lu dans ce PDF. S'il s'agit d'un document scanné (photos de pages), il faut d'abord le passer à un logiciel d'OCR.".into());
    }
    let empty = out_pages.iter().filter(|p| p.text.trim().is_empty()).count();
    if empty > 0 {
        warnings.push(format!(
            "{empty} page(s) sans couche de texte : les images et les pages scannées ne sont pas lues (un OCR est nécessaire)."
        ));
    }
    if out_pages.iter().all(|p| p.text.trim().is_empty()) {
        return Err("Ce PDF ne contient pas de couche de texte lisible. Les pages scannées (images) nécessitent un OCR avant l'import.".into());
    }
    let title = document_title(data, &objects).or_else(|| {
        out_pages
            .iter()
            .flat_map(|p| p.text.lines())
            .map(str::trim)
            .find(|l| !l.is_empty() && l.chars().count() >= 3)
            .map(|l| l.chars().take(90).collect::<String>())
    });
    let fallback = fallback_title.trim();
    Ok(ExtractedPdf {
        title: title.filter(|t| !t.trim().is_empty()).unwrap_or_else(|| {
            if fallback.is_empty() {
                "Document PDF".into()
            } else {
                fallback.to_string()
            }
        }),
        pages: out_pages,
        warnings,
        bytes: data.len(),
    })
}

// --------------------------------------------------------------------- objects

#[derive(Clone, Debug)]
struct Obj {
    num: u32,
    dict: Vec<u8>,
    stream: Option<Vec<u8>>,
}

fn is_ws(b: u8) -> bool {
    matches!(b, b' ' | b'\t' | b'\r' | b'\n' | b'\x0c' | 0)
}
fn is_delim(b: u8) -> bool {
    is_ws(b) || matches!(b, b'(' | b')' | b'<' | b'>' | b'[' | b']' | b'{' | b'}' | b'/' | b'%')
}

fn skip_ws(d: &[u8], mut i: usize) -> usize {
    while i < d.len() && is_ws(d[i]) {
        i += 1;
    }
    i
}

fn parse_uint(d: &[u8], mut i: usize) -> (u64, usize) {
    let mut n = 0u64;
    while i < d.len() && d[i].is_ascii_digit() && n < u64::MAX / 10 {
        n = n * 10 + (d[i] - b'0') as u64;
        i += 1;
    }
    (n, i)
}

fn parse_number(d: &[u8], start: usize) -> Option<(f64, usize)> {
    let mut i = start;
    let mut s = String::new();
    if i < d.len() && (d[i] == b'-' || d[i] == b'+') {
        s.push(d[i] as char);
        i += 1;
    }
    let mut digits = 0;
    while i < d.len() && d[i].is_ascii_digit() {
        s.push(d[i] as char);
        i += 1;
        digits += 1;
    }
    if i < d.len() && d[i] == b'.' {
        s.push('.');
        i += 1;
        while i < d.len() && d[i].is_ascii_digit() {
            s.push(d[i] as char);
            i += 1;
            digits += 1;
        }
    }
    if digits == 0 {
        return None;
    }
    s.parse::<f64>().ok().map(|n| (n, i))
}

fn token_at(d: &[u8], i: usize, tok: &[u8]) -> bool {
    if i + tok.len() > d.len() || &d[i..i + tok.len()] != tok {
        return false;
    }
    let after = d.get(i + tok.len()).copied();
    let before = if i == 0 { None } else { d.get(i - 1).copied() };
    after.map(is_delim).unwrap_or(true) && before.map(|b| is_ws(b) || is_delim(b) || b == b'>').unwrap_or(true)
}

/// End of a `<< … >>` dictionary, taking strings and nested dictionaries into
/// account. Returns the index just after the closing `>>`.
fn scan_dict_end(d: &[u8], start: usize) -> Option<usize> {
    let mut i = start;
    let mut depth = 0usize;
    while i < d.len() {
        if i + 1 < d.len() && d[i] == b'<' && d[i + 1] == b'<' {
            depth += 1;
            i += 2;
        } else if i + 1 < d.len() && d[i] == b'>' && d[i + 1] == b'>' {
            if depth == 0 {
                return None;
            }
            depth -= 1;
            i += 2;
            if depth == 0 {
                return Some(i);
            }
        } else if d[i] == b'(' {
            i = skip_literal(d, i);
        } else if d[i] == b'<' && d.get(i + 1) != Some(&b'<') {
            i = skip_hex(d, i);
        } else if d[i] == b'%' {
            while i < d.len() && d[i] != b'\n' && d[i] != b'\r' {
                i += 1;
            }
        } else {
            i += 1;
        }
    }
    None
}

fn skip_literal(d: &[u8], start: usize) -> usize {
    let mut i = start + 1;
    let mut depth = 1usize;
    while i < d.len() && depth > 0 {
        match d[i] {
            b'\\' => i += 2,
            b'(' => {
                depth += 1;
                i += 1;
            }
            b')' => {
                depth -= 1;
                i += 1;
            }
            _ => i += 1,
        }
    }
    i.min(d.len())
}

fn skip_hex(d: &[u8], start: usize) -> usize {
    let mut i = start + 1;
    while i < d.len() && d[i] != b'>' {
        i += 1;
    }
    (i + 1).min(d.len())
}

fn parse_objects(data: &[u8], warnings: &mut Vec<String>) -> BTreeMap<u32, Obj> {
    let mut out = BTreeMap::new();
    let mut i = 0usize;
    while i < data.len() && out.len() < MAX_OBJECTS {
        if !data[i].is_ascii_digit() || (i > 0 && !is_delim(data[i - 1])) {
            i += 1;
            continue;
        }
        let (num, after_num) = parse_uint(data, i);
        let mut j = skip_ws(data, after_num);
        let (gen, after_gen) = parse_uint(data, j);
        if gen > 9999 {
            i += 1;
            continue;
        }
        j = skip_ws(data, after_gen);
        if !token_at(data, j, b"obj") {
            i += 1;
            continue;
        }
        let body = skip_ws(data, j + 3);
        if body >= data.len() {
            break;
        }
        // Only dictionaries and streams carry the page tree, fonts and text.
        let (dict, after_dict) = if data[body] == b'<' && data.get(body + 1) == Some(&b'<') {
            match scan_dict_end(data, body) {
                Some(end) => (data[body..end].to_vec(), end),
                None => {
                    i = body + 1;
                    continue;
                }
            }
        } else {
            // A non-dictionary object is not needed by the reader.
            i = body + 1;
            continue;
        };
        let mut k = skip_ws(data, after_dict);
        let mut stream = None;
        if token_at(data, k, b"stream") {
            k += 6;
            if data.get(k) == Some(&b'\r') {
                k += 1;
            }
            if data.get(k) == Some(&b'\n') {
                k += 1;
            }
            let declared = direct_length(&dict);
            let mut end = None;
            if let Some(len) = declared {
                if k + len <= data.len() {
                    let after = skip_ws(data, k + len);
                    if token_at(data, after, b"endstream") {
                        end = Some(k + len);
                    }
                }
            }
            if end.is_none() {
                if let Some(pos) = find_token(data, k, b"endstream") {
                    end = Some(pos);
                }
            }
            if let Some(e) = end {
                let mut e = e;
                while e > k && (data[e - 1] == b'\n' || data[e - 1] == b'\r') {
                    e -= 1;
                }
                stream = Some(data[k..e].to_vec());
                k = e;
            }
        }
        // If the stream was unreadable, keep the dictionary so fonts/pages still
        // resolve; its content will simply be empty.
        out.insert(num as u32, Obj { num: num as u32, dict, stream });
        if let Some(pos) = find_token(data, k, b"endobj") {
            i = pos + 6;
        } else {
            i = body + 1;
        }
    }
    if out.len() >= MAX_OBJECTS {
        warnings.push(format!("PDF très volumineux : lecture arrêtée aux {MAX_OBJECTS} premiers objets."));
    }
    out
}

/// A direct `/Length n`. Indirect lengths (an `R` follows the number) are left
/// to the endstream fallback, because the length object may come later.
fn direct_length(dict: &[u8]) -> Option<usize> {
    let v = dict_value(dict, "Length")?;
    let (n, i) = parse_uint(v, 0);
    let j = skip_ws(v, i);
    if token_at(v, j, b"R") || n == 0 {
        return None;
    }
    Some(n as usize)
}

fn find_token(d: &[u8], start: usize, tok: &[u8]) -> Option<usize> {
    if tok.is_empty() || start >= d.len() {
        return None;
    }
    let mut i = start;
    while i + tok.len() <= d.len() {
        if &d[i..i + tok.len()] == tok {
            let before_ok = i == 0 || is_ws(d[i - 1]) || is_delim(d[i - 1]);
            let after_ok = i + tok.len() == d.len() || is_ws(d[i + tok.len()]) || is_delim(d[i + tok.len()]);
            if before_ok && after_ok {
                return Some(i);
            }
        }
        i += 1;
    }
    None
}

fn dict_value<'a>(dict: &'a [u8], key: &str) -> Option<&'a [u8]> {
    let needle = format!("/{key}");
    let mut i = 0usize;
    while i + needle.len() <= dict.len() {
        let rel = find_sub(&dict[i..], needle.as_bytes())?;
        let at = i + rel;
        let after = dict.get(at + needle.len()).copied();
        let boundary = after.map(|b| is_ws(b) || is_delim(b)).unwrap_or(true);
        if boundary && (at == 0 || dict[at - 1] != b'/') {
            let v = skip_ws(dict, at + needle.len());
            return Some(&dict[v..]);
        }
        i = at + needle.len();
    }
    None
}

fn find_sub(hay: &[u8], needle: &[u8]) -> Option<usize> {
    if needle.is_empty() {
        return Some(0);
    }
    hay.windows(needle.len()).position(|w| w == needle)
}

fn dict_name(dict: &[u8], key: &str) -> Option<String> {
    let v = dict_value(dict, key)?;
    if v.first() != Some(&b'/') {
        return None;
    }
    let mut i = 1;
    while i < v.len() && !is_ws(v[i]) && !is_delim(v[i]) {
        i += 1;
    }
    Some(String::from_utf8_lossy(&v[1..i]).to_string())
}

fn dict_ref(dict: &[u8], key: &str) -> Option<u32> {
    let v = dict_value(dict, key)?;
    let (n, i) = parse_uint(v, 0);
    let j = skip_ws(v, i);
    let (_gen, j2) = parse_uint(v, j);
    let j3 = skip_ws(v, j2);
    if token_at(v, j3, b"R") {
        Some(n as u32)
    } else {
        None
    }
}

fn dict_refs(dict: &[u8], key: &str) -> Vec<u32> {
    let Some(v) = dict_value(dict, key) else { return Vec::new() };
    if v.first() != Some(&b'[') {
        return dict_ref(dict, key).into_iter().collect();
    }
    let mut out = Vec::new();
    let mut i = 1;
    while i < v.len() && v[i] != b']' {
        i = skip_ws(v, i);
        if i >= v.len() || v[i] == b']' {
            break;
        }
        let (n, j) = parse_uint(v, i);
        let j = skip_ws(v, j);
        let (_g, j2) = parse_uint(v, j);
        let j3 = skip_ws(v, j2);
        if token_at(v, j3, b"R") {
            out.push(n as u32);
            i = j3 + 1;
        } else {
            i += 1;
        }
    }
    out
}

fn dict_number(dict: &[u8], key: &str) -> Option<f64> {
    let v = dict_value(dict, key)?;
    parse_number(v, 0).map(|(n, _)| n)
}

fn type_is(dict: &[u8], wanted: &str) -> bool {
    dict_name(dict, "Type").map(|t| t == wanted).unwrap_or(false)
}

fn dict_has_key(dict: &[u8], key: &str) -> bool {
    dict_value(dict, key).is_some()
}

/// `true` when the page/pages node is a page (not the page tree).
fn is_page(dict: &[u8]) -> bool {
    if type_is(dict, "Page") {
        return true;
    }
    if type_is(dict, "Pages") {
        return false;
    }
    dict_has_key(dict, "Contents") || (dict_has_key(dict, "MediaBox") && !dict_has_key(dict, "Kids"))
}

fn inline_dict(v: &[u8]) -> Option<Vec<u8>> {
    let i = skip_ws(v, 0);
    if v.get(i) == Some(&b'<') && v.get(i + 1) == Some(&b'<') {
        scan_dict_end(v, i).map(|end| v[i..end].to_vec())
    } else {
        None
    }
}

// ------------------------------------------------------------- object streams

fn expand_object_streams(objects: &mut BTreeMap<u32, Obj>, warnings: &mut Vec<String>) {
    let mut extra: Vec<Obj> = Vec::new();
    let candidates: Vec<(Vec<u8>, Vec<u8>)> = objects
        .values()
        .filter(|o| type_is(&o.dict, "ObjStm"))
        .filter_map(|o| o.stream.as_ref().map(|s| (o.dict.clone(), s.clone())))
        .collect();
    for (dict, raw) in candidates {
        let Some(decoded) = decode_stream(&dict, &raw, warnings) else { continue };
        let Some(n) = dict_number(&dict, "N").map(|x| x as usize) else { continue };
        let Some(first) = dict_number(&dict, "First").map(|x| x as usize) else { continue };
        if n == 0 || n > MAX_OBJECTS || first > decoded.len() {
            continue;
        }
        let mut pairs = Vec::new();
        let mut i = 0usize;
        for _ in 0..n {
            i = skip_ws(&decoded, i);
            let (objnum, j) = parse_uint(&decoded, i);
            let j = skip_ws(&decoded, j);
            let (off, j2) = parse_uint(&decoded, j);
            if objnum == 0 {
                break;
            }
            pairs.push((objnum as u32, off as usize));
            i = j2;
        }
        for (idx, (objnum, off)) in pairs.iter().enumerate() {
            let start = first.saturating_add(*off);
            if start >= decoded.len() {
                continue;
            }
            let end = pairs.get(idx + 1).map(|(_, o)| first.saturating_add(*o)).unwrap_or(decoded.len());
            let end = end.min(decoded.len()).max(start);
            let chunk = &decoded[start..end];
            let v = skip_ws(chunk, 0);
            if chunk.get(v) == Some(&b'<') && chunk.get(v + 1) == Some(&b'<') {
                if let Some(e) = scan_dict_end(chunk, v) {
                    extra.push(Obj { num: *objnum, dict: chunk[v..e].to_vec(), stream: None });
                }
            } else {
                // Simple values (numbers, names, arrays) are not needed; store a
                // harmless empty dictionary so a later page lookup does not fail.
                extra.push(Obj { num: *objnum, dict: b"<<>>".to_vec(), stream: None });
            }
        }
    }
    for obj in extra {
        objects.entry(obj.num).or_insert(obj);
    }
}

// ---------------------------------------------------------------------- filters

fn decode_stream(dict: &[u8], raw: &[u8], warnings: &mut Vec<String>) -> Option<Vec<u8>> {
    let filters: Vec<String> = match dict_value(dict, "Filter") {
        None => Vec::new(),
        Some(v) => {
            let t = String::from_utf8_lossy(&v[..v.len().min(200)]).to_string();
            if t.trim_start().starts_with('[') {
                let mut out = Vec::new();
                let mut rest = t.as_str();
                while let Some(pos) = rest.find('/') {
                    rest = &rest[pos + 1..];
                    let name: String = rest.chars().take_while(|c| c.is_ascii_alphanumeric()).collect();
                    let len = name.len();
                    if !name.is_empty() {
                        out.push(name);
                    }
                    rest = &rest[len..];
                }
                out
            } else {
                t.split('/').skip(1).filter_map(|s| {
                    let name: String = s.chars().take_while(|c| c.is_ascii_alphanumeric()).collect();
                    if name.is_empty() { None } else { Some(name) }
                }).collect()
            }
        }
    };
    let mut data = raw.to_vec();
    for filter in filters {
        let decoded = match filter.as_str() {
            "FlateDecode" | "Fl" => flate_decode(&data).or_else(|| {
                warnings.push("Un flux compressé n'a pas pu être décompressé.".into());
                None
            }),
            "ASCIIHexDecode" | "AHx" => ascii_hex_decode(&data),
            "ASCII85Decode" | "A85" => ascii85_decode(&data),
            "RunLengthDecode" | "RL" => run_length_decode(&data),
            other => {
                warnings.push(format!("Filtre PDF non pris en charge : {other}. Le texte de certaines pages peut manquer."));
                return None;
            }
        }?;
        data = decoded;
    }
    Some(data)
}

fn flate_decode(data: &[u8]) -> Option<Vec<u8>> {
    use flate2::read::{DeflateDecoder, ZlibDecoder};
    fn read_stream(reader: impl Read) -> Option<Vec<u8>> {
        let mut out = Vec::new();
        reader.take((MAX_STREAM_BYTES + 1) as u64).read_to_end(&mut out).ok()?;
        (out.len() <= MAX_STREAM_BYTES).then_some(out)
    }
    // A few producers write raw DEFLATE despite the name.
    read_stream(ZlibDecoder::new(data)).or_else(|| read_stream(DeflateDecoder::new(data)))
}

fn ascii_hex_decode(data: &[u8]) -> Option<Vec<u8>> {
    let mut out = Vec::new();
    let mut hi: Option<u8> = None;
    for &b in data {
        if b == b'>' {
            break;
        }
        let v = match b {
            b'0'..=b'9' => b - b'0',
            b'a'..=b'f' => b - b'a' + 10,
            b'A'..=b'F' => b - b'A' + 10,
            _ => continue,
        };
        if let Some(h) = hi.take() {
            out.push((h << 4) | v);
        } else {
            hi = Some(v);
        }
    }
    if let Some(h) = hi {
        out.push(h << 4);
    }
    Some(out)
}

fn ascii85_decode(data: &[u8]) -> Option<Vec<u8>> {
    let mut out = Vec::new();
    let mut group = [0u8; 5];
    let mut n = 0usize;
    let mut i = 0usize;
    if data.starts_with(b"<~") {
        i = 2;
    }
    while i < data.len() {
        let b = data[i];
        i += 1;
        if b == b'~' {
            break;
        }
        if b == b'z' && n == 0 {
            out.extend_from_slice(&[0, 0, 0, 0]);
            continue;
        }
        if !(b'!'..=b'u').contains(&b) {
            continue;
        }
        group[n] = b - b'!';
        n += 1;
        if n == 5 {
            let mut v = 0u32;
            for g in group {
                v = v.saturating_mul(85).saturating_add(g as u32);
            }
            out.extend_from_slice(&v.to_be_bytes());
            n = 0;
        }
    }
    if n > 1 {
        for g in group.iter_mut().skip(n) {
            *g = 84;
        }
        let mut v = 0u32;
        for g in group {
            v = v.saturating_mul(85).saturating_add(g as u32);
        }
        let bytes = v.to_be_bytes();
        out.extend_from_slice(&bytes[..n - 1]);
    }
    Some(out)
}

fn run_length_decode(data: &[u8]) -> Option<Vec<u8>> {
    let mut out = Vec::new();
    let mut i = 0;
    while i < data.len() {
        if out.len() > MAX_STREAM_BYTES - 128 { return None; }
        let n = data[i] as i32;
        i += 1;
        if n == 128 {
            break;
        } else if n < 128 {
            let count = n as usize + 1;
            let end = (i + count).min(data.len());
            out.extend_from_slice(&data[i..end]);
            i = end;
        } else {
            if i < data.len() {
                out.extend(std::iter::repeat(data[i]).take((257 - n as usize).min(1_000_000)));
            }
            i += 1;
        }
    }
    Some(out)
}

// ------------------------------------------------------------------- page tree

#[derive(Clone, Debug)]
struct PageNode {
    dict: Vec<u8>,
    resources: Vec<u8>,
}

fn resolve_dict<'a>(num: u32, objects: &'a BTreeMap<u32, Obj>) -> Option<&'a Obj> {
    objects.get(&num)
}

fn collect_pages(objects: &BTreeMap<u32, Obj>, warnings: &mut Vec<String>) -> Vec<PageNode> {
    let mut pages = Vec::new();
    let mut roots = Vec::new();
    for obj in objects.values() {
        if type_is(&obj.dict, "Catalog") {
            if let Some(r) = dict_ref(&obj.dict, "Pages") {
                roots.push(r);
            }
        }
    }
    if roots.is_empty() {
        // Some broken files have no catalog; start from any page tree.
        for (num, obj) in objects {
            if type_is(&obj.dict, "Pages") {
                roots.push(*num);
            }
        }
    }
    let mut seen = HashSet::new();
    for root in roots {
        walk_pages(root, objects, &[], &mut pages, &mut seen, 0, warnings);
    }
    if pages.is_empty() {
        for (_, obj) in objects {
            if is_page(&obj.dict) {
                let resources = resolve_resources(&obj.dict, objects).unwrap_or_default();
                pages.push(PageNode { dict: obj.dict.clone(), resources });
            }
        }
    }
    pages.truncate(MAX_PAGES);
    pages
}

fn walk_pages(
    num: u32,
    objects: &BTreeMap<u32, Obj>,
    inherited: &[u8],
    out: &mut Vec<PageNode>,
    seen: &mut HashSet<u32>,
    depth: usize,
    warnings: &mut Vec<String>,
) {
    if depth > 64 || out.len() >= MAX_PAGES || !seen.insert(num) {
        return;
    }
    let Some(obj) = resolve_dict(num, objects) else { return };
    let own_res = resolve_resources(&obj.dict, objects);
    let resources = own_res.clone().unwrap_or_else(|| inherited.to_vec());
    if type_is(&obj.dict, "Pages") || dict_has_key(&obj.dict, "Kids") {
        for kid in dict_refs(&obj.dict, "Kids") {
            walk_pages(kid, objects, &resources, out, seen, depth + 1, warnings);
        }
    } else {
        out.push(PageNode { dict: obj.dict.clone(), resources });
    }
}

fn resolve_resources(dict: &[u8], objects: &BTreeMap<u32, Obj>) -> Option<Vec<u8>> {
    if let Some(v) = dict_value(dict, "Resources") {
        if let Some(d) = inline_dict(v) {
            return Some(d);
        }
        if let Some(r) = dict_ref(dict, "Resources") {
            return objects.get(&r).map(|o| o.dict.clone());
        }
    }
    None
}

fn fallback_pages(objects: &BTreeMap<u32, Obj>, warnings: &mut Vec<String>) -> Vec<PageNode> {
    let mut pages = Vec::new();
    for (_, obj) in objects {
        let Some(stream) = &obj.stream else { continue };
        if obj.dict.len() > 8 && (stream.windows(2).any(|w| w == b"BT") || stream.windows(2).any(|w| w == b"Tj")) {
            pages.push(PageNode { dict: obj.dict.clone(), resources: resolve_resources(&obj.dict, objects).unwrap_or_default() });
        }
    }
    if !pages.is_empty() {
        warnings.push("Arborescence de pages incomplète : le texte a été lu dans l'ordre des flux.".into());
    }
    pages
}

fn page_text(page: &PageNode, objects: &BTreeMap<u32, Obj>) -> Option<String> {
    let contents = dict_refs(&page.dict, "Contents");
    let mut stream = Vec::new();
    for c in contents {
        if let Some(obj) = objects.get(&c) {
            if let Some(raw) = &obj.stream {
                if let Some(decoded) = decode_stream(&obj.dict, raw, &mut Vec::new()) {
                    stream.extend_from_slice(&decoded);
                    stream.push(b'\n');
                }
            }
        }
    }
    if stream.is_empty() {
        // Some page objects embed /Contents as a direct stream-like string;
        // nothing more can be read without a stream object.
        return Some(String::new());
    }
    Some(extract_text(&stream, &page.resources, objects))
}

// --------------------------------------------------------------- font decoding

#[derive(Clone, Debug, Default)]
struct FontDecoder {
    two_byte: bool,
    cmap: Option<CMap>,
}

#[derive(Clone, Debug, Default)]
struct CMap {
    map: HashMap<u32, String>,
    code_bytes: usize,
}

impl FontDecoder {
    fn decode(&self, bytes: &[u8]) -> String {
        if let Some(cmap) = &self.cmap {
            if !cmap.map.is_empty() {
                let step = cmap.code_bytes.max(1);
                let mut out = String::new();
                let mut i = 0;
                while i < bytes.len() {
                    let end = (i + step).min(bytes.len());
                    let mut code = 0u32;
                    for &b in &bytes[i..end] {
                        code = (code << 8) | b as u32;
                    }
                    if let Some(s) = cmap.map.get(&code) {
                        out.push_str(s);
                    } else if (0x20..0x7f).contains(&code) {
                        out.push(code as u8 as char);
                    }
                    i = end;
                }
                return out;
            }
        }
        if self.two_byte {
            let mut out = String::new();
            let mut i = 0;
            while i + 1 < bytes.len() {
                let code = ((bytes[i] as u32) << 8) | bytes[i + 1] as u32;
                if let Some(c) = char::from_u32(code) {
                    if !c.is_control() {
                        out.push(c);
                    }
                } else if (0x20..0x7f).contains(&code) {
                    out.push(code as u8 as char);
                }
                i += 2;
            }
            if i < bytes.len() {
                out.push(cp1252(bytes[i]));
            }
            out
        } else {
            bytes.iter().map(|&b| cp1252(b)).collect()
        }
    }
}

fn cp1252(b: u8) -> char {
    // Windows-1252 is what most simple PDF fonts mean; 0x80–0x9F differ from
    // Latin-1 and carry the quotes/dashes that show up in real documents.
    const HIGH: [char; 32] = [
        '€', '\u{81}', '‚', 'ƒ', '„', '…', '†', '‡', 'ˆ', '‰', 'Š', '‹', 'Œ', '\u{8d}', 'Ž', '\u{8f}',
        '\u{90}', '‘', '’', '“', '”', '•', '–', '—', '˜', '™', 'š', '›', 'œ', '\u{9d}', 'ž', 'Ÿ',
    ];
    match b {
        0x80..=0x9f => HIGH[(b - 0x80) as usize],
        _ => b as char,
    }
}

fn fonts_for_page(resources: &[u8], objects: &BTreeMap<u32, Obj>) -> HashMap<String, FontDecoder> {
    let mut out = HashMap::new();
    let Some(fonts) = dict_value(resources, "Font") else { return out };
    let dict = if let Some(d) = inline_dict(fonts) {
        d
    } else {
        // Resolve `/Font N 0 R`.
        let mut i = skip_ws(fonts, 0);
        let (n, j) = parse_uint(fonts, i);
        i = skip_ws(fonts, j);
        let (_g, j) = parse_uint(fonts, i);
        i = skip_ws(fonts, j);
        if token_at(fonts, i, b"R") {
            match objects.get(&(n as u32)) {
                Some(o) => o.dict.clone(),
                None => return out,
            }
        } else {
            return out;
        }
    };
    let dict = &dict;
    let mut i = 0usize;
    while i < dict.len() {
        if dict[i] != b'/' {
            i += 1;
            continue;
        }
        let start = i + 1;
        let mut j = start;
        while j < dict.len() && !is_ws(dict[j]) && !is_delim(dict[j]) {
            j += 1;
        }
        let name = String::from_utf8_lossy(&dict[start..j]).to_string();
        let mut k = skip_ws(dict, j);
        let (n, k2) = parse_uint(dict, k);
        k = skip_ws(dict, k2);
        let (_g, k3) = parse_uint(dict, k);
        k = skip_ws(dict, k3);
        if token_at(dict, k, b"R") {
            if let Some(obj) = objects.get(&(n as u32)) {
                out.insert(name, build_font_decoder(&obj.dict, objects));
            }
            i = k + 1;
        } else {
            i = j;
        }
    }
    out
}

fn build_font_decoder(dict: &[u8], objects: &BTreeMap<u32, Obj>) -> FontDecoder {
    let subtype = dict_name(dict, "Subtype").unwrap_or_default();
    let encoding = dict_name(dict, "Encoding").unwrap_or_default();
    let two_byte = subtype == "Type0" || encoding == "Identity-H" || encoding == "Identity-V";
    let mut cmap = None;
    if let Some(r) = dict_ref(dict, "ToUnicode") {
        if let Some(obj) = objects.get(&r) {
            if let Some(raw) = &obj.stream {
                if let Some(decoded) = decode_stream(&obj.dict, raw, &mut Vec::new()) {
                    let parsed = parse_cmap(&decoded);
                    if !parsed.map.is_empty() {
                        cmap = Some(parsed);
                    }
                }
            }
        }
    }
    FontDecoder { two_byte, cmap }
}

fn parse_cmap(data: &[u8]) -> CMap {
    let mut cmap = CMap::default();
    let mut i = 0usize;
    let mut code_bytes = 1usize;
    while i < data.len() {
        i = skip_ws(data, i);
        if i >= data.len() {
            break;
        }
        if token_at(data, i, b"beginbfchar") {
            i += 11;
            loop {
                i = skip_ws(data, i);
                if i >= data.len() || token_at(data, i, b"endbfchar") {
                    i += 9;
                    break;
                }
                let Some((src, j)) = hex_token(data, i) else { break };
                i = skip_ws(data, j);
                let Some((dst, j2)) = hex_token(data, i) else { break };
                i = j2;
                if let Some(code) = bytes_to_code(&src) {
                    code_bytes = code_bytes.max(src.len());
                    cmap.map.insert(code, pdf_string_to_unicode(&dst));
                }
            }
            continue;
        }
        if token_at(data, i, b"beginbfrange") {
            i += 12;
            loop {
                i = skip_ws(data, i);
                if i >= data.len() || token_at(data, i, b"endbfrange") {
                    i += 11;
                    break;
                }
                let Some((lo, j)) = hex_token(data, i) else { break };
                i = skip_ws(data, j);
                let Some((hi, j2)) = hex_token(data, i) else { break };
                i = skip_ws(data, j2);
                let (Some(lo), Some(hi)) = (bytes_to_code(&lo), bytes_to_code(&hi)) else { continue };
                if hi < lo || hi - lo > 65_535 {
                    continue;
                }
                code_bytes = code_bytes.max(2);
                if data.get(i) == Some(&b'[') {
                    i += 1;
                    let mut code = lo;
                    while code <= hi {
                        i = skip_ws(data, i);
                        if data.get(i) == Some(&b']') {
                            i += 1;
                            break;
                        }
                        let Some((dst, j3)) = hex_token(data, i) else { break };
                        cmap.map.insert(code, pdf_string_to_unicode(&dst));
                        i = j3;
                        code += 1;
                    }
                } else {
                    let Some((dst, j3)) = hex_token(data, i) else { break };
                    i = j3;
                    let base = bytes_to_code(&dst).unwrap_or(0);
                    for code in lo..=hi {
                        if let Some(c) = char::from_u32(base + (code - lo)) {
                            cmap.map.insert(code, c.to_string());
                        }
                    }
                }
            }
            continue;
        }
        i += 1;
    }
    cmap.code_bytes = code_bytes;
    cmap
}

fn hex_token(d: &[u8], start: usize) -> Option<(Vec<u8>, usize)> {
    if d.get(start) != Some(&b'<') || d.get(start + 1) == Some(&b'<') {
        return None;
    }
    let mut i = start + 1;
    let mut nibbles = Vec::new();
    while i < d.len() && d[i] != b'>' {
        let b = d[i];
        let v = match b {
            b'0'..=b'9' => Some(b - b'0'),
            b'a'..=b'f' => Some(b - b'a' + 10),
            b'A'..=b'F' => Some(b - b'A' + 10),
            b' ' | b'\t' | b'\r' | b'\n' => None,
            _ => None,
        };
        if let Some(v) = v {
            nibbles.push(v);
        }
        i += 1;
    }
    let mut out = Vec::new();
    let mut k = 0;
    while k + 1 < nibbles.len() {
        out.push((nibbles[k] << 4) | nibbles[k + 1]);
        k += 2;
    }
    if nibbles.len() % 2 == 1 {
        out.push(nibbles[nibbles.len() - 1] << 4);
    }
    Some((out, (i + 1).min(d.len())))
}

fn bytes_to_code(b: &[u8]) -> Option<u32> {
    if b.is_empty() || b.len() > 4 {
        return None;
    }
    Some(b.iter().fold(0u32, |acc, &x| (acc << 8) | x as u32))
}

fn pdf_string_to_unicode(b: &[u8]) -> String {
    if b.len() == 1 {
        return cp1252(b[0]).to_string();
    }
    let be: Vec<u16> = b.chunks(2).map(|c| if c.len() == 2 { ((c[0] as u16) << 8) | c[1] as u16 } else { c[0] as u16 }).collect();
    let mut out = String::new();
    for c in char::decode_utf16(be) {
        out.push(c.unwrap_or('\u{fffd}'));
    }
    out
}

// ------------------------------------------------------------- text extraction

#[derive(Clone, Debug)]
enum Tok {
    Num(f64),
    Name(String),
    Str(Vec<u8>),
    Arr(Vec<Tok>),
}

fn extract_text(content: &[u8], resources: &[u8], objects: &BTreeMap<u32, Obj>) -> String {
    let fonts = fonts_for_page(resources, objects);
    let default_font = FontDecoder::default();
    let mut current = default_font;
    let mut font_size = 11.0f64;
    let mut out = String::new();
    let mut operands: Vec<Tok> = Vec::new();
    let mut last_y: Option<f64> = None;
    let mut i = 0usize;

    let newline = |out: &mut String| {
        while out.ends_with(' ') {
            out.pop();
        }
        if !out.is_empty() && !out.ends_with('\n') {
            out.push('\n');
        }
    };
    let space = |out: &mut String| {
        if !out.is_empty() && !out.ends_with([' ', '\n']) {
            out.push(' ');
        }
    };

    while i < content.len() {
        i = skip_ws(content, i);
        if i >= content.len() {
            break;
        }
        let b = content[i];
        match b {
            b'%' => {
                while i < content.len() && content[i] != b'\n' && content[i] != b'\r' {
                    i += 1;
                }
            }
            b'(' => {
                let (s, next) = read_literal(content, i);
                operands.push(Tok::Str(s));
                i = next;
            }
            b'<' if content.get(i + 1) == Some(&b'<') => {
                // Dictionaries only occur in marked content; skip them.
                i = scan_dict_end(content, i).unwrap_or(i + 2);
                operands.clear();
            }
            b'<' => {
                let (s, next) = read_hex_string(content, i);
                operands.push(Tok::Str(s));
                i = next;
            }
            b'[' => {
                let (arr, next) = read_array(content, i);
                operands.push(Tok::Arr(arr));
                i = next;
            }
            b'/' => {
                let start = i + 1;
                let mut j = start;
                while j < content.len() && !is_ws(content[j]) && !is_delim(content[j]) {
                    j += 1;
                }
                operands.push(Tok::Name(String::from_utf8_lossy(&content[start..j]).to_string()));
                i = j;
            }
            b'+' | b'-' | b'.' | b'0'..=b'9' => {
                if let Some((n, next)) = parse_number(content, i) {
                    operands.push(Tok::Num(n));
                    i = next;
                } else {
                    i += 1;
                }
            }
            b'A'..=b'Z' | b'a'..=b'z' | b'*' | b'\'' | b'"' => {
                let start = i;
                let mut j = i;
                while j < content.len() && (content[j].is_ascii_alphabetic() || matches!(content[j], b'*' | b'\'' | b'"')) {
                    j += 1;
                }
                let op = &content[start..j];
                i = j;
                match op {
                    b"BI" => {
                        // Inline image: jump to the EI operator.
                        if let Some(ei) = find_inline_image_end(content, i) {
                            i = ei;
                        }
                    }
                    b"Tf" => {
                        if let Some(Tok::Name(name)) = operands.iter().rev().find(|t| matches!(t, Tok::Name(_))) {
                            current = fonts.get(name).cloned().unwrap_or_default();
                        }
                        if let Some(Tok::Num(n)) = operands.iter().rev().find(|t| matches!(t, Tok::Num(_))) {
                            font_size = *n;
                        }
                    }
                    b"Tj" => {
                        if let Some(Tok::Str(s)) = operands.last() {
                            let text = current.decode(s);
                            if !text.is_empty() {
                                out.push_str(&text);
                            }
                        }
                    }
                    b"'" => {
                        newline(&mut out);
                        if let Some(Tok::Str(s)) = operands.last() {
                            let text = current.decode(s);
                            out.push_str(&text);
                        }
                    }
                    b"\"" => {
                        newline(&mut out);
                        if let Some(Tok::Str(s)) = operands.last() {
                            let text = current.decode(s);
                            out.push_str(&text);
                        }
                    }
                    b"TJ" => {
                        if let Some(Tok::Arr(arr)) = operands.last() {
                            for t in arr {
                                match t {
                                    Tok::Str(s) => {
                                        let text = current.decode(s);
                                        out.push_str(&text);
                                    }
                                    Tok::Num(n) if *n <= -120.0 => space(&mut out),
                                    _ => {}
                                }
                            }
                        }
                    }
                    b"Td" | b"TD" => {
                        let nums: Vec<f64> = operands.iter().filter_map(|t| if let Tok::Num(n) = t { Some(*n) } else { None }).collect();
                        if nums.len() >= 2 {
                            let (dx, dy) = (nums[nums.len() - 2], nums[nums.len() - 1]);
                            if dy.abs() > 1.0 {
                                newline(&mut out);
                            } else if dx > 8.0 {
                                space(&mut out);
                            }
                        }
                    }
                    b"T*" => newline(&mut out),
                    b"BT" => newline(&mut out),
                    b"ET" => newline(&mut out),
                    b"Tm" => {
                        let nums: Vec<f64> = operands.iter().filter_map(|t| if let Tok::Num(n) = t { Some(*n) } else { None }).collect();
                        if nums.len() >= 6 {
                            let y = nums[5];
                            if last_y.map(|prev| (prev - y).abs() > 1.0).unwrap_or(false) {
                                newline(&mut out);
                            }
                            last_y = Some(y);
                        }
                    }
                    _ => {}
                }
                operands.clear();
            }
            _ => {
                i += 1;
            }
        }
        let _ = font_size;
    }
    normalize_text(&out)
}

fn read_literal(d: &[u8], start: usize) -> (Vec<u8>, usize) {
    let mut out = Vec::new();
    let mut i = start + 1;
    let mut depth = 1usize;
    while i < d.len() && depth > 0 {
        match d[i] {
            b'\\' => {
                i += 1;
                if i >= d.len() {
                    break;
                }
                match d[i] {
                    b'n' => out.push(b'\n'),
                    b'r' => out.push(b'\r'),
                    b't' => out.push(b'\t'),
                    b'b' => out.push(8),
                    b'f' => out.push(12),
                    b'(' => out.push(b'('),
                    b')' => out.push(b')'),
                    b'\\' => out.push(b'\\'),
                    b'\r' => {
                        if d.get(i + 1) == Some(&b'\n') {
                            i += 1;
                        }
                    }
                    b'\n' => {}
                    b'0'..=b'7' => {
                        let mut v = (d[i] - b'0') as u32;
                        let mut k = 0;
                        while k < 2 && i + 1 < d.len() && (b'0'..=b'7').contains(&d[i + 1]) {
                            i += 1;
                            v = v * 8 + (d[i] - b'0') as u32;
                            k += 1;
                        }
                        out.push((v & 0xff) as u8);
                    }
                    other => out.push(other),
                }
                i += 1;
            }
            b'(' => {
                depth += 1;
                out.push(b'(');
                i += 1;
            }
            b')' => {
                depth -= 1;
                if depth > 0 {
                    out.push(b')');
                }
                i += 1;
            }
            other => {
                out.push(other);
                i += 1;
            }
        }
    }
    (out, i)
}

fn read_hex_string(d: &[u8], start: usize) -> (Vec<u8>, usize) {
    let (bytes, next) = hex_token(d, start).unwrap_or((Vec::new(), start + 1));
    (bytes, next)
}

fn read_array(d: &[u8], start: usize) -> (Vec<Tok>, usize) {
    let mut out = Vec::new();
    let mut i = start + 1;
    while i < d.len() {
        i = skip_ws(d, i);
        if i >= d.len() {
            break;
        }
        match d[i] {
            b']' => {
                i += 1;
                break;
            }
            b'(' => {
                let (s, next) = read_literal(d, i);
                out.push(Tok::Str(s));
                i = next;
            }
            b'<' if d.get(i + 1) != Some(&b'<') => {
                let (s, next) = read_hex_string(d, i);
                out.push(Tok::Str(s));
                i = next;
            }
            b'<' => {
                i = scan_dict_end(d, i).unwrap_or(i + 2);
            }
            b'/' => {
                let s = i + 1;
                let mut j = s;
                while j < d.len() && !is_ws(d[j]) && !is_delim(d[j]) {
                    j += 1;
                }
                out.push(Tok::Name(String::from_utf8_lossy(&d[s..j]).to_string()));
                i = j;
            }
            b'+' | b'-' | b'.' | b'0'..=b'9' => {
                if let Some((n, next)) = parse_number(d, i) {
                    out.push(Tok::Num(n));
                    i = next;
                } else {
                    i += 1;
                }
            }
            b'[' => {
                let (arr, next) = read_array(d, i);
                out.push(Tok::Arr(arr));
                i = next;
            }
            _ => i += 1,
        }
    }
    (out, i)
}

fn find_inline_image_end(d: &[u8], start: usize) -> Option<usize> {
    let mut i = start;
    while i + 1 < d.len() {
        if d[i] == b'E' && d[i + 1] == b'I' && (i == 0 || is_ws(d[i - 1])) && (i + 2 == d.len() || is_ws(d[i + 2]) || is_delim(d[i + 2])) {
            return Some(i + 2);
        }
        i += 1;
    }
    None
}

fn normalize_text(s: &str) -> String {
    let mut lines = Vec::new();
    let mut current = String::new();
    for c in s.chars() {
        match c {
            '\n' | '\r' => {
                let line = current.split_whitespace().collect::<Vec<_>>().join(" ");
                if !line.is_empty() {
                    lines.push(line);
                }
                current.clear();
            }
            '\t' => current.push(' '),
            c if c.is_control() => {}
            c => current.push(c),
        }
    }
    let line = current.split_whitespace().collect::<Vec<_>>().join(" ");
    if !line.is_empty() {
        lines.push(line);
    }
    // Collapse runs of empty lines while keeping paragraph breaks.
    let mut out = String::new();
    let mut blank = 0;
    for line in lines {
        out.push_str(&line);
        out.push('\n');
        if line.is_empty() {
            blank += 1;
            if blank > 1 {
                out.pop();
            }
        } else {
            blank = 0;
        }
    }
    out.trim().to_string()
}

// --------------------------------------------------------------------- metadata

fn is_encrypted(data: &[u8], objects: &BTreeMap<u32, Obj>) -> bool {
    if let Some(pos) = find_sub(data, b"trailer") {
        if let Some(end) = scan_dict_end(data, skip_ws(data, pos + 7)) {
            if dict_has_key(&data[skip_ws(data, pos + 7)..end], "Encrypt") {
                return true;
            }
        }
    }
    for obj in objects.values() {
        if type_is(&obj.dict, "XRef") && dict_has_key(&obj.dict, "Encrypt") {
            return true;
        }
        if type_is(&obj.dict, "Catalog") && dict_has_key(&obj.dict, "Encrypt") {
            return true;
        }
        if dict_name(&obj.dict, "Filter").as_deref() == Some("Standard") && dict_has_key(&obj.dict, "O") && dict_has_key(&obj.dict, "U") {
            return true;
        }
    }
    false
}

fn document_title(data: &[u8], objects: &BTreeMap<u32, Obj>) -> Option<String> {
    let mut direct = None;
    for obj in objects.values() {
        if let Some(v) = dict_value(&obj.dict, "Title") {
            let raw = if v.first() == Some(&b'(') {
                let (s, _) = read_literal(v, 0);
                s
            } else if v.first() == Some(&b'<') {
                let (s, _) = read_hex_string(v, 0);
                s
            } else {
                continue;
            };
            let title = pdf_string_to_unicode(&raw).trim().to_string();
            if !title.is_empty() && !title.eq_ignore_ascii_case("untitled") {
                if obj.dict.len() > 2 {
                    direct = Some(title);
                }
                if direct.is_some() {
                    break;
                }
            }
        }
    }
    if direct.is_some() {
        return direct;
    }
    if let Some(pos) = find_sub(data, b"trailer") {
        if let Some(dict_start) = data.get(skip_ws(data, pos + 7)).filter(|b| **b == b'<') {
            let _ = dict_start;
            if let Some(end) = scan_dict_end(data, skip_ws(data, pos + 7)) {
                let trailer = &data[skip_ws(data, pos + 7)..end];
                if let Some(info) = dict_ref(trailer, "Info") {
                    if let Some(obj) = objects.get(&info) {
                        if let Some(v) = dict_value(&obj.dict, "Title") {
                            let raw = if v.first() == Some(&b'(') {
                                let (s, _) = read_literal(v, 0);
                                s
                            } else if v.first() == Some(&b'<') {
                                let (s, _) = read_hex_string(v, 0);
                                s
                            } else {
                                return None;
                            };
                            let title = pdf_string_to_unicode(&raw).trim().to_string();
                            if !title.is_empty() {
                                return Some(title);
                            }
                        }
                    }
                }
            }
        }
    }
    // Info may be an indirect object found without a trailer.
    for obj in objects.values() {
        if dict_has_key(&obj.dict, "Producer") || dict_has_key(&obj.dict, "Creator") {
            if let Some(v) = dict_value(&obj.dict, "Title") {
                let raw = if v.first() == Some(&b'(') {
                    let (s, _) = read_literal(v, 0);
                    s
                } else if v.first() == Some(&b'<') {
                    let (s, _) = read_hex_string(v, 0);
                    s
                } else {
                    continue;
                };
                let title = pdf_string_to_unicode(&raw).trim().to_string();
                if !title.is_empty() && !title.eq_ignore_ascii_case("untitled") {
                    return Some(title);
                }
            }
        }
    }
    None
}

#[cfg(test)]
mod tests {
    use super::*;

    fn md_pdf(pages: &[&str], compressed: bool) -> Vec<u8> {
        let mut body: Vec<u8> = Vec::new();
        body.extend_from_slice(b"%PDF-1.4\n");
        body.extend_from_slice(b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n");
        let kids: Vec<String> = pages.iter().enumerate().map(|(i, _)| format!("{} 0 R", i + 10)).collect();
        body.extend_from_slice(
            format!("2 0 obj\n<< /Type /Pages /Kids [{}] /Count {} >>\nendobj\n", kids.join(" "), pages.len()).as_bytes(),
        );
        body.extend_from_slice(b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>\nendobj\n");
        for (i, text) in pages.iter().enumerate() {
            let num = i + 10;
            let content_num = i + 20;
            let stream = format!("BT /F1 14 Tf 72 700 Td ({text}) Tj ET");
            let (raw, dict) = if compressed {
                use flate2::write::ZlibEncoder;
                use flate2::Compression;
                use std::io::Write;
                let mut enc = ZlibEncoder::new(Vec::new(), Compression::default());
                enc.write_all(stream.as_bytes()).unwrap();
                let z = enc.finish().unwrap();
                let len = z.len();
                (z, format!("<< /Length {len} /Filter /FlateDecode >>"))
            } else {
                (stream.clone().into_bytes(), format!("<< /Length {} >>", stream.len()))
            };
            body.extend_from_slice(
                format!(
                    "{num} 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 5 0 R >> >> /Contents {content_num} 0 R >>\nendobj\n"
                )
                .as_bytes(),
            );
            body.extend_from_slice(format!("{content_num} 0 obj\n{dict}\nstream\n").as_bytes());
            body.extend_from_slice(&raw);
            body.extend_from_slice(b"\nendstream\nendobj\n");
        }
        body.extend_from_slice(b"trailer\n<< /Root 1 0 R >>\n%%EOF\n");
        body
    }

    #[test]
    fn reads_two_pages_in_order() {
        let pdf = md_pdf(&["Bonjour", "Deuxieme page"], false);
        let doc = extract_bytes(&pdf, "essai").unwrap();
        assert_eq!(doc.pages.len(), 2);
        assert_eq!(doc.pages[0].number, 1);
        assert_eq!(doc.pages[0].text, "Bonjour");
        assert_eq!(doc.pages[1].text, "Deuxieme page");
        assert_eq!(doc.title, "Bonjour");
    }

    #[test]
    fn reads_flate_streams() {
        let pdf = md_pdf(&["Cafe a l'equipe"], true);
        let doc = extract_bytes(&pdf, "").unwrap();
        assert_eq!(doc.pages[0].text, "Cafe a l'equipe");
    }

    #[test]
    fn decodes_cp1252_accents() {
        let content = b"BT /F1 12 Tf (Caf\xe9 \xe0 l'\xe9quipe) Tj ET";
        let text = extract_text(content, b"<<>>", &BTreeMap::new());
        assert_eq!(text, "Café à l'équipe");
    }

    #[test]
    fn rejects_non_pdf() {
        assert!(extract_bytes(b"not a pdf", "x").is_err());
    }

    #[test]
    fn rejects_scanned_only_pdf() {
        let mut body = String::new();
        body.push_str("%PDF-1.4\n1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n");
        body.push_str("3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << >> /Contents 4 0 R >>\nendobj\n");
        body.push_str("4 0 obj\n<< /Length 0 >>\nstream\n\nendstream\nendobj\ntrailer\n<< /Root 1 0 R >>\n%%EOF\n");
        let err = extract_bytes(body.as_bytes(), "scan").unwrap_err();
        assert!(err.contains("OCR"));
    }

    #[test]
    fn reads_bfchar_cmap() {
        let cmap = b"begincmap\n1 beginbfchar\n<0041> <00E9>\nendbfchar\nendcmap";
        let parsed = parse_cmap(cmap);
        assert_eq!(parsed.map.get(&0x41).map(String::as_str), Some("é"));
    }

    #[test]
    fn password_is_refused() {
        let pdf = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog /Pages 2 0 R /Encrypt 9 0 R >>\nendobj\ntrailer\n<< /Root 1 0 R /Encrypt 9 0 R >>\n%%EOF\n";
        let err = extract_bytes(pdf, "x").unwrap_err();
        assert!(err.contains("mot de passe"));
    }

    #[test]
    fn text_operator_spacing() {
        let content = b"BT /F1 12 Tf (Bonjour) Tj ( le) Tj ( monde) Tj ET";
        let text = extract_text(content, b"<<>>", &BTreeMap::new());
        assert_eq!(text, "Bonjour le monde");
    }
}
