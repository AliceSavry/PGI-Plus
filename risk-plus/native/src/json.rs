//! A small, dependency-free JSON reader/writer.
//! Used for the workbook data files and the local workspace, because this
//! build must work offline (no crates fetched beyond the cached GUI stack).

use std::fmt::Write as _;

#[derive(Clone, Debug, PartialEq)]
pub enum J {
    Null,
    Bool(bool),
    Num(f64),
    Str(String),
    Arr(Vec<J>),
    Obj(Vec<(String, J)>),
}

static NULL: J = J::Null;

pub trait IntoNum {
    fn into_num(self) -> f64;
}
impl IntoNum for i64 {
    fn into_num(self) -> f64 {
        self as f64
    }
}
impl IntoNum for i32 {
    fn into_num(self) -> f64 {
        self as f64
    }
}
impl IntoNum for usize {
    fn into_num(self) -> f64 {
        self as f64
    }
}
impl IntoNum for u32 {
    fn into_num(self) -> f64 {
        self as f64
    }
}
impl IntoNum for f64 {
    fn into_num(self) -> f64 {
        self
    }
}
impl IntoNum for f32 {
    fn into_num(self) -> f64 {
        self as f64
    }
}

impl J {
    pub fn str<S: Into<String>>(s: S) -> J {
        J::Str(s.into())
    }
    pub fn num<N: IntoNum>(n: N) -> J {
        J::Num(n.into_num())
    }
    pub fn get(&self, key: &str) -> &J {
        match self {
            J::Obj(rows) => rows
                .iter()
                .find(|(k, _)| k == key)
                .map(|(_, v)| v)
                .unwrap_or(&NULL),
            _ => &NULL,
        }
    }
    pub fn has(&self, key: &str) -> bool {
        matches!(self, J::Obj(rows) if rows.iter().any(|(k, _)| k == key))
    }
    pub fn set(&mut self, key: &str, value: J) {
        if let J::Obj(rows) = self {
            if let Some(slot) = rows.iter_mut().find(|(k, _)| k == key) {
                slot.1 = value;
            } else {
                rows.push((key.to_string(), value));
            }
        }
    }
    pub fn as_str(&self) -> &str {
        match self {
            J::Str(s) => s,
            _ => "",
        }
    }
    pub fn as_f64(&self) -> f64 {
        match self {
            J::Num(n) => *n,
            J::Str(s) => s.replace(',', ".").trim().parse().unwrap_or(0.0),
            _ => 0.0,
        }
    }
    pub fn as_i64(&self) -> i64 {
        self.as_f64() as i64
    }
    pub fn as_bool(&self) -> bool {
        match self {
            J::Bool(b) => *b,
            J::Num(n) => *n != 0.0,
            J::Str(s) => matches!(s.as_str(), "1" | "true" | "oui" | "Oui"),
            _ => false,
        }
    }
    pub fn as_arr(&self) -> &[J] {
        match self {
            J::Arr(a) => a,
            _ => &[],
        }
    }
    pub fn as_obj(&self) -> &[(String, J)] {
        match self {
            J::Obj(o) => o,
            _ => &[],
        }
    }
    pub fn is_null(&self) -> bool {
        matches!(self, J::Null)
    }
    // Convenience readers with defaults.
    pub fn s(&self, key: &str) -> String {
        self.get(key).as_str().to_string()
    }
    pub fn s_or(&self, key: &str, default: &str) -> String {
        let v = self.get(key);
        if v.is_null() {
            default.to_string()
        } else {
            v.as_str().to_string()
        }
    }
    pub fn i(&self, key: &str) -> i64 {
        self.get(key).as_i64()
    }
    pub fn i_or(&self, key: &str, default: i64) -> i64 {
        let v = self.get(key);
        if v.is_null() {
            default
        } else {
            v.as_i64()
        }
    }
    pub fn f(&self, key: &str) -> f64 {
        self.get(key).as_f64()
    }
    pub fn b_or(&self, key: &str, default: bool) -> bool {
        let v = self.get(key);
        if v.is_null() {
            default
        } else {
            v.as_bool()
        }
    }
    pub fn arr(&self, key: &str) -> &[J] {
        self.get(key).as_arr()
    }
}

// ----------------------------------------------------------------- parsing

pub fn parse(text: &str) -> Result<J, String> {
    let bytes = text.as_bytes();
    let mut p = Parser { b: bytes, i: 0, depth: 0 };
    if bytes.starts_with(&[0xEF, 0xBB, 0xBF]) {
        p.i = 3;
    }
    p.ws();
    let v = p.value()?;
    p.ws();
    if p.i < p.b.len() {
        // A trailing `;` or comment is tolerated for generated JS data files.
        let rest = std::str::from_utf8(&p.b[p.i..]).unwrap_or("");
        if !rest.trim().is_empty() && !rest.trim_start().starts_with(';') {
            return Err(format!("JSON: unexpected trailing content at {}", p.i));
        }
    }
    Ok(v)
}

struct Parser<'a> {
    b: &'a [u8],
    i: usize,
    depth: usize,
}

impl<'a> Parser<'a> {
    fn ws(&mut self) {
        while self.i < self.b.len() && matches!(self.b[self.i], b' ' | b'\t' | b'\r' | b'\n') {
            self.i += 1;
        }
    }
    fn peek(&self) -> u8 {
        if self.i < self.b.len() {
            self.b[self.i]
        } else {
            0
        }
    }
    fn value(&mut self) -> Result<J, String> {
        self.ws();
        match self.peek() {
            byte @ (b'{' | b'[') => {
                if self.depth >= 128 { return Err("JSON: document trop imbriqué".into()); }
                self.depth += 1;
                let result = if byte == b'{' { self.object() } else { self.array() };
                self.depth -= 1;
                result
            }
            b'"' => Ok(J::Str(self.string()?)),
            b't' => {
                self.literal("true")?;
                Ok(J::Bool(true))
            }
            b'f' => {
                self.literal("false")?;
                Ok(J::Bool(false))
            }
            b'n' => {
                self.literal("null")?;
                Ok(J::Null)
            }
            b'-' | b'0'..=b'9' => self.number(),
            other => Err(format!(
                "JSON: unexpected byte {:?} at {}",
                other as char, self.i
            )),
        }
    }
    fn literal(&mut self, text: &str) -> Result<(), String> {
        if self.b[self.i..].starts_with(text.as_bytes()) {
            self.i += text.len();
            Ok(())
        } else {
            Err(format!("JSON: expected {text} at {}", self.i))
        }
    }
    fn object(&mut self) -> Result<J, String> {
        self.i += 1;
        let mut rows = Vec::new();
        self.ws();
        if self.peek() == b'}' {
            self.i += 1;
            return Ok(J::Obj(rows));
        }
        loop {
            self.ws();
            if self.peek() != b'"' {
                return Err(format!("JSON: expected key at {}", self.i));
            }
            let key = self.string()?;
            self.ws();
            if self.peek() != b':' {
                return Err(format!("JSON: expected ':' at {}", self.i));
            }
            self.i += 1;
            let value = self.value()?;
            rows.push((key, value));
            self.ws();
            match self.peek() {
                b',' => {
                    self.i += 1;
                }
                b'}' => {
                    self.i += 1;
                    break;
                }
                _ => return Err(format!("JSON: expected ',' or '}}' at {}", self.i)),
            }
        }
        Ok(J::Obj(rows))
    }
    fn array(&mut self) -> Result<J, String> {
        self.i += 1;
        let mut rows = Vec::new();
        self.ws();
        if self.peek() == b']' {
            self.i += 1;
            return Ok(J::Arr(rows));
        }
        loop {
            let value = self.value()?;
            rows.push(value);
            self.ws();
            match self.peek() {
                b',' => {
                    self.i += 1;
                }
                b']' => {
                    self.i += 1;
                    break;
                }
                _ => return Err(format!("JSON: expected ',' or ']' at {}", self.i)),
            }
        }
        Ok(J::Arr(rows))
    }
    fn string(&mut self) -> Result<String, String> {
        self.i += 1;
        let mut out = String::new();
        while self.i < self.b.len() {
            let c = self.b[self.i];
            if c == b'"' {
                self.i += 1;
                return Ok(out);
            }
            if c == b'\\' {
                self.i += 1;
                if self.i >= self.b.len() {
                    break;
                }
                let esc = self.b[self.i];
                self.i += 1;
                match esc {
                    b'"' => out.push('"'),
                    b'\\' => out.push('\\'),
                    b'/' => out.push('/'),
                    b'b' => out.push('\u{8}'),
                    b'f' => out.push('\u{c}'),
                    b'n' => out.push('\n'),
                    b'r' => out.push('\r'),
                    b't' => out.push('\t'),
                    b'u' => {
                        let hi = self.hex4()?;
                        let mut code = hi as u32;
                        if (0xD800..0xDC00).contains(&hi) {
                            if self.b[self.i..].starts_with(b"\\u") {
                                self.i += 2;
                                let lo = self.hex4()?;
                                code = 0x10000
                                    + (((hi as u32) - 0xD800) << 10)
                                    + ((lo as u32) - 0xDC00);
                            }
                        }
                        out.push(char::from_u32(code).unwrap_or('\u{FFFD}'));
                    }
                    other => out.push(other as char),
                }
                continue;
            }
            // Decode one UTF-8 scalar.
            let start = self.i;
            let len = utf8_len(c);
            self.i = (self.i + len).min(self.b.len());
            if let Ok(s) = std::str::from_utf8(&self.b[start..self.i]) {
                out.push_str(s);
            } else {
                out.push('\u{FFFD}');
            }
        }
        Err("JSON: unterminated string".to_string())
    }
    fn hex4(&mut self) -> Result<u16, String> {
        if self.i + 4 > self.b.len() {
            return Err("JSON: short \\u escape".to_string());
        }
        let s = std::str::from_utf8(&self.b[self.i..self.i + 4]).unwrap_or("0000");
        self.i += 4;
        u16::from_str_radix(s, 16).map_err(|_| "JSON: bad \\u escape".to_string())
    }
    fn number(&mut self) -> Result<J, String> {
        let start = self.i;
        if self.peek() == b'-' {
            self.i += 1;
        }
        while matches!(self.peek(), b'0'..=b'9') {
            self.i += 1;
        }
        if self.peek() == b'.' {
            self.i += 1;
            while matches!(self.peek(), b'0'..=b'9') {
                self.i += 1;
            }
        }
        if matches!(self.peek(), b'e' | b'E') {
            self.i += 1;
            if matches!(self.peek(), b'+' | b'-') {
                self.i += 1;
            }
            while matches!(self.peek(), b'0'..=b'9') {
                self.i += 1;
            }
        }
        let text = std::str::from_utf8(&self.b[start..self.i]).map_err(|e| e.to_string())?;
        text.parse::<f64>()
            .map(J::Num)
            .map_err(|_| format!("JSON: bad number {text:?}"))
    }
}

fn utf8_len(b: u8) -> usize {
    if b < 0x80 {
        1
    } else if b >> 5 == 0b110 {
        2
    } else if b >> 4 == 0b1110 {
        3
    } else if b >> 3 == 0b11110 {
        4
    } else {
        1
    }
}

// ----------------------------------------------------------------- writing

pub fn write(value: &J, pretty: bool) -> String {
    let mut out = String::new();
    write_value(value, pretty, 0, &mut out);
    out
}

fn write_value(v: &J, pretty: bool, depth: usize, out: &mut String) {
    match v {
        J::Null => out.push_str("null"),
        J::Bool(b) => out.push_str(if *b { "true" } else { "false" }),
        J::Num(n) => {
            if n.is_finite() {
                if (*n - n.round()).abs() < 1e-9 {
                    let _ = write!(out, "{}", *n as i64);
                } else {
                    let _ = write!(out, "{n}");
                }
            } else {
                out.push('0');
            }
        }
        J::Str(s) => write_string(s, out),
        J::Arr(rows) => {
            if rows.is_empty() {
                out.push_str("[]");
                return;
            }
            out.push('[');
            for (i, row) in rows.iter().enumerate() {
                if i > 0 {
                    out.push(',');
                }
                if pretty {
                    out.push('\n');
                    indent(depth + 1, out);
                }
                write_value(row, pretty, depth + 1, out);
            }
            if pretty {
                out.push('\n');
                indent(depth, out);
            }
            out.push(']');
        }
        J::Obj(rows) => {
            if rows.is_empty() {
                out.push_str("{}");
                return;
            }
            out.push('{');
            for (i, (k, row)) in rows.iter().enumerate() {
                if i > 0 {
                    out.push(',');
                }
                if pretty {
                    out.push('\n');
                    indent(depth + 1, out);
                }
                write_string(k, out);
                out.push(':');
                if pretty {
                    out.push(' ');
                }
                write_value(row, pretty, depth + 1, out);
            }
            if pretty {
                out.push('\n');
                indent(depth, out);
            }
            out.push('}');
        }
    }
}

fn indent(depth: usize, out: &mut String) {
    for _ in 0..depth {
        out.push(' ');
    }
}

fn write_string(s: &str, out: &mut String) {
    out.push('"');
    for c in s.chars() {
        match c {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            c if (c as u32) < 0x20 => {
                let _ = write!(out, "\\u{:04x}", c as u32);
            }
            c => out.push(c),
        }
    }
    out.push('"');
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn round_trip() {
        let text = r#"{"a": [1, 2.5, "x\né"], "b": true, "c": null}"#;
        let v = parse(text).unwrap();
        assert_eq!(v.get("b").as_bool(), true);
        assert_eq!(v.get("a").as_arr()[2].as_str(), "x\né");
        let again = parse(&write(&v, true)).unwrap();
        assert_eq!(v, again);
    }
}
