//! Small, dependency-free helpers: civil dates, exact money, SHA-256, CSV, encoding.

use crate::platform_fs::VirtualPath;

use crate::platform_fs as fs;
use std::path::{Path, PathBuf};
use web_time::{SystemTime, UNIX_EPOCH};

pub type Cents = i64;

// ---------------------------------------------------------------- time / ids

pub fn now_secs() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or(0)
}

pub fn now_iso() -> String {
    let s = now_secs();
    let days = (s / 86_400) as i64;
    let secs = s % 86_400;
    let d = Date::from_days(days);
    format!(
        "{}T{:02}:{:02}:{:02}Z",
        d.iso(),
        secs / 3600,
        (secs % 3600) / 60,
        secs % 60
    )
}

pub fn stamp_for_file() -> String {
    let s = now_secs();
    let d = Date::from_days((s / 86_400) as i64);
    let t = s % 86_400;
    format!(
        "{}_{:02}{:02}{:02}",
        d.iso().replace('-', ""),
        t / 3600,
        (t % 3600) / 60,
        t % 60
    )
}

// --------------------------------------------------------------------- dates

#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord, Hash)]
pub struct Date {
    pub y: i32,
    pub m: u32,
    pub d: u32,
}

impl Default for Date {
    fn default() -> Self {
        Self { y: 2025, m: 1, d: 1 }
    }
}

impl Date {
    pub const fn new(y: i32, m: u32, d: u32) -> Self {
        Self { y, m, d }
    }

    pub fn parse(s: &str) -> Option<Self> {
        let s = s.trim();
        let norm = s.replace('/', "-");
        let parts: Vec<&str> = norm.split('-').collect();
        if parts.len() != 3 {
            return None;
        }
        let y: i32 = parts[0].parse().ok()?;
        let m: u32 = parts[1].parse().ok()?;
        let d: u32 = parts[2].parse().ok()?;
        if !(1..=12).contains(&m) || d == 0 || d > days_in_month(y, m) {
            return None;
        }
        Some(Self { y, m, d })
    }

    pub fn iso(&self) -> String {
        format!("{:04}-{:02}-{:02}", self.y, self.m, self.d)
    }

    pub fn fr(&self) -> String {
        format!("{:02}/{:02}/{:04}", self.d, self.m, self.y)
    }

    pub fn compact(&self) -> String {
        format!("{:04}{:02}{:02}", self.y, self.m, self.d)
    }

    pub fn days(&self) -> i64 {
        // Days since 1970-01-01, proleptic Gregorian.
        let y = self.y as i64;
        let m = self.m as i64;
        let d = self.d as i64;
        let a = (14 - m) / 12;
        let yy = y + 4800 - a;
        let mm = m + 12 * a - 3;
        d + (153 * mm + 2) / 5 + 365 * yy + yy / 4 - yy / 100 + yy / 400 - 32045 - 2_440_588
    }

    pub fn from_days(days: i64) -> Self {
        // Howard Hinnant's civil_from_days.
        let z = days + 719_468;
        let era = if z >= 0 { z } else { z - 146_096 } / 146_097;
        let doe = z - era * 146_097;
        let yoe = (doe - doe / 1460 + doe / 36_524 - doe / 146_096) / 365;
        let y = yoe + era * 400;
        let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
        let mp = (5 * doy + 2) / 153;
        let d = doy - (153 * mp + 2) / 5 + 1;
        let m = mp + if mp < 10 { 3 } else { -9 };
        Self {
            y: (y + if m <= 2 { 1 } else { 0 }) as i32,
            m: m as u32,
            d: d as u32,
        }
    }

    pub fn add_days(&self, n: i64) -> Self {
        Self::from_days(self.days() + n)
    }

    pub fn add_months(&self, n: i32) -> Self {
        let total = (self.y * 12 + self.m as i32 - 1) + n;
        let y = total.div_euclid(12);
        let m = total.rem_euclid(12) as u32 + 1;
        let d = self.d.min(days_in_month(y, m));
        Self { y, m, d }
    }

    pub fn first_of_month(&self) -> Self {
        Self { y: self.y, m: self.m, d: 1 }
    }

    pub fn last_of_month(&self) -> Self {
        Self { y: self.y, m: self.m, d: days_in_month(self.y, self.m) }
    }

    pub fn first_of_year(&self) -> Self {
        Self { y: self.y, m: 1, d: 1 }
    }

    pub fn last_of_year(&self) -> Self {
        Self { y: self.y, m: 12, d: 31 }
    }

    pub fn next_month_start(&self) -> Self {
        self.first_of_month().add_months(1)
    }

    pub fn weekday_fr(&self) -> &'static str {
        let w = (self.days() + 4).rem_euclid(7); // 1970-01-01 was a Thursday
        ["dimanche", "lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi"][w as usize]
    }
}

pub fn is_leap(y: i32) -> bool {
    (y % 4 == 0 && y % 100 != 0) || y % 400 == 0
}

pub fn days_in_month(y: i32, m: u32) -> u32 {
    match m {
        1 | 3 | 5 | 7 | 8 | 10 | 12 => 31,
        4 | 6 | 9 | 11 => 30,
        2 => {
            if is_leap(y) {
                29
            } else {
                28
            }
        }
        _ => 30,
    }
}

/// Period bounds for a periodicity, containing `d`.
pub fn period_bounds(d: Date, monthly: bool) -> (Date, Date) {
    if monthly {
        (d.first_of_month(), d.last_of_month())
    } else {
        let q = (d.m - 1) / 3;
        let start = Date::new(d.y, q * 3 + 1, 1);
        (start, start.add_months(3).add_days(-1))
    }
}

// --------------------------------------------------------------------- money

pub fn parse_money(s: &str) -> Option<Cents> {
    let mut t: String = s
        .chars()
        .filter(|c| !c.is_whitespace() && *c != '\u{00a0}' && *c != '\u{202f}' && *c != '€')
        .collect();
    if t.is_empty() {
        return None;
    }
    let neg = t.starts_with('-') || (t.starts_with('(') && t.ends_with(')'));
    t = t.trim_matches(|c| c == '(' || c == ')' || c == '+').to_string();
    t = t.replace('-', "");
    let comma = t.rfind(',');
    if let Some(ci) = comma {
        // French: dots are thousands, comma is decimal.
        t = t.replace('.', "");
        t = format!("{}.{}", &t[..ci], &t[ci + 1..]);
    }
    // If there are several dots, they are thousands separators.
    if t.matches('.').count() > 1 {
        let last = t.rfind('.').unwrap();
        let frac = &t[last + 1..];
        if frac.len() == 2 || frac.len() == 1 {
            let int: String = t[..last].chars().filter(|c| *c != '.').collect();
            t = format!("{}.{}", int, frac);
        } else {
            t = t.replace('.', "");
        }
    }
    let v: f64 = t.parse().ok()?;
    let cents = (v * 100.0).round() as i64;
    Some(if neg { -cents } else { cents })
}

pub fn fmt_money(c: Cents) -> String {
    let neg = c < 0;
    let a = c.unsigned_abs();
    let units = a / 100;
    let cents = a % 100;
    let s = group_digits(units);
    // Always two decimals: 120,05 € must never read as 120,5 €.
    format!("{}{},{:02} €", if neg { "-" } else { "" }, s, cents)
}

pub fn fmt_money_plain(c: Cents) -> String {
    let neg = c < 0;
    let a = c.unsigned_abs();
    format!(
        "{}{},{:02}",
        if neg { "-" } else { "" },
        group_digits(a / 100),
        a % 100
    )
}

pub fn fmt_money_no_symbol(c: Cents) -> String {
    let neg = c < 0;
    let a = c.unsigned_abs();
    format!("{}{},{:02}", if neg { "-" } else { "" }, group_digits(a / 100), a % 100)
}

pub fn group_digits(n: u64) -> String {
    let mut groups: Vec<String> = Vec::new();
    let mut v = n;
    loop {
        groups.push(format!("{:03}", v % 1000));
        v /= 1000;
        if v == 0 {
            break;
        }
    }
    let mut out = String::new();
    for (i, g) in groups.iter().enumerate().rev() {
        if out.is_empty() {
            let trimmed = g.trim_start_matches('0');
            out.push_str(if trimmed.is_empty() { "0" } else { trimmed });
        } else {
            out.push('\u{202f}');
            out.push_str(g);
        }
        let _ = i;
    }
    out
}

/// Division with halves rounded away from zero, in whole cents.
/// EBP uses `Math.Round(value, 2, MidpointRounding.AwayFromZero)` at the end of
/// `EntryLineVatManager.CalculateVatAmount` (RVA 0x46b810, token 0x0600fe78):
/// 0.005 EUR is rounded up, not to the even cent.
pub fn div_round_away(numer: i128, denom: i128) -> Cents {
    if denom == 0 {
        return 0;
    }
    let d = denom.abs();
    let n = numer.abs();
    let q = (n + d / 2) / d;
    let signed = if (numer < 0) ^ (denom < 0) { -q } else { q };
    signed.clamp(i64::MIN as i128, i64::MAX as i128) as i64
}

/// VAT on an HT base, with EBP's subjection × redevability factor.
/// `EntryLineVatManager.CalculateVatAmount` computes
/// `base × rate / 100 × (subjection × redevability / 10000)`
/// (IL_006c..IL_009e: the two option percentages are multiplied then divided
/// by 10000; the result multiplies the tax). 100 × 100 = 100 % (factor 1).
pub fn tax_of_regulated(
    base: Cents,
    rate_bp: i64,
    subjection_pct: i64,
    redevability_pct: i64,
) -> Cents {
    if base <= 0 || rate_bp <= 0 || subjection_pct <= 0 || redevability_pct <= 0 {
        return 0;
    }
    let numer = base as i128 * rate_bp as i128 * subjection_pct as i128 * redevability_pct as i128;
    let denom = 10_000i128 * 100 * 100;
    div_round_away(numer, denom)
}

/// Round a base times a rate expressed in basis points (20% = 2000).
pub fn tax_of(base: Cents, rate_bp: i64) -> Cents {
    tax_of_regulated(base, rate_bp, 100, 100)
}

/// VAT contained in a tax-inclusive amount, EBP's balance-sheet rule.
/// `EntryLineVatManager.CalculateVatAmount` uses
/// `ttc × rate / (100 + rate + recargo)` for a 411/401 line (IL_0304..IL_0354),
/// then the subjection × redevability factor, rounded away from zero.
pub fn tax_from_ttc_regulated(
    ttc: Cents,
    rate_bp: i64,
    subjection_pct: i64,
    redevability_pct: i64,
) -> Cents {
    if ttc <= 0 || rate_bp <= 0 || subjection_pct <= 0 || redevability_pct <= 0 {
        return 0;
    }
    let numer = ttc as i128 * rate_bp as i128 * subjection_pct as i128 * redevability_pct as i128;
    let denom = (10_000i128 + rate_bp as i128) * 100 * 100;
    div_round_away(numer, denom)
}

/// VAT contained in a tax-inclusive amount (French rate, no recargo).
pub fn tax_from_ttc(ttc: Cents, rate_bp: i64) -> Cents {
    tax_from_ttc_regulated(ttc, rate_bp, 100, 100)
}

/// EBP account colour by PCG class, from
/// `PCGHelper.GetAccountColor` (RVA 0x3b2b78, token 0x0600d4b4).
pub fn account_rgb(account: &str) -> (u8, u8, u8) {
    match account.chars().next() {
        Some('1') => (250, 180, 13),
        Some('2') => (149, 83, 238),
        Some('3') => (238, 135, 43),
        Some('4') => (105, 195, 50),
        Some('5') => (95, 121, 226),
        Some('6') => (210, 150, 85),
        Some('7') => (247, 147, 247),
        Some('8') | Some('9') => (5, 190, 120),
        _ => (0, 0, 0),
    }
}

pub fn pct(numer: Cents, denom: Cents) -> f64 {
    if denom == 0 {
        0.0
    } else {
        numer as f64 * 100.0 / denom as f64
    }
}

// ------------------------------------------------------------------- SHA-256

pub fn sha256(data: &[u8]) -> [u8; 32] {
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
    let mut msg = data.to_vec();
    let bitlen = (data.len() as u64) * 8;
    msg.push(0x80);
    while msg.len() % 64 != 56 {
        msg.push(0);
    }
    msg.extend_from_slice(&bitlen.to_be_bytes());
    for chunk in msg.chunks(64) {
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
        let mut a = h;
        for i in 0..64 {
            let s1 = a[4].rotate_right(6) ^ a[4].rotate_right(11) ^ a[4].rotate_right(25);
            let ch = (a[4] & a[5]) ^ ((!a[4]) & a[6]);
            let t1 = a[7]
                .wrapping_add(s1)
                .wrapping_add(ch)
                .wrapping_add(K[i])
                .wrapping_add(w[i]);
            let s0 = a[0].rotate_right(2) ^ a[0].rotate_right(13) ^ a[0].rotate_right(22);
            let maj = (a[0] & a[1]) ^ (a[0] & a[2]) ^ (a[1] & a[2]);
            let t2 = s0.wrapping_add(maj);
            a[7] = a[6];
            a[6] = a[5];
            a[5] = a[4];
            a[4] = a[3].wrapping_add(t1);
            a[3] = a[2];
            a[2] = a[1];
            a[1] = a[0];
            a[0] = t1.wrapping_add(t2);
        }
        for i in 0..8 {
            h[i] = h[i].wrapping_add(a[i]);
        }
    }
    let mut out = [0u8; 32];
    for i in 0..8 {
        out[i * 4..i * 4 + 4].copy_from_slice(&h[i].to_be_bytes());
    }
    out
}

pub fn hex(bytes: &[u8]) -> String {
    bytes.iter().map(|b| format!("{:02x}", b)).collect()
}

pub fn sha256_hex(data: &[u8]) -> String {
    hex(&sha256(data))
}

pub fn short_hash(s: &str) -> String {
    sha256_hex(s.as_bytes())[..12].to_string()
}

// ------------------------------------------------------------- text encoding

/// Decode UTF-8, falling back to Windows-1252 for common French exports.
pub fn decode_text(bytes: &[u8]) -> String {
    if let Ok(s) = std::str::from_utf8(bytes) {
        return s.trim_start_matches('\u{feff}').to_string();
    }
    let mut out = String::with_capacity(bytes.len());
    for &b in bytes {
        match b {
            0x80 => out.push('€'),
            0x82 => out.push('‚'),
            0x83 => out.push('ƒ'),
            0x84 => out.push('„'),
            0x85 => out.push('…'),
            0x86 => out.push('†'),
            0x87 => out.push('‡'),
            0x88 => out.push('ˆ'),
            0x89 => out.push('‰'),
            0x8a => out.push('Š'),
            0x8b => out.push('‹'),
            0x8c => out.push('Œ'),
            0x8e => out.push('Ž'),
            0x91 => out.push('‘'),
            0x92 => out.push('’'),
            0x93 => out.push('“'),
            0x94 => out.push('”'),
            0x95 => out.push('•'),
            0x96 => out.push('–'),
            0x97 => out.push('—'),
            0x98 => out.push('˜'),
            0x99 => out.push('™'),
            0x9a => out.push('š'),
            0x9b => out.push('›'),
            0x9c => out.push('œ'),
            0x9e => out.push('ž'),
            0x9f => out.push('Ÿ'),
            0xa0..=0xff => out.push(b as char),
            _ => out.push('?'),
        }
    }
    out
}

// ----------------------------------------------------------------------- CSV

pub fn parse_csv(text: &str, sep: char) -> Vec<Vec<String>> {
    let mut rows = Vec::new();
    let mut row = Vec::new();
    let mut field = String::new();
    let mut quoted = false;
    let mut chars = text.chars().peekable();
    while let Some(c) = chars.next() {
        if quoted {
            if c == '"' {
                if chars.peek() == Some(&'"') {
                    chars.next();
                    field.push('"');
                } else {
                    quoted = false;
                }
            } else {
                field.push(c);
            }
        } else if c == '"' {
            quoted = true;
        } else if c == sep {
            row.push(field.trim().to_string());
            field.clear();
        } else if c == '\n' {
            row.push(field.trim().to_string());
            field.clear();
            if !(row.len() == 1 && row[0].is_empty()) {
                rows.push(std::mem::take(&mut row));
            } else {
                row.clear();
            }
        } else if c != '\r' {
            field.push(c);
        }
    }
    row.push(field.trim().to_string());
    if !(row.len() == 1 && row[0].is_empty()) {
        rows.push(row);
    }
    rows
}

pub fn csv_escape(s: &str, sep: char) -> String {
    if s.contains(sep) || s.contains('"') || s.contains('\n') {
        format!("\"{}\"", s.replace('"', "\"\""))
    } else {
        s.to_string()
    }
}

// ----------------------------------------------------------------------- misc

pub fn ensure_dir(p: &Path) -> std::io::Result<()> {
    if !p.file_exists() {
        fs::create_dir_all(p)?;
    }
    Ok(())
}

pub fn write_atomic(path: &Path, bytes: &[u8]) -> std::io::Result<()> {
    if let Some(parent) = path.parent() {
        ensure_dir(parent)?;
    }
    let tmp = path.with_extension(format!(
        "tmp{}",
        SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .map(|d| d.subsec_nanos())
            .unwrap_or(0)
    ));
    fs::write(&tmp, bytes)?;
    fs::rename(&tmp, path)?;
    Ok(())
}

pub fn copy_dir(src: &Path, dst: &Path) -> std::io::Result<()> {
    ensure_dir(dst)?;
    for entry in fs::read_dir(src)? {
        let e = entry?;
        let p = e.path();
        let target = dst.join(e.file_name());
        if p.file_is_dir() {
            copy_dir(&p, &target)?;
        } else {
            fs::copy(&p, &target)?;
        }
    }
    Ok(())
}

pub fn read_dir_sorted(p: &Path) -> Vec<PathBuf> {
    let mut v: Vec<PathBuf> = fs::read_dir(p)
        .map(|r| r.filter_map(|e| e.ok().map(|e| e.path())).collect())
        .unwrap_or_default();
    v.sort();
    v
}

pub fn slugify(s: &str) -> String {
    let mut out = String::new();
    for c in s.chars() {
        let c = match c {
            'à' | 'â' | 'ä' | 'á' | 'ã' | 'å' => 'a',
            'ç' => 'c',
            'é' | 'è' | 'ê' | 'ë' => 'e',
            'î' | 'ï' | 'í' | 'ì' => 'i',
            'ô' | 'ö' | 'ó' | 'ò' | 'õ' => 'o',
            'ù' | 'û' | 'ü' | 'ú' => 'u',
            'ÿ' | 'ý' => 'y',
            'ñ' => 'n',
            'œ' => 'o',
            'æ' => 'a',
            c => c,
        };
        if c.is_ascii_alphanumeric() {
            out.push(c.to_ascii_lowercase());
        } else if c == ' ' || c == '-' || c == '_' {
            if !out.ends_with('-') && !out.is_empty() {
                out.push('-');
            }
        }
    }
    let trimmed = out.trim_matches('-').to_string();
    if trimmed.is_empty() {
        "dossier".into()
    } else {
        trimmed
    }
}

pub fn human_size(n: u64) -> String {
    if n < 1024 {
        format!("{} o", n)
    } else if n < 1024 * 1024 {
        format!("{:.1} Ko", n as f64 / 1024.0)
    } else {
        format!("{:.1} Mo", n as f64 / (1024.0 * 1024.0))
    }
}

/// Parse a percentage like "20" or "20,0" into basis points.
pub fn parse_rate(s: &str) -> Option<i64> {
    let t = s.replace('%', "").replace(',', ".");
    let v: f64 = t.trim().parse().ok()?;
    Some((v * 100.0).round() as i64)
}

pub fn fmt_rate(rate_bp: i64) -> String {
    if rate_bp % 100 == 0 {
        format!("{} %", rate_bp / 100)
    } else {
        format!("{},{:02} %", rate_bp / 100, rate_bp % 100)
    }
}

pub fn escape_field(s: &str) -> String {
    s.replace('%', "%25")
        .replace('\t', "%09")
        .replace('\n', "%0A")
        .replace('\r', "%0D")
        .replace('|', "%7C")
}

pub fn unescape_field(s: &str) -> String {
    let bytes = s.as_bytes();
    let mut out: Vec<u8> = Vec::with_capacity(bytes.len());
    let mut i = 0;
    while i < bytes.len() {
        if bytes[i] == b'%' && i + 2 < bytes.len() {
            if let Ok(v) = u8::from_str_radix(&s[i + 1..i + 3], 16) {
                out.push(v);
                i += 3;
                continue;
            }
        }
        out.push(bytes[i]);
        i += 1;
    }
    String::from_utf8_lossy(&out).into_owned()
}

pub fn join_list(items: &[String]) -> String {
    items
        .iter()
        .map(|s| escape_field(s))
        .collect::<Vec<_>>()
        .join("|")
}

pub fn split_list(s: &str) -> Vec<String> {
    if s.is_empty() {
        Vec::new()
    } else {
        s.split('|').map(unescape_field).collect()
    }
}

/// Largest-remainder allocation of `total` across weights, in cents.
pub fn allocate(total: Cents, weights: &[i64]) -> Vec<Cents> {
    let sum: i64 = weights.iter().sum();
    if sum <= 0 || weights.is_empty() {
        return vec![0; weights.len()];
    }
    let mut out = Vec::with_capacity(weights.len());
    let mut assigned = 0;
    let sign = if total < 0 { -1 } else { 1 };
    let abs = total.abs();
    for w in weights {
        let part = abs.saturating_mul(*w) / sum;
        out.push(part);
        assigned += part;
    }
    let mut rem = abs - assigned;
    let mut fracs: Vec<(usize, i64)> = weights
        .iter()
        .enumerate()
        .map(|(i, w)| (i, (abs.saturating_mul(*w)) % sum))
        .collect();
    fracs.sort_by(|a, b| b.1.cmp(&a.1));
    let mut k = 0;
    while rem > 0 && !fracs.is_empty() {
        out[fracs[k % fracs.len()].0] += 1;
        rem -= 1;
        k += 1;
    }
    out.iter().map(|v| v * sign).collect()
}
