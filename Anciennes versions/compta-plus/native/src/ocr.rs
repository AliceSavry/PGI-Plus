//! Local document reading for supplier invoices.
//!
//! Two honest paths, never a network call:
//! 1. a PDF text layer is read directly (the common case for supplier PDFs);
//! 2. a photo or scanned page goes through the OCR engine already installed
//!    in Windows (`Windows.Media.Ocr`), which runs on the PC.
//!
//! The extracted text is then matched against the dossier's known suppliers,
//! and a purchase draft is proposed. Every proposed value stays editable and
//! must be validated by a person; OCR never posts a validated entry by itself.

use crate::platform_fs::VirtualPath;

use crate::model::*;
use crate::util::*;
use std::path::Path;

#[derive(Clone, Debug, Default)]
pub struct OcrExtract {
    pub text: String,
    pub source: String,
    pub note: String,
}

#[derive(Clone, Debug, Default)]
pub struct OcrLine {
    pub description: String,
    pub montant: Cents,
}

#[derive(Clone, Debug, Default)]
pub struct OcrInvoice {
    pub fournisseur: String,
    pub tiers_id: String,
    pub numero: String,
    pub date: Option<Date>,
    pub echeance: Option<Date>,
    pub libelle: String,
    pub total_ttc: Cents,
    pub total_ht: Cents,
    pub tva: Cents,
    pub taux_bp: i64,
    pub compte_charge: String,
    pub lignes: Vec<OcrLine>,
    pub confiance: String,
    pub indices: Vec<String>,
}

/// Ce que la personne confirme avant de créer l'écriture. Tous les champs
/// viennent de l'OCR mais restent modifiables dans la fenêtre.
#[derive(Clone, Debug)]
pub struct PurchaseInput {
    pub tiers: String,
    pub compte: String,
    pub date: Date,
    pub echeance: Option<Date>,
    pub reference: String,
    pub libelle: String,
    pub ttc: Cents,
    pub ht: Cents,
    pub tva: Cents,
    pub taux_bp: i64,
    pub analytique: Vec<(String, String)>,
}

// ------------------------------------------------------------------ reading

pub fn extract_text(path: &Path) -> Result<OcrExtract, String> {
    let bytes = crate::platform_fs::read(path).map_err(|e| format!("Lecture impossible : {e}"))?;
    let ext = path
        .extension()
        .map(|e| e.to_string_lossy().to_lowercase())
        .unwrap_or_default();
    let sidecar = sidecar_path(path);
    if let Some(side) = &sidecar {
        if let Ok(text) = crate::platform_fs::read_to_string(side) {
            if !text.trim().is_empty() {
                return Ok(OcrExtract {
                    text,
                    source: "texte OCR fourni à côté du document".into(),
                    note: format!("Lu depuis {}.", side.file_name().unwrap_or_default().to_string_lossy()),
                });
            }
        }
    }
    if bytes.starts_with(b"%PDF") || ext == "pdf" {
        let pdf = crate::pdf::pdf_text(&bytes);
        let text = pdf.lines.join("\n");
        if text.trim().is_empty() {
            return Err("Ce PDF est une image sans couche texte. Enregistrez la page en PNG/JPG pour utiliser l'OCR local Windows, ou déposez un fichier .ocr.txt à côté du PDF.".into());
        }
        return Ok(OcrExtract {
            text,
            source: format!("PDF — couche texte ({} page(s))", pdf.pages),
            note: pdf.note,
        });
    }
    if matches!(ext.as_str(), "png" | "jpg" | "jpeg" | "bmp" | "tif" | "tiff" | "webp") {
        match windows_ocr(path) {
            Ok(text) if !text.trim().is_empty() => {
                return Ok(OcrExtract {
                    text,
                    source: "OCR local Windows (aucun envoi réseau)".into(),
                    note: "Lu par le moteur OCR du système. Relisez les montants avant validation.".into(),
                })
            }
            Ok(_) => return Err("L'OCR Windows n'a reconnu aucun texte sur cette image. Vérifiez la netteté ou saisissez les valeurs à la main.".into()),
            Err(e) => return Err(e),
        }
    }
    if matches!(ext.as_str(), "txt" | "text" | "csv" | "md") {
        return Ok(OcrExtract {
            text: decode_text(&bytes),
            source: "fichier texte".into(),
            note: "Aucun OCR nécessaire : le texte est déjà lisible.".into(),
        });
    }
    let text = decode_text(&bytes);
    if text.chars().filter(|c| c.is_alphanumeric()).count() > 20 {
        return Ok(OcrExtract {
            text,
            source: "texte brut".into(),
            note: "Lu comme texte brut.".into(),
        });
    }
    Err("Format non pris en charge. Utilisez un PDF, une image (PNG/JPG) ou un fichier texte.".into())
}

fn sidecar_path(path: &Path) -> Option<std::path::PathBuf> {
    let mut p = path.to_path_buf();
    let name = format!(
        "{}.ocr.txt",
        p.file_stem().map(|s| s.to_string_lossy().to_string()).unwrap_or_default()
    );
    p.set_file_name(name);
    if p.file_exists() {
        Some(p)
    } else {
        None
    }
}

#[cfg(target_os = "windows")]
fn windows_ocr(path: &Path) -> Result<String, String> {
    use std::process::Command;
    let stamp = format!("{}-{}", std::process::id(), now_secs());
    let script_path = std::env::temp_dir().join(format!("comptaplus-ocr-{stamp}.ps1"));
    let script = r#"param([string]$Path)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
  $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
})[0]
function Await($WinRtTask, $ResultType) {
  $asTask = $asTaskGeneric.MakeGenericMethod($ResultType)
  $netTask = $asTask.Invoke($null, @($WinRtTask))
  $netTask.Wait(-1) | Out-Null
  $netTask.Result
}
[Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime] | Out-Null
[Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics.Imaging, ContentType = WindowsRuntime] | Out-Null
[Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime] | Out-Null
$file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($Path)) ([Windows.Storage.StorageFile])
$stream = Await ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
$decoder = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
$bitmap = Await ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if ($null -eq $engine) { throw 'Aucun moteur OCR Windows installé pour cette langue.' }
$result = Await ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
$result.Text
"#;
    crate::platform_fs::write(&script_path, script).map_err(|e| format!("OCR local indisponible : {e}"))?;
    let out = Command::new("powershell")
        .args([
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            &script_path.to_string_lossy(),
            &path.to_string_lossy(),
        ])
        .output();
    let _ = crate::platform_fs::remove_file(&script_path);
    let out = out.map_err(|e| format!("Le moteur OCR local Windows n'a pas pu être lancé : {e}"))?;
    if !out.status.success() {
        let err = String::from_utf8_lossy(&out.stderr);
        return Err(format!(
            "OCR local Windows indisponible : {}",
            err.lines().last().unwrap_or("erreur inconnue").trim()
        ));
    }
    Ok(String::from_utf8_lossy(&out.stdout).trim().to_string())
}

#[cfg(not(target_os = "windows"))]
fn windows_ocr(_path: &Path) -> Result<String, String> {
    Err("L'OCR d'image intégré utilise le moteur Windows. Sur ce poste, joignez un PDF texte ou un fichier .ocr.txt à côté de l'image.".into())
}

// ---------------------------------------------------------------- analysis

pub fn analyze(text: &str, d: &Dossier) -> OcrInvoice {
    let lines: Vec<String> = text
        .lines()
        .map(|l| l.trim().to_string())
        .filter(|l| !l.is_empty())
        .collect();
    let normalized = normalize(text);
    let mut out = OcrInvoice::default();
    let (tiers_id, tiers_nom, score, why) = match_supplier(&normalized, d);
    out.tiers_id = tiers_id;
    out.fournisseur = tiers_nom.clone();
    if let Some(t) = d.tiers_by_id(&out.tiers_id) {
        out.compte_charge = t.compte_charge.clone();
        out.taux_bp = t.tva_rate;
    }
    if score > 0 {
        out.indices.push(why);
    }
    out.numero = detect_number(&lines, &normalized);
    if !out.numero.is_empty() {
        out.indices.push(format!("Numéro de facture : {}", out.numero));
    }
    out.date = find_date(&lines, &["date facture", "date d'emission", "date emission", "date"]);
    if let Some(x) = out.date {
        out.indices.push(format!("Date : {}", x.fr()));
    }
    out.echeance = find_date(&lines, &["echeance", "echeance", "date limite", "a payer avant", "due"]);
    if let Some(x) = out.echeance {
        out.indices.push(format!("Échéance : {}", x.fr()));
    }

    let total_ttc = find_amount(
        &lines,
        &[
            "total ttc",
            "net a payer",
            "net à payer",
            "montant total",
            "total facture",
            "total general",
            "total général",
            "a payer",
            "à payer",
        ],
    );
    let total_ht = find_amount(&lines, &["total ht", "base ht", "sous total", "sous-total", "montant ht"]);
    let tva = find_amount(&lines, &["tva", "t.v.a"]);
    out.total_ttc = total_ttc.unwrap_or(0);
    out.total_ht = total_ht.unwrap_or(0);
    out.tva = tva.unwrap_or(0);
    out.taux_bp = detect_rate(&normalized).or(if out.taux_bp > 0 { Some(out.taux_bp) } else { None }).unwrap_or(0);

    if out.total_ttc == 0 && out.total_ht > 0 {
        out.total_ttc = out.total_ht + out.tva;
    }
    if out.total_ttc > 0 && out.tva == 0 && out.taux_bp > 0 {
        out.tva = tax_from_ttc(out.total_ttc, out.taux_bp);
    }
    if out.total_ttc > 0 && out.total_ht == 0 {
        out.total_ht = (out.total_ttc - out.tva).max(0);
    }
    if out.total_ht > 0 && out.tva == 0 && out.taux_bp > 0 {
        out.tva = tax_of(out.total_ht, out.taux_bp);
        out.total_ttc = out.total_ht + out.tva;
    }
    if out.total_ttc > 0 && out.total_ht > 0 && out.tva == 0 {
        out.tva = (out.total_ttc - out.total_ht).max(0);
    }
    if out.taux_bp == 0 && out.total_ht > 0 && out.tva > 0 {
        out.taux_bp = ((out.tva as f64 / out.total_ht as f64) * 10000.0).round() as i64;
        out.taux_bp = nearest_rate(out.taux_bp);
    }
    if out.total_ttc == 0 && out.total_ht == 0 {
        out.total_ttc = lines
            .iter()
            .filter(|l| !is_total_line(l))
            .filter_map(|l| line_amount(l))
            .max()
            .unwrap_or(0);
        if out.total_ttc > 0 && out.taux_bp > 0 {
            out.tva = tax_from_ttc(out.total_ttc, out.taux_bp);
            out.total_ht = (out.total_ttc - out.tva).max(0);
        } else {
            out.total_ht = out.total_ttc;
        }
    }
    if out.total_ttc > 0 {
        out.indices.push(format!("Total TTC proposé : {}", fmt_money(out.total_ttc)));
    }
    if out.total_ht > 0 {
        out.indices.push(format!("Base HT : {}", fmt_money(out.total_ht)));
    }
    if out.tva > 0 {
        out.indices.push(format!("TVA : {} à {} %", fmt_money(out.tva), out.taux_bp as f64 / 100.0));
    }

    if out.compte_charge.is_empty() || d.compte(&out.compte_charge).is_none() {
        out.compte_charge = default_charge_account(&normalized, d);
    }
    if !out.compte_charge.is_empty() {
        out.indices.push(format!(
            "Compte de charge proposé : {} — {}",
            out.compte_charge,
            d.compte(&out.compte_charge).map(|c| c.libelle.clone()).unwrap_or_default()
        ));
    }
    if out.fournisseur.is_empty() {
        out.fournisseur = guess_supplier_name(&lines);
    }
    out.libelle = if !out.numero.is_empty() && !out.fournisseur.is_empty() {
        format!("Facture {} — {}", out.numero, out.fournisseur)
    } else if !out.fournisseur.is_empty() {
        format!("Facture — {}", out.fournisseur)
    } else {
        "Facture fournisseur (OCR)".into()
    };
    out.lignes = extract_lines(&lines);
    let signals = [
        !out.tiers_id.is_empty(),
        !out.numero.is_empty(),
        out.date.is_some(),
        out.total_ttc > 0,
    ]
    .iter()
    .filter(|x| **x)
    .count();
    out.confiance = match signals {
        4 => "haute",
        2 | 3 => "moyenne",
        _ => "faible",
    }
    .into();
    out
}

fn normalize(s: &str) -> String {
    let mut out = String::new();
    for c in s.chars() {
        let low = c.to_lowercase().next().unwrap_or(c);
        let repl = match low {
            'à' | 'â' | 'ä' | 'á' | 'ã' | 'å' => 'a',
            'é' | 'è' | 'ê' | 'ë' => 'e',
            'î' | 'ï' | 'í' | 'ì' => 'i',
            'ô' | 'ö' | 'ó' | 'ò' | 'õ' => 'o',
            'ù' | 'û' | 'ü' | 'ú' => 'u',
            'ç' => 'c',
            'œ' => 'o',
            'æ' => 'a',
            'ñ' => 'n',
            c if c.is_alphanumeric() => c,
            _ => ' ',
        };
        out.push(repl);
    }
    out.split_whitespace().collect::<Vec<_>>().join(" ")
}

fn digits_only(s: &str) -> String {
    s.chars().filter(|c| c.is_ascii_digit()).collect()
}

fn match_supplier(normalized: &str, d: &Dossier) -> (String, String, i32, String) {
    let mut best: Option<(i32, &Tiers, String)> = None;
    for t in d.tiers.iter().filter(|t| t.actif) {
        let name = normalize(&t.nom);
        if name.is_empty() {
            continue;
        }
        let mut score = 0;
        let mut reason = String::new();
        let siret = digits_only(&t.siret);
        if siret.len() >= 9 && normalized.replace(' ', "").contains(&siret) {
            score += 1000;
            reason = format!("SIRET {} reconnu pour {}.", t.siret, t.nom);
        }
        if normalized.contains(&name) {
            score += 500 + name.len() as i32;
            if reason.is_empty() {
                reason = format!("Nom du tiers reconnu : {}.", t.nom);
            }
        } else {
            let words: Vec<&str> = name
                .split_whitespace()
                .filter(|w| w.len() >= 4 && !["fournisseur", "atelier", "service", "societe", "maison"].contains(w))
                .collect();
            let found = words.iter().filter(|w| normalized.split_whitespace().any(|x| x == **w)).count();
            if words.len() >= 2 && found >= 2 {
                score += 70 * found as i32;
                reason = format!("{found} mots du nom « {} » reconnus.", t.nom);
            } else if words.len() == 1 && found == 1 && words[0].len() >= 5 {
                score += 45;
                reason = format!("Mot distinctif « {} » reconnu.", words[0]);
            }
        }
        let code = normalize(&t.code);
        if code.len() >= 3 && normalized.split_whitespace().any(|w| w == code) {
            score += 60;
            if reason.is_empty() {
                reason = format!("Code tiers {} reconnu.", t.code);
            }
        }
        if t.type_tiers == "fournisseur" {
            score += 10;
        }
        if score > 0 && best.as_ref().map(|(s, _, _)| score > *s).unwrap_or(true) {
            best = Some((score, t, reason));
        }
    }
    match best {
        Some((score, t, reason)) if score >= 50 => (t.id.clone(), t.nom.clone(), score, reason),
        _ => (String::new(), String::new(), 0, String::new()),
    }
}

fn is_date_token(s: &str) -> bool {
    !dates_in(s).is_empty()
}

fn is_candidate_ref(s: &str) -> bool {
    if s.len() < 3 || s.len() > 30 || is_date_token(s) {
        return false;
    }
    let has_digit = s.chars().any(|c| c.is_ascii_digit());
    let has_alpha = s.chars().any(|c| c.is_alphabetic());
    let has_sep = s.contains('-') || s.contains('/') || s.contains('.');
    has_digit && (has_alpha || has_sep) && !s.contains('%') && !s.contains('€')
}

fn detect_number(lines: &[String], normalized: &str) -> String {
    let keywords = ["facture", "invoice", "n°", "no ", "numero", "numéro", "reference", "référence"];
    for line in lines {
        let low = normalize(line);
        if keywords.iter().any(|k| low.contains(k) || line.to_lowercase().contains(k)) {
            for token in line.split(|c: char| c.is_whitespace() || c == ',' || c == ';' || c == ':' || c == '(' || c == ')') {
                let tok = token.trim_matches(|c: char| !c.is_alphanumeric() && c != '-' && c != '/' && c != '.');
                if is_candidate_ref(tok) && !tok.to_lowercase().contains("facture") {
                    return tok.to_string();
                }
            }
        }
    }
    // Then any likely reference anywhere (e.g. FA-2025-018).
    for line in lines {
        for token in line.split_whitespace() {
            let tok = token.trim_matches(|c: char| !c.is_alphanumeric() && c != '-' && c != '/' && c != '.');
            if is_candidate_ref(tok) && !tok.starts_with("202") && !normalized.is_empty() {
                return tok.to_string();
            }
        }
    }
    String::new()
}

fn parse_date_at(chars: &[char], i: usize) -> Option<(Date, usize)> {
    let n = chars.len();
    let num = |start: usize, len: usize| -> Option<u32> {
        let mut v = String::new();
        for k in 0..len {
            let c = *chars.get(start + k)?;
            if !c.is_ascii_digit() {
                return None;
            }
            v.push(c);
        }
        v.parse().ok()
    };
    // AAAA-MM-JJ
    if i + 10 <= n {
        if let (Some(y), Some(m), Some(d)) = (num(i, 4), num(i + 5, 2), num(i + 8, 2)) {
            if chars[i + 4] == '-' && chars[i + 7] == '-' {
                if (1900..=2100).contains(&y) {
                    if let Some(date) = Date::parse(&format!("{y:04}-{m:02}-{d:02}")) {
                        return Some((date, 10));
                    }
                }
            }
        }
    }
    // JJ/MM/AAAA
    if i + 10 <= n {
        if let (Some(d), Some(m), Some(y)) = (num(i, 2), num(i + 3, 2), num(i + 6, 4)) {
            if matches!(chars[i + 2], '/' | '-' | '.') && matches!(chars[i + 5], '/' | '-' | '.') {
                if (1900..=2100).contains(&y) {
                    if let Some(date) = Date::parse(&format!("{y:04}-{m:02}-{d:02}")) {
                        return Some((date, 10));
                    }
                }
            }
        }
    }
    None
}

fn dates_in(s: &str) -> Vec<Date> {
    let chars: Vec<char> = s.chars().collect();
    let mut out = Vec::new();
    let mut i = 0;
    while i < chars.len() {
        if let Some((d, len)) = parse_date_at(&chars, i) {
            out.push(d);
            i += len;
        } else {
            i += 1;
        }
    }
    out
}

fn find_date(lines: &[String], keywords: &[&str]) -> Option<Date> {
    for line in lines {
        let low = normalize(line);
        if keywords.iter().any(|k| low.contains(&normalize(k))) {
            if let Some(d) = dates_in(line).into_iter().next() {
                return Some(d);
            }
        }
    }
    for line in lines {
        if let Some(d) = dates_in(line).into_iter().next() {
            return Some(d);
        }
    }
    None
}

fn money_candidates(line: &str) -> Vec<Cents> {
    let chars: Vec<char> = line.chars().collect();
    let mut out = Vec::new();
    let mut i = 0;
    while i < chars.len() {
        if !chars[i].is_ascii_digit() {
            i += 1;
            continue;
        }
        let start = i;
        let mut seen_sep = false;
        let mut seen_euro = false;
        while i < chars.len() {
            let c = chars[i];
            if c.is_ascii_digit() {
                i += 1;
            } else if c == ',' || c == '.' {
                seen_sep = true;
                i += 1;
            } else if c == ' ' || c == '\u{00a0}' || c == '\u{202f}' {
                // A space is kept only inside a money token, not at its end.
                if i + 1 < chars.len() && (chars[i + 1].is_ascii_digit() || chars[i + 1] == '€') {
                    i += 1;
                } else {
                    break;
                }
            } else if c == '€' {
                seen_euro = true;
                i += 1;
                break;
            } else {
                break;
            }
        }
        if !(seen_sep || seen_euro) {
            continue;
        }
        let raw: String = chars[start..i].iter().collect();
        let raw = raw.trim().trim_end_matches(',').trim_end_matches('.').to_string();
        if let Some(v) = parse_money(&raw) {
            out.push(v);
        }
    }
    out
}

fn line_amount(line: &str) -> Option<Cents> {
    money_candidates(line).into_iter().last()
}

fn is_total_line(line: &str) -> bool {
    let low = normalize(line);
    ["total", "tva", "net a payer", "net à payer", "sous total", "sous-total", "montant ht", "base ht"]
        .iter()
        .any(|k| low.contains(&normalize(k)))
}

fn find_amount(lines: &[String], keywords: &[&str]) -> Option<Cents> {
    let mut best = None;
    for line in lines {
        let low = normalize(line);
        if keywords.iter().any(|k| low.contains(&normalize(k))) {
            if let Some(v) = line_amount(line) {
                best = Some(v);
            }
        }
    }
    best
}

fn detect_rate(normalized: &str) -> Option<i64> {
    let chars: Vec<char> = normalized.chars().collect();
    for (i, c) in chars.iter().enumerate() {
        if *c != '%' {
            continue;
        }
        let mut end = i;
        while end > 0 && chars[end - 1].is_whitespace() {
            end -= 1;
        }
        let mut j = end;
        while j > 0 && (chars[j - 1].is_ascii_digit() || chars[j - 1] == ',' || chars[j - 1] == '.') {
            j -= 1;
        }
        let raw: String = chars[j..end].iter().collect();
        if raw.is_empty() {
            continue;
        }
        if let Some(v) = parse_money(&raw) {
            if (0..=3000).contains(&v) {
                return Some(nearest_rate(v));
            }
        }
    }
    None
}

fn nearest_rate(bp: i64) -> i64 {
    [0, 210, 550, 1000, 2000]
        .iter()
        .copied()
        .min_by_key(|r| (r - bp).abs())
        .unwrap_or(bp)
}

fn default_charge_account(normalized: &str, d: &Dossier) -> String {
    let candidates: [(&[&str], &str); 7] = [
        (&["marchandise", "stock"], "607"),
        (&["loyer", "location"], "613"),
        (&["entretien", "reparation"], "615"),
        (&["assurance"], "616"),
        (&["honoraire", "avocat", "expert", "conseil"], "622"),
        (&["repas", "restaurant", "deplacement", "hotel", "train"], "625"),
        (&["telephone", "internet", "telecom"], "626"),
    ];
    for (words, account) in candidates {
        if words.iter().any(|w| normalized.contains(w)) && d.compte(account).is_some() {
            return account.into();
        }
    }
    for fallback in ["606", "607", "615"] {
        if d.compte(fallback).is_some() {
            return fallback.into();
        }
    }
    d.comptes
        .iter()
        .find(|c| c.actif && c.classe == 6)
        .map(|c| c.num.clone())
        .unwrap_or_default()
}

fn extract_lines(lines: &[String]) -> Vec<OcrLine> {
    let mut out = Vec::new();
    for line in lines {
        if is_total_line(line) || dates_in(line).len() > 0 {
            continue;
        }
        if let Some(montant) = line_amount(line) {
            let low = normalize(line);
            if ["siret", "siren", "tva", "iban", "tel", "telephone", "page"].iter().any(|k| low.contains(k)) {
                continue;
            }
            let description = line
                .split(|c: char| c.is_ascii_digit() || c == '€')
                .next()
                .unwrap_or("")
                .trim()
                .trim_end_matches(|c: char| c == '-' || c == ':' || c == '.')
                .to_string();
            if description.len() >= 3 {
                out.push(OcrLine { description, montant });
            }
            if out.len() >= 10 {
                break;
            }
        }
    }
    out
}

fn guess_supplier_name(lines: &[String]) -> String {
    for (i, line) in lines.iter().enumerate() {
        let low = normalize(line);
        if low.contains("fournisseur") || low.contains("vendeur") || low.contains("emetteur") {
            if let Some(next) = lines.get(i + 1) {
                if next.len() >= 3 && next.len() <= 70 {
                    return next.clone();
                }
            }
        }
    }
    lines
        .iter()
        .find(|l| {
            l.len() >= 3
                && l.len() <= 70
                && !normalize(l).contains("facture")
                && !normalize(l).contains("date")
                && dates_in(l).is_empty()
                && !l.chars().all(|c| c.is_ascii_digit() || c == ' ' || c == '-')
        })
        .cloned()
        .unwrap_or_default()
}

// ----------------------------------------------------------------- creation

/// Construit un brouillon d'achat à partir des valeurs confirmées. Le moteur
/// contrôle ensuite l'équilibre, les comptes, la TVA et l'analytique.
pub fn create_purchase_draft(d: &mut Dossier, input: &PurchaseInput) -> Result<String, Vec<String>> {
    let mut errors = Vec::new();
    if d.compte(&input.compte).is_none() {
        errors.push(format!("Compte de charge {} inconnu du plan.", input.compte));
    }
    if d.compte("401").is_none() {
        errors.push("Compte fournisseur 401 absent du plan.".into());
    }
    if input.tiers.is_empty() {
        errors.push("Sélectionnez ou créez le fournisseur reconnu.".into());
    }
    if input.ttc <= 0 {
        errors.push("Montant TTC absent ou nul.".into());
    }
    if input.ht <= 0 {
        errors.push("Base HT absente ou nulle.".into());
    }
    if input.date < d.current_exercice().debut || input.date > d.current_exercice().fin {
        errors.push(format!(
            "Date {} hors de l'exercice {} ({} au {}).",
            input.date.fr(),
            d.exercice_courant,
            d.current_exercice().debut.fr(),
            d.current_exercice().fin.fr()
        ));
    }
    if !errors.is_empty() {
        return Err(errors);
    }
    let charge = d.compte(&input.compte).cloned().unwrap_or_default();
    if charge.analytique {
        for axe in d.axes.iter().filter(|a| a.obligatoire) {
            if axe.comptes.iter().any(|p| input.compte.starts_with(p)) {
                let total: Cents = input
                    .analytique
                    .iter()
                    .filter(|(a, _)| *a == axe.id)
                    .count() as Cents
                    * input.ht;
                if input.analytique.iter().all(|(a, _)| *a != axe.id) || total != input.ht {
                    errors.push(format!(
                        "Ventilation obligatoire « {} » à choisir avant de créer l'écriture.",
                        axe.libelle
                    ));
                }
            }
        }
    }
    if !errors.is_empty() {
        return Err(errors);
    }
    let journal = d
        .journaux
        .iter()
        .find(|j| j.actif && j.type_journal == TypeJournal::Achat)
        .map(|j| j.code.clone())
        .unwrap_or_default();
    if journal.is_empty() {
        return Err(vec!["Aucun journal d'achat actif : activez-en un dans Réglages → Journaux.".into()]);
    }
    let exo = d.exercice_courant.clone();
    let id = d.next_id("E");
    d.ecritures.push(Ecriture {
        id: id.clone(),
        journal: journal.clone(),
        exercice: exo,
        date_op: input.date,
        date_piece: input.date,
        date_compta: input.date,
        libelle: input.libelle.clone(),
        reference: input.reference.clone(),
        statut: Statut::Brouillon,
        origine: "ocr".into(),
        doc_type: DocType::Achat,
        doc_id: String::new(),
        parent: String::new(),
        source_key: if input.reference.is_empty() {
            String::new()
        } else {
            format!("ocr:{}:{}", input.tiers, input.reference)
        },
        source_rev: 1,
        note: "Proposition OCR locale — à contrôler avant validation.".into(),
        created_at: now_iso(),
        ..Default::default()
    });
    let ventilation: Vec<Ventilation> = input
        .analytique
        .iter()
        .map(|(axe, section)| Ventilation {
            axe: axe.clone(),
            section: section.clone(),
            montant: if input.ht > 0 { input.ht } else { input.ttc },
        })
        .collect();
    let mut ordre = 0;
    let lid = d.next_id("L");
    d.lignes.push(Ligne {
        id: lid,
        ecriture: id.clone(),
        ordre,
        compte: input.compte.clone(),
        tiers: input.tiers.clone(),
        libelle: input.libelle.clone(),
        debit: input.ht,
        credit: 0,
        // La TVA est portée par la ligne 44566, comme dans la saisie guidée :
        // marquer aussi la charge déductible la compterait deux fois.
        tva_kind: TvaKind::Aucune,
        tva_rate: 0,
        tva_base: 0,
        echeance: None,
        analytique: ventilation,
    });
    ordre += 1;
    if input.tva > 0 {
        let lid = d.next_id("L");
        d.lignes.push(Ligne {
            id: lid,
            ecriture: id.clone(),
            ordre,
            compte: "44566".into(),
            tiers: input.tiers.clone(),
            libelle: format!("TVA déductible — {}", input.libelle),
            debit: input.tva,
            credit: 0,
            tva_kind: TvaKind::Deductible,
            tva_rate: input.taux_bp.max(1),
            tva_base: input.ht,
            echeance: None,
            analytique: Vec::new(),
        });
        ordre += 1;
    }
    let lid = d.next_id("L");
    d.lignes.push(Ligne {
        id: lid,
        ecriture: id.clone(),
        ordre,
        compte: "401".into(),
        tiers: input.tiers.clone(),
        libelle: input.libelle.clone(),
        debit: 0,
        credit: input.ttc,
        tva_kind: TvaKind::Aucune,
        tva_rate: 0,
        tva_base: 0,
        echeance: input.echeance,
        analytique: Vec::new(),
    });
    // Apprentissage : la prochaine facture de ce fournisseur proposera le même
    // compte et le même taux, sans ressaisie.
    let learned = d
        .tiers
        .iter_mut()
        .find(|t| t.id == input.tiers)
        .map(|t| {
            t.compte_charge = input.compte.clone();
            t.tva_rate = input.taux_bp;
            t.nom.clone()
        });
    d.audit(
        "saisie_ocr",
        &id,
        &format!(
            "Proposition OCR pour {} · compte {} · {} TTC · TVA {}.",
            learned.unwrap_or_else(|| "tiers".into()),
            input.compte,
            fmt_money(input.ttc),
            fmt_money(input.tva)
        ),
    );
    Ok(id)
}

/// Une facture fournisseur fictive, générée localement, pour essayer l'OCR
/// sans dépendre d'un fichier externe.
pub fn sample_invoice_pdf(d: &Dossier) -> Vec<u8> {
    let supplier = d
        .tiers
        .iter()
        .find(|t| t.type_tiers == "fournisseur" && t.actif)
        .map(|t| t.nom.clone())
        .unwrap_or_else(|| "Fournisseur Démo".into());
    let tva = if d.regime_tva.assujetti() {
        vec![
            ("Fournitures et petit matériel".into(), "1".into(), "450,00 €".into(), "20 %".into(), "450,00 €".into()),
        ]
    } else {
        vec![
            ("Fournitures et petit matériel".into(), "1".into(), "450,00 €".into(), "0 %".into(), "450,00 €".into()),
        ]
    };
    let (ht, tax, ttc) = if d.regime_tva.assujetti() {
        ("450,00 €", "90,00 €", "540,00 €")
    } else {
        ("450,00 €", "0,00 €", "450,00 €")
    };
    crate::pdf::invoice_pdf(&crate::pdf::InvoiceData {
        title: "FACTURE".into(),
        number: "FA-2025-018".into(),
        date: "12/03/2025".into(),
        due: "11/04/2025".into(),
        seller: supplier,
        seller_details: vec!["12 rue de l'Industrie, 69007 Lyon".into(), "SIRET 812 345 678 00021".into()],
        buyer: d.nom.clone(),
        buyer_details: vec![d.ville.clone()],
        lines: tva,
        total_ht: ht.into(),
        total_tva: tax.into(),
        total_ttc: ttc.into(),
        vat_detail: "TVA 20 % — document fictif de démonstration.".into(),
        note: "Facture fournisseur fictive, générée pour la démonstration OCR locale.".into(),
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::demo;

    #[test]
    fn recognizes_a_french_supplier_invoice() {
        let mut d = Dossier::default();
        d.id = "ocr".into();
        d.exercice_courant = "2025".into();
        d.exercices.push(Exercice {
            label: "2025".into(),
            debut: Date::new(2025, 1, 1),
            fin: Date::new(2025, 12, 31),
            statut: "ouvert".into(),
        });
        demo::plan_comptable(&mut d);
        demo::journaux_standard(&mut d);
        d.tiers.push(Tiers {
            id: "T1".into(),
            code: "FOU001".into(),
            nom: "Matériel Électro Pro".into(),
            type_tiers: "fournisseur".into(),
            compte: "401".into(),
            email: String::new(),
            actif: true,
            siret: "81234567800021".into(),
            compte_charge: "606".into(),
            tva_rate: 2000,
        });
        let text = "FACTURE N° FA-2025-018\nMatériel Électro Pro\nSIRET 812 345 678 00021\nDate 12/03/2025\nÉchéance 11/04/2025\nFournitures et petit matériel 450,00 €\nTotal HT 450,00 €\nTVA 20 % 90,00 €\nTotal TTC 540,00 €\n";
        let inv = analyze(text, &d);
        assert_eq!(inv.tiers_id, "T1");
        assert_eq!(inv.numero, "FA-2025-018");
        assert_eq!(inv.date, Some(Date::new(2025, 3, 12)));
        assert_eq!(inv.total_ht, eur("450,00"));
        assert_eq!(inv.tva, eur("90,00"));
        assert_eq!(inv.total_ttc, eur("540,00"));
        assert_eq!(inv.taux_bp, 2000);
        assert_eq!(inv.compte_charge, "606");
        assert_eq!(inv.confiance, "haute");
    }

    #[test]
    fn detects_a_rate_written_with_a_space_before_the_percent_sign() {
        let d = Dossier::default();
        let text = "FACTURE F-1\nDate 01/02/2025\nTotal HT 100,00 €\nTVA 20 % 20,00 €\nTotal TTC 120,00 €\n";
        let inv = analyze(text, &d);
        assert_eq!(inv.taux_bp, 2000);
        assert_eq!(inv.total_ht, eur("100,00"));
        assert_eq!(inv.tva, eur("20,00"));
        assert_eq!(inv.total_ttc, eur("120,00"));
    }

    fn eur(s: &str) -> Cents {
        parse_money(s).unwrap()
    }
}
