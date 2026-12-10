//! GridCraft: a real cell grid with an A1 formula engine.
//!
//! The behaviour follows the ArtCraft GridCraft app (ribbon, Name Box, formula
//! bar, sheet tabs, A1 references, ranges and the usual worksheet functions):
//! <https://github.com/storytold/gridcraft>. The engine is written from the
//! public documentation and observation; it is a clean-room subset, not a copy
//! of the repository.

use std::collections::{BTreeMap, HashMap, HashSet};

use crate::model::{new_id, now_ms};

pub const DEFAULT_COL_WIDTH: f32 = 104.0;
pub const DEFAULT_ROW_HEIGHT: f32 = 24.0;
pub const ROW_COUNT: u16 = 80;
pub const COL_COUNT: u16 = 26;

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Align {
    Left,
    Center,
    Right,
}

impl Align {
    pub fn key(self) -> &'static str {
        match self {
            Align::Left => "left",
            Align::Center => "center",
            Align::Right => "right",
        }
    }
    pub fn from_key(s: &str) -> Align {
        match s {
            "center" => Align::Center,
            "right" => Align::Right,
            _ => Align::Left,
        }
    }
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum NumFormat {
    General,
    Currency,
    Percent,
    Integer,
    Decimal2,
}

impl Default for NumFormat {
    fn default() -> Self {
        NumFormat::General
    }
}

impl NumFormat {
    pub fn key(self) -> &'static str {
        match self {
            NumFormat::General => "general",
            NumFormat::Currency => "currency",
            NumFormat::Percent => "percent",
            NumFormat::Integer => "integer",
            NumFormat::Decimal2 => "decimal2",
        }
    }
    pub fn from_key(s: &str) -> NumFormat {
        match s {
            "currency" => NumFormat::Currency,
            "percent" => NumFormat::Percent,
            "integer" => NumFormat::Integer,
            "decimal2" => NumFormat::Decimal2,
            _ => NumFormat::General,
        }
    }
    pub fn label(self) -> &'static str {
        match self {
            NumFormat::General => "Standard",
            NumFormat::Currency => "Comptabilité €",
            NumFormat::Percent => "Pourcentage",
            NumFormat::Integer => "Nombre entier",
            NumFormat::Decimal2 => "Deux décimales",
        }
    }
}

/// Pastel cell fills. They echo the Gestion Plus / liquid-glass palette rather
/// than GridCraft's own colours, as the person asked for a pastel restyle.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Fill {
    None,
    Header,
    Accent,
    Soft,
    Good,
    Warn,
    Rose,
    Lilac,
}

impl Default for Fill {
    fn default() -> Self {
        Fill::None
    }
}

impl Fill {
    pub fn key(self) -> &'static str {
        match self {
            Fill::None => "none",
            Fill::Header => "header",
            Fill::Accent => "accent",
            Fill::Soft => "soft",
            Fill::Good => "good",
            Fill::Warn => "warn",
            Fill::Rose => "rose",
            Fill::Lilac => "lilac",
        }
    }
    pub fn from_key(s: &str) -> Fill {
        match s {
            "header" => Fill::Header,
            "accent" => Fill::Accent,
            "soft" => Fill::Soft,
            "good" => Fill::Good,
            "warn" => Fill::Warn,
            "rose" => Fill::Rose,
            "lilac" => Fill::Lilac,
            _ => Fill::None,
        }
    }
}

#[derive(Clone, Debug, Default)]
pub struct CellStyle {
    pub bold: bool,
    pub italic: bool,
    pub underline: bool,
    pub align: Option<Align>,
    pub format: NumFormat,
    pub fill: Fill,
    /// 0 = normal, 1 = large, 2 = title.
    pub size: u8,
    /// 0 = ink, 1 = muted, 2 = accent, 3 = red, 4 = green.
    pub ink: u8,
}

impl CellStyle {
    pub fn bold() -> CellStyle {
        CellStyle { bold: true, ..CellStyle::default() }
    }
    pub fn header() -> CellStyle {
        CellStyle { bold: true, fill: Fill::Header, ink: 1, ..CellStyle::default() }
    }
    pub fn title() -> CellStyle {
        CellStyle { bold: true, size: 2, ink: 2, ..CellStyle::default() }
    }
    pub fn total() -> CellStyle {
        CellStyle { bold: true, fill: Fill::Soft, format: NumFormat::Currency, ..CellStyle::default() }
    }
}

#[derive(Clone, Debug)]
pub struct GridCell {
    pub raw: String,
    pub style: CellStyle,
}

impl Default for GridCell {
    fn default() -> Self {
        GridCell { raw: String::new(), style: CellStyle::default() }
    }
}

#[derive(Clone, Debug)]
pub struct GridSheet {
    pub id: String,
    pub name: String,
    pub cells: BTreeMap<(u16, u16), GridCell>,
    /// Extra width per column, in pixels (default + delta).
    pub widths: HashMap<u16, f32>,
    pub frozen_rows: u16,
    pub tab_color: u8,
}

impl GridSheet {
    pub fn new(name: &str) -> GridSheet {
        GridSheet {
            id: new_id("gsh"),
            name: name.into(),
            cells: BTreeMap::new(),
            widths: HashMap::new(),
            frozen_rows: 0,
            tab_color: 0,
        }
    }
    pub fn cell(&self, r: u16, c: u16) -> Option<&GridCell> {
        self.cells.get(&(r, c))
    }
    pub fn raw(&self, r: u16, c: u16) -> String {
        self.cells.get(&(r, c)).map(|c| c.raw.clone()).unwrap_or_default()
    }
    pub fn set(&mut self, r: u16, c: u16, raw: impl Into<String>) {
        let raw = raw.into();
        if raw.is_empty() {
            if let Some(cell) = self.cells.get_mut(&(r, c)) {
                cell.raw.clear();
            }
        } else {
            self.cells.entry((r, c)).or_default().raw = raw;
        }
    }
    pub fn set_style(&mut self, r: u16, c: u16, style: CellStyle) {
        self.cells.entry((r, c)).or_default().style = style;
    }
    pub fn style(&self, r: u16, c: u16) -> CellStyle {
        self.cells.get(&(r, c)).map(|c| c.style.clone()).unwrap_or_default()
    }
    pub fn col_width(&self, c: u16) -> f32 {
        DEFAULT_COL_WIDTH + self.widths.get(&c).copied().unwrap_or(0.0)
    }
    pub fn used_rows(&self) -> u16 {
        self.cells.keys().map(|(r, _)| *r).max().map(|r| r + 1).unwrap_or(1).max(1)
    }
    pub fn used_cols(&self) -> u16 {
        self.cells.keys().map(|(_, c)| *c).max().map(|c| c + 1).unwrap_or(1).max(1)
    }
}

#[derive(Clone, Debug)]
pub struct GridBook {
    pub id: String,
    pub title: String,
    pub sheets: Vec<GridSheet>,
    pub selected_sheet: usize,
    pub updated_at: i64,
}

impl GridBook {
    pub fn new(title: &str) -> GridBook {
        GridBook {
            id: new_id("gb"),
            title: title.into(),
            sheets: vec![GridSheet::new("Feuille 1")],
            selected_sheet: 0,
            updated_at: now_ms(),
        }
    }
    pub fn sheet(&self) -> &GridSheet {
        &self.sheets[self.selected_sheet.min(self.sheets.len().saturating_sub(1))]
    }
    pub fn sheet_mut(&mut self) -> &mut GridSheet {
        let i = self.selected_sheet.min(self.sheets.len().saturating_sub(1));
        &mut self.sheets[i]
    }
}

// ---------------------------------------------------------------- coordinates

pub fn col_name(mut c: u16) -> String {
    let mut out = String::new();
    loop {
        out.insert(0, (b'A' + (c % 26) as u8) as char);
        if c < 26 {
            break;
        }
        c = c / 26 - 1;
    }
    out
}

pub fn cell_ref(r: u16, c: u16) -> String {
    format!("{}{}", col_name(c), r + 1)
}

pub fn parse_ref(s: &str) -> Option<(u16, u16)> {
    let s = s.trim().replace('$', "");
    let split = s.find(|ch: char| ch.is_ascii_digit())?;
    let (letters, digits) = s.split_at(split);
    if letters.is_empty() || digits.is_empty() || !digits.chars().all(|c| c.is_ascii_digit()) {
        return None;
    }
    let mut col: u32 = 0;
    for ch in letters.chars() {
        if !ch.is_ascii_alphabetic() {
            return None;
        }
        col = col * 26 + (ch.to_ascii_uppercase() as u32 - 'A' as u32 + 1);
    }
    let row: u32 = digits.parse().ok()?;
    if row == 0 {
        return None;
    }
    Some(((row - 1) as u16, (col - 1) as u16))
}

// --------------------------------------------------------------------- values

#[derive(Clone, Debug, PartialEq)]
pub enum GridValue {
    Empty,
    Number(f64),
    Text(String),
    Bool(bool),
    Error(GridError),
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum GridError {
    Div0,
    Value,
    Ref,
    Name,
    Num,
    Circular,
}

impl GridError {
    pub fn code(self) -> &'static str {
        match self {
            GridError::Div0 => "#DIV/0!",
            GridError::Value => "#VALEUR!",
            GridError::Ref => "#REF!",
            GridError::Name => "#NOM?",
            GridError::Num => "#NOMBRE!",
            GridError::Circular => "#CIRC!",
        }
    }
}

impl GridValue {
    pub fn number(&self) -> Option<f64> {
        match self {
            GridValue::Number(n) => Some(*n),
            GridValue::Bool(b) => Some(if *b { 1.0 } else { 0.0 }),
            GridValue::Empty => Some(0.0),
            _ => None,
        }
    }
    pub fn to_number(&self) -> Result<f64, GridError> {
        match self {
            GridValue::Number(n) => Ok(*n),
            GridValue::Bool(b) => Ok(if *b { 1.0 } else { 0.0 }),
            GridValue::Empty => Ok(0.0),
            GridValue::Text(t) => t.trim().replace(' ', "").replace(',', ".").parse().map_err(|_| GridError::Value),
            GridValue::Error(e) => Err(*e),
        }
    }
    pub fn to_text(&self) -> String {
        match self {
            GridValue::Empty => String::new(),
            GridValue::Number(n) => format_general(*n),
            GridValue::Text(t) => t.clone(),
            GridValue::Bool(b) => if *b { "VRAI".into() } else { "FAUX".into() },
            GridValue::Error(e) => e.code().into(),
        }
    }
    pub fn truthy(&self) -> bool {
        match self {
            GridValue::Empty => false,
            GridValue::Bool(b) => *b,
            GridValue::Number(n) => *n != 0.0,
            GridValue::Text(t) => !t.is_empty() && t != "FAUX" && t != "FALSE",
            GridValue::Error(_) => false,
        }
    }
    pub fn is_empty(&self) -> bool {
        matches!(self, GridValue::Empty) || matches!(self, GridValue::Text(t) if t.is_empty())
    }
    pub fn error(&self) -> Option<GridError> {
        match self {
            GridValue::Error(e) => Some(*e),
            _ => None,
        }
    }
}

pub fn format_general(n: f64) -> String {
    if !n.is_finite() {
        return "#NOMBRE!".into();
    }
    if n == n.round() && n.abs() < 1e15 {
        return group_thousands(&format!("{}", n as i64));
    }
    let s = format!("{:.2}", n);
    let s = s.trim_end_matches('0').trim_end_matches('.');
    group_thousands(s)
}

fn group_thousands(s: &str) -> String {
    let (sign, body) = if let Some(stripped) = s.strip_prefix('-') { ("-", stripped) } else { ("", s) };
    let (int, dec) = match body.split_once('.') {
        Some((i, d)) => (i, Some(d)),
        None => (body, None),
    };
    let mut grouped = String::new();
    for (i, ch) in int.chars().enumerate() {
        if i > 0 && (int.len() - i) % 3 == 0 {
            grouped.push('\u{202f}');
        }
        grouped.push(ch);
    }
    match dec {
        Some(d) => format!("{}{},{}", sign, grouped, d),
        None => format!("{}{}", sign, grouped),
    }
}

pub fn format_number(n: f64, fmt: NumFormat) -> String {
    if !n.is_finite() {
        return "#NOMBRE!".into();
    }
    match fmt {
        NumFormat::General => format_general(n),
        NumFormat::Integer => group_thousands(&format!("{}", n.round() as i64)),
        NumFormat::Decimal2 => {
            let s = format!("{:.2}", n);
            group_thousands(&s)
        }
        NumFormat::Currency => {
            let s = format!("{:.2}", n);
            format!("{} €", group_thousands(&s))
        }
        NumFormat::Percent => {
            let s = format!("{:.1}", n * 100.0);
            format!("{} %", group_thousands(&s))
        }
    }
}

pub fn display(v: &GridValue, fmt: NumFormat) -> String {
    match v {
        GridValue::Number(n) => format_number(*n, fmt),
        GridValue::Error(e) => e.code().into(),
        other => other.to_text(),
    }
}

// ------------------------------------------------------------------ tokenizer

#[derive(Clone, Debug, PartialEq)]
enum Tok {
    Num(f64),
    Str(String),
    Ident(String),
    Op(String),
}

fn tokenize(src: &str) -> Result<Vec<Tok>, GridError> {
    let src = src.trim();
    if let Some(rest) = src.strip_prefix('=') {
        return tokenize(rest);
    }
    let mut out = Vec::new();
    let chars: Vec<char> = src.chars().collect();
    let mut i = 0;
    while i < chars.len() {
        let ch = chars[i];
        if ch.is_whitespace() {
            i += 1;
            continue;
        }
        if ch.is_ascii_digit() || (ch == '.' && i + 1 < chars.len() && chars[i + 1].is_ascii_digit()) {
            let start = i;
            while i < chars.len() && chars[i].is_ascii_digit() {
                i += 1;
            }
            if i < chars.len() && chars[i] == '.' {
                i += 1;
                while i < chars.len() && chars[i].is_ascii_digit() {
                    i += 1;
                }
            }
            if i < chars.len() && (chars[i] == 'e' || chars[i] == 'E') {
                let mut j = i + 1;
                if j < chars.len() && (chars[j] == '+' || chars[j] == '-') {
                    j += 1;
                }
                if j < chars.len() && chars[j].is_ascii_digit() {
                    i = j;
                    while i < chars.len() && chars[i].is_ascii_digit() {
                        i += 1;
                    }
                }
            }
            let text: String = chars[start..i].iter().collect();
            let n = text.parse::<f64>().map_err(|_| GridError::Num)?;
            out.push(Tok::Num(n));
            continue;
        }
        if ch == '"' {
            i += 1;
            let mut s = String::new();
            while i < chars.len() {
                if chars[i] == '"' {
                    if i + 1 < chars.len() && chars[i + 1] == '"' {
                        s.push('"');
                        i += 2;
                        continue;
                    }
                    i += 1;
                    break;
                }
                s.push(chars[i]);
                i += 1;
            }
            out.push(Tok::Str(s));
            continue;
        }
        if ch.is_ascii_alphabetic() || ch == '_' || ch == '$' || ch == '\'' {
            if ch == '\'' {
                // Quoted sheet name: 'Budget projet'!A1
                i += 1;
                let mut s = String::new();
                while i < chars.len() && chars[i] != '\'' {
                    s.push(chars[i]);
                    i += 1;
                }
                if i < chars.len() {
                    i += 1;
                }
                out.push(Tok::Ident(format!("'{}'", s)));
                continue;
            }
            let start = i;
            while i < chars.len()
                && (chars[i].is_ascii_alphanumeric() || chars[i] == '_' || chars[i] == '.' || chars[i] == '$')
            {
                i += 1;
            }
            let text: String = chars[start..i].iter().collect();
            out.push(Tok::Ident(text));
            continue;
        }
        let two: String = chars[i..(i + 2).min(chars.len())].iter().collect();
        if ["<=", ">=", "<>"].contains(&two.as_str()) {
            out.push(Tok::Op(two));
            i += 2;
            continue;
        }
        if "+-*/^%=<>&(),:!".contains(ch) {
            out.push(Tok::Op(ch.to_string()));
            i += 1;
            continue;
        }
        return Err(GridError::Value);
    }
    Ok(out)
}

// ---------------------------------------------------------------------- parser

#[derive(Clone, Debug)]
enum Expr {
    Num(f64),
    Str(String),
    Bool(bool),
    Ref(Option<String>, u16, u16),
    Range(Option<String>, (u16, u16), (u16, u16)),
    Unary(String, Box<Expr>),
    Bin(String, Box<Expr>, Box<Expr>),
    Func(String, Vec<Expr>),
}

struct Parser {
    toks: Vec<Tok>,
    pos: usize,
}

impl Parser {
    fn new(toks: Vec<Tok>) -> Parser {
        Parser { toks, pos: 0 }
    }
    fn peek(&self) -> Option<&Tok> {
        self.toks.get(self.pos)
    }
    fn next(&mut self) -> Option<Tok> {
        let t = self.toks.get(self.pos).cloned();
        self.pos += 1;
        t
    }
    fn eat_op(&mut self, op: &str) -> bool {
        if matches!(self.peek(), Some(Tok::Op(o)) if o == op) {
            self.pos += 1;
            true
        } else {
            false
        }
    }
    fn parse(&mut self) -> Result<Expr, GridError> {
        let e = self.parse_cmp()?;
        if self.pos < self.toks.len() {
            return Err(GridError::Value);
        }
        Ok(e)
    }
    fn parse_cmp(&mut self) -> Result<Expr, GridError> {
        let mut left = self.parse_concat()?;
        while let Some(Tok::Op(op)) = self.peek() {
            if !["=", "<>", "<", ">", "<=", ">="].contains(&op.as_str()) {
                break;
            }
            let op = op.clone();
            self.pos += 1;
            let right = self.parse_concat()?;
            left = Expr::Bin(op, Box::new(left), Box::new(right));
        }
        Ok(left)
    }
    fn parse_concat(&mut self) -> Result<Expr, GridError> {
        let mut left = self.parse_add()?;
        while self.eat_op("&") {
            let right = self.parse_add()?;
            left = Expr::Bin("&".into(), Box::new(left), Box::new(right));
        }
        Ok(left)
    }
    fn parse_add(&mut self) -> Result<Expr, GridError> {
        let mut left = self.parse_mul()?;
        loop {
            if self.eat_op("+") {
                let right = self.parse_mul()?;
                left = Expr::Bin("+".into(), Box::new(left), Box::new(right));
            } else if self.eat_op("-") {
                let right = self.parse_mul()?;
                left = Expr::Bin("-".into(), Box::new(left), Box::new(right));
            } else {
                break;
            }
        }
        Ok(left)
    }
    fn parse_mul(&mut self) -> Result<Expr, GridError> {
        let mut left = self.parse_pow()?;
        loop {
            if self.eat_op("*") {
                let right = self.parse_pow()?;
                left = Expr::Bin("*".into(), Box::new(left), Box::new(right));
            } else if self.eat_op("/") {
                let right = self.parse_pow()?;
                left = Expr::Bin("/".into(), Box::new(left), Box::new(right));
            } else {
                break;
            }
        }
        Ok(left)
    }
    fn parse_pow(&mut self) -> Result<Expr, GridError> {
        let left = self.parse_unary()?;
        if self.eat_op("^") {
            let right = self.parse_pow()?;
            return Ok(Expr::Bin("^".into(), Box::new(left), Box::new(right)));
        }
        Ok(left)
    }
    fn parse_unary(&mut self) -> Result<Expr, GridError> {
        if self.eat_op("-") {
            return Ok(Expr::Unary("-".into(), Box::new(self.parse_unary()?)));
        }
        if self.eat_op("+") {
            return self.parse_unary();
        }
        if let Some(Tok::Ident(id)) = self.peek() {
            if id.eq_ignore_ascii_case("NOT") || id.eq_ignore_ascii_case("NON") {
                self.pos += 1;
                return Ok(Expr::Unary("!".into(), Box::new(self.parse_unary()?)));
            }
        }
        let mut e = self.parse_primary()?;
        while self.eat_op("%") {
            e = Expr::Bin("/".into(), Box::new(e), Box::new(Expr::Num(100.0)));
        }
        Ok(e)
    }
    fn parse_primary(&mut self) -> Result<Expr, GridError> {
        match self.next() {
            Some(Tok::Num(n)) => Ok(Expr::Num(n)),
            Some(Tok::Str(s)) => Ok(Expr::Str(s)),
            Some(Tok::Op(op)) if op == "(" => {
                let e = self.parse_cmp()?;
                if !self.eat_op(")") {
                    return Err(GridError::Value);
                }
                Ok(e)
            }
            Some(Tok::Ident(raw)) => {
                // A sheet name can contain digits (`Feuille1!A1`): the `!` wins
                // over reading it as a cell address.
                if self.peek() == Some(&Tok::Op("!".into())) {
                    self.pos += 1;
                    return self.parse_sheet_ref(Some(strip_sheet(&raw)));
                }
                if let Some(digits) = raw.find(|ch: char| ch.is_ascii_digit()) {
                    let (letters, _num) = raw.split_at(digits);
                    if !letters.is_empty()
                        && letters.chars().all(|c| c.is_ascii_alphabetic() || c == '$')
                        && parse_ref(&raw).is_some()
                    {
                        let (r, c) = parse_ref(&raw).unwrap();
                        return self.after_ref(None, r, c);
                    }
                }
                if self.eat_op("(") {
                    let mut args = Vec::new();
                    if !self.eat_op(")") {
                        loop {
                            args.push(self.parse_cmp()?);
                            if self.eat_op(",") {
                                continue;
                            }
                            if self.eat_op(")") {
                                break;
                            }
                            return Err(GridError::Value);
                        }
                    }
                    return Ok(Expr::Func(raw.to_ascii_uppercase(), args));
                }
                if raw.eq_ignore_ascii_case("TRUE") || raw.eq_ignore_ascii_case("VRAI") {
                    return Ok(Expr::Bool(true));
                }
                if raw.eq_ignore_ascii_case("FALSE") || raw.eq_ignore_ascii_case("FAUX") {
                    return Ok(Expr::Bool(false));
                }
                Err(GridError::Name)
            }
            _ => Err(GridError::Value),
        }
    }
    fn parse_sheet_ref(&mut self, sheet: Option<String>) -> Result<Expr, GridError> {
        match self.next() {
            Some(Tok::Ident(raw)) => {
                let (r, c) = parse_ref(&raw).ok_or(GridError::Ref)?;
                self.after_ref(sheet, r, c)
            }
            _ => Err(GridError::Ref),
        }
    }
    fn after_ref(&mut self, sheet: Option<String>, r: u16, c: u16) -> Result<Expr, GridError> {
        if self.eat_op(":") {
            match self.next() {
                Some(Tok::Ident(raw)) => {
                    let (r2, c2) = parse_ref(&raw).ok_or(GridError::Ref)?;
                    return Ok(Expr::Range(
                        sheet,
                        (r.min(r2), c.min(c2)),
                        (r.max(r2), c.max(c2)),
                    ));
                }
                _ => return Err(GridError::Ref),
            }
        }
        Ok(Expr::Ref(sheet, r, c))
    }
}

fn strip_sheet(raw: &str) -> String {
    raw.trim_matches('\'').to_string()
}

pub fn parse_formula(src: &str) -> Result<Expr, GridError> {
    let toks = tokenize(src)?;
    if toks.is_empty() {
        return Err(GridError::Value);
    }
    Parser::new(toks).parse()
}

// --------------------------------------------------------------------- engine

pub struct BookCalc {
    values: HashMap<(usize, u16, u16), GridValue>,
}

impl BookCalc {
    pub fn value(&self, sheet: usize, r: u16, c: u16) -> GridValue {
        self.values.get(&(sheet, r, c)).cloned().unwrap_or(GridValue::Empty)
    }
    pub fn display(&self, book: &GridBook, sheet: usize, r: u16, c: u16) -> String {
        let v = self.value(sheet, r, c);
        let fmt = book.sheets.get(sheet).map(|s| s.style(r, c).format).unwrap_or(NumFormat::General);
        display(&v, fmt)
    }
}

struct Engine<'a> {
    book: &'a GridBook,
    cache: HashMap<(usize, u16, u16), GridValue>,
    stack: HashSet<(usize, u16, u16)>,
}

pub fn calculate(book: &GridBook) -> BookCalc {
    let mut e = Engine { book, cache: HashMap::new(), stack: HashSet::new() };
    for si in 0..book.sheets.len() {
        let keys: Vec<(u16, u16)> = book.sheets[si].cells.keys().copied().collect();
        for (r, c) in keys {
            e.value(si, r, c);
        }
    }
    BookCalc { values: e.cache }
}

impl<'a> Engine<'a> {
    fn sheet_index(&self, name: &str) -> Option<usize> {
        self.book
            .sheets
            .iter()
            .position(|s| s.name.eq_ignore_ascii_case(name.trim_matches('\'')))
    }
    fn raw(&self, sheet: usize, r: u16, c: u16) -> (String, NumFormat) {
        if let Some(s) = self.book.sheets.get(sheet) {
            if let Some(cell) = s.cell(r, c) {
                return (cell.raw.clone(), cell.style.format);
            }
        }
        (String::new(), NumFormat::General)
    }
    fn value(&mut self, sheet: usize, r: u16, c: u16) -> GridValue {
        let key = (sheet, r, c);
        if let Some(v) = self.cache.get(&key) {
            return v.clone();
        }
        if self.stack.contains(&key) {
            return GridValue::Error(GridError::Circular);
        }
        let (raw, _fmt) = self.raw(sheet, r, c);
        if raw.trim().is_empty() {
            self.cache.insert(key, GridValue::Empty);
            return GridValue::Empty;
        }
        self.stack.insert(key);
        let v = if raw.trim_start().starts_with('=') {
            match parse_formula(&raw) {
                Ok(ast) => self.eval(sheet, &ast),
                Err(e) => GridValue::Error(e),
            }
        } else {
            literal(&raw)
        };
        self.stack.remove(&key);
        self.cache.insert(key, v.clone());
        v
    }
    fn eval(&mut self, sheet: usize, e: &Expr) -> GridValue {
        match e {
            Expr::Num(n) => GridValue::Number(*n),
            Expr::Str(s) => GridValue::Text(s.clone()),
            Expr::Bool(b) => GridValue::Bool(*b),
            Expr::Ref(name, r, c) => {
                let target = match name {
                    Some(n) => match self.sheet_index(n) {
                        Some(i) => i,
                        None => return GridValue::Error(GridError::Ref),
                    },
                    None => sheet,
                };
                self.value(target, *r, *c)
            }
            Expr::Range(name, a, b) => {
                let target = match name {
                    Some(n) => match self.sheet_index(n) {
                        Some(i) => i,
                        None => return GridValue::Error(GridError::Ref),
                    },
                    None => sheet,
                };
                let mut vals = Vec::new();
                for r in a.0..=b.0 {
                    for c in a.1..=b.1 {
                        vals.push(self.value(target, r, c));
                    }
                }
                // A range is given to a function through eval_func; used bare it
                // is the first value, which is what GridCraft shows for a single
                // selected cell.
                vals.into_iter().next().unwrap_or(GridValue::Empty)
            }
            Expr::Unary(op, inner) => {
                let v = self.eval(sheet, inner);
                match op.as_str() {
                    "-" => match v.to_number() {
                        Ok(n) => GridValue::Number(-n),
                        Err(e) => GridValue::Error(e),
                    },
                    "!" => GridValue::Bool(!v.truthy()),
                    _ => GridValue::Error(GridError::Value),
                }
            }
            Expr::Bin(op, a, b) => {
                let va = self.eval(sheet, a);
                if let Some(err) = va.error() {
                    return GridValue::Error(err);
                }
                let vb = self.eval(sheet, b);
                if let Some(err) = vb.error() {
                    return GridValue::Error(err);
                }
                bin(op, va, vb)
            }
            Expr::Func(name, args) => self.eval_func(sheet, name, args),
        }
    }
    fn eval_func(&mut self, sheet: usize, name: &str, args: &[Expr]) -> GridValue {
        let upper = name.to_ascii_uppercase();
        if upper == "IF" || upper == "SI" {
            if args.len() < 2 {
                return GridValue::Error(GridError::Value);
            }
            let cond = self.eval(sheet, &args[0]);
            if let Some(err) = cond.error() {
                return GridValue::Error(err);
            }
            return if cond.truthy() {
                self.eval(sheet, &args[1])
            } else if args.len() >= 3 {
                self.eval(sheet, &args[2])
            } else {
                GridValue::Bool(false)
            };
        }
        if upper == "AND" || upper == "ET" {
            let mut all = true;
            for a in args {
                let v = self.eval(sheet, a);
                if let Some(err) = v.error() {
                    return GridValue::Error(err);
                }
                all &= v.truthy();
            }
            return GridValue::Bool(all);
        }
        if upper == "OR" || upper == "OU" {
            let mut any = false;
            for a in args {
                let v = self.eval(sheet, a);
                if let Some(err) = v.error() {
                    return GridValue::Error(err);
                }
                any |= v.truthy();
            }
            return GridValue::Bool(any);
        }
        let mut vals: Vec<GridValue> = Vec::new();
        for a in args {
            match a {
                Expr::Range(name, start, end) => {
                    let target = match name {
                        Some(n) => match self.sheet_index(n) {
                            Some(i) => i,
                            None => return GridValue::Error(GridError::Ref),
                        },
                        None => sheet,
                    };
                    for r in start.0..=end.0 {
                        for c in start.1..=end.1 {
                            vals.push(self.value(target, r, c));
                        }
                    }
                }
                other => vals.push(self.eval(sheet, other)),
            }
        }
        func(&upper, &vals)
    }
}

fn literal(raw: &str) -> GridValue {
    let t = raw.trim();
    if t.is_empty() {
        return GridValue::Empty;
    }
    if t.eq_ignore_ascii_case("TRUE") || t.eq_ignore_ascii_case("VRAI") {
        return GridValue::Bool(true);
    }
    if t.eq_ignore_ascii_case("FALSE") || t.eq_ignore_ascii_case("FAUX") {
        return GridValue::Bool(false);
    }
    let cleaned = t.replace('\u{00a0}', "").replace(' ', "").replace("€", "");
    if let Some(p) = cleaned.strip_suffix('%') {
        if let Ok(n) = p.replace(',', ".").parse::<f64>() {
            return GridValue::Number(n / 100.0);
        }
    }
    if let Ok(n) = cleaned.replace(',', ".").parse::<f64>() {
        return GridValue::Number(n);
    }
    GridValue::Text(t.to_string())
}

fn bin(op: &str, a: GridValue, b: GridValue) -> GridValue {
    match op {
        "&" => GridValue::Text(format!("{}{}", a.to_text(), b.to_text())),
        "=" | "<>" | "<" | ">" | "<=" | ">=" => {
            let ord = match (a.number(), b.number()) {
                (Some(x), Some(y)) => x.partial_cmp(&y),
                _ => Some(a.to_text().to_lowercase().cmp(&b.to_text().to_lowercase())),
            };
            let Some(ord) = ord else { return GridValue::Bool(false) };
            let eq = ord == std::cmp::Ordering::Equal;
            let r = match op {
                "=" => eq,
                "<>" => !eq,
                "<" => ord == std::cmp::Ordering::Less,
                ">" => ord == std::cmp::Ordering::Greater,
                "<=" => ord != std::cmp::Ordering::Greater,
                ">=" => ord != std::cmp::Ordering::Less,
                _ => false,
            };
            GridValue::Bool(r)
        }
        _ => {
            let x = match a.to_number() {
                Ok(v) => v,
                Err(e) => return GridValue::Error(e),
            };
            let y = match b.to_number() {
                Ok(v) => v,
                Err(e) => return GridValue::Error(e),
            };
            match op {
                "+" => GridValue::Number(x + y),
                "-" => GridValue::Number(x - y),
                "*" => GridValue::Number(x * y),
                "/" => {
                    if y == 0.0 {
                        GridValue::Error(GridError::Div0)
                    } else {
                        GridValue::Number(x / y)
                    }
                }
                "^" => {
                    let v = x.powf(y);
                    if v.is_finite() {
                        GridValue::Number(v)
                    } else {
                        GridValue::Error(GridError::Num)
                    }
                }
                _ => GridValue::Error(GridError::Value),
            }
        }
    }
}

fn numbers(vals: &[GridValue]) -> Result<Vec<f64>, GridError> {
    let mut out = Vec::new();
    for v in vals {
        if let Some(err) = v.error() {
            return Err(err);
        }
        if let GridValue::Number(n) = v {
            out.push(*n);
        } else if let GridValue::Bool(b) = v {
            out.push(if *b { 1.0 } else { 0.0 });
        }
    }
    Ok(out)
}

fn func(name: &str, vals: &[GridValue]) -> GridValue {
    let name = match name {
        "SOMME" => "SUM",
        "MOYENNE" => "AVERAGE",
        "NB" => "COUNT",
        "NBVAL" => "COUNTA",
        "ARRONDI" => "ROUND",
        "PRODUIT" => "PRODUCT",
        "CONCATENER" => "CONCAT",
        "MAJUSCULE" => "UPPER",
        "MINUSCULE" => "LOWER",
        "NBCAR" => "LEN",
        "SI" => "IF",
        "Moyenne" => "AVERAGE",
        other => other,
    };
    let first_err = vals.iter().find_map(|v| v.error());
    if let Some(e) = first_err {
        return GridValue::Error(e);
    }
    match name {
        "SUM" => match numbers(vals) {
            Ok(ns) => GridValue::Number(ns.iter().sum()),
            Err(e) => GridValue::Error(e),
        },
        "AVERAGE" => match numbers(vals) {
            Ok(ns) => {
                if ns.is_empty() {
                    GridValue::Error(GridError::Div0)
                } else {
                    GridValue::Number(ns.iter().sum::<f64>() / ns.len() as f64)
                }
            }
            Err(e) => GridValue::Error(e),
        },
        "MIN" => match numbers(vals) {
            Ok(ns) => GridValue::Number(ns.iter().copied().reduce(f64::min).unwrap_or(0.0)),
            Err(e) => GridValue::Error(e),
        },
        "MAX" => match numbers(vals) {
            Ok(ns) => GridValue::Number(ns.iter().copied().reduce(f64::max).unwrap_or(0.0)),
            Err(e) => GridValue::Error(e),
        },
        "COUNT" => GridValue::Number(vals.iter().filter(|v| matches!(v, GridValue::Number(_))).count() as f64),
        "COUNTA" => GridValue::Number(vals.iter().filter(|v| !v.is_empty()).count() as f64),
        "PRODUCT" => match numbers(vals) {
            Ok(ns) => GridValue::Number(ns.iter().product()),
            Err(e) => GridValue::Error(e),
        },
        "MEDIAN" => match numbers(vals) {
            Ok(mut ns) => {
                if ns.is_empty() {
                    return GridValue::Error(GridError::Num);
                }
                ns.sort_by(|a, b| a.partial_cmp(b).unwrap_or(std::cmp::Ordering::Equal));
                let m = ns.len() / 2;
                if ns.len() % 2 == 0 {
                    GridValue::Number((ns[m - 1] + ns[m]) / 2.0)
                } else {
                    GridValue::Number(ns[m])
                }
            }
            Err(e) => GridValue::Error(e),
        },
        "ABS" => match vals.first().map(|v| v.to_number()) {
            Some(Ok(n)) => GridValue::Number(n.abs()),
            Some(Err(e)) => GridValue::Error(e),
            None => GridValue::Error(GridError::Value),
        },
        "SQRT" | "RACINE" => match vals.first().map(|v| v.to_number()) {
            Some(Ok(n)) if n >= 0.0 => GridValue::Number(n.sqrt()),
            Some(Ok(_)) => GridValue::Error(GridError::Num),
            Some(Err(e)) => GridValue::Error(e),
            None => GridValue::Error(GridError::Value),
        },
        "ROUND" => {
            if vals.is_empty() {
                return GridValue::Error(GridError::Value);
            }
            let n = match vals[0].to_number() {
                Ok(n) => n,
                Err(e) => return GridValue::Error(e),
            };
            let d = vals.get(1).and_then(|v| v.number()).unwrap_or(0.0).clamp(-9.0, 9.0);
            let f = 10f64.powi(d as i32);
            GridValue::Number((n * f).round() / f)
        }
        "POWER" | "PUISSANCE" => {
            let a = vals.first().and_then(|v| v.number()).unwrap_or(0.0);
            let b = vals.get(1).and_then(|v| v.number()).unwrap_or(0.0);
            let v = a.powf(b);
            if v.is_finite() {
                GridValue::Number(v)
            } else {
                GridValue::Error(GridError::Num)
            }
        }
        "MOD" => {
            let a = vals.first().and_then(|v| v.number()).unwrap_or(0.0);
            let b = vals.get(1).and_then(|v| v.number()).unwrap_or(0.0);
            if b == 0.0 {
                GridValue::Error(GridError::Div0)
            } else {
                GridValue::Number(a - b * (a / b).floor())
            }
        }
        "CONCAT" => GridValue::Text(vals.iter().map(|v| v.to_text()).collect::<Vec<_>>().join("")),
        "LEN" => GridValue::Number(vals.first().map(|v| v.to_text().chars().count()).unwrap_or(0) as f64),
        "UPPER" => GridValue::Text(vals.first().map(|v| v.to_text().to_uppercase()).unwrap_or_default()),
        "LOWER" => GridValue::Text(vals.first().map(|v| v.to_text().to_lowercase()).unwrap_or_default()),
        "TRIM" => GridValue::Text(vals.first().map(|v| v.to_text().trim().to_string()).unwrap_or_default()),
        "LEFT" => {
            let n = vals.get(1).and_then(|v| v.number()).unwrap_or(1.0).max(0.0) as usize;
            GridValue::Text(vals.first().map(|v| v.to_text().chars().take(n).collect()).unwrap_or_default())
        }
        "RIGHT" => {
            let n = vals.get(1).and_then(|v| v.number()).unwrap_or(1.0).max(0.0) as usize;
            let t = vals.first().map(|v| v.to_text()).unwrap_or_default();
            let chars: Vec<char> = t.chars().collect();
            let start = chars.len().saturating_sub(n);
            GridValue::Text(chars[start..].iter().collect())
        }
        "IFERROR" | "SIERREUR" => vals.first().cloned().unwrap_or(GridValue::Empty),
        _ => GridValue::Error(GridError::Name),
    }
}

// ----------------------------------------------------------------------- seed

pub fn seed_workbook() -> GridBook {
    let mut b = GridBook::new("Budget projet");
    b.sheets = vec![budget_sheet(), tasks_sheet(), scenarios_sheet()];
    b
}

fn budget_sheet() -> GridSheet {
    let mut s = GridSheet::new("Budget");
    s.tab_color = 1;
    let title = CellStyle::title();
    s.set(0, 0, "Budget projet · Q4 2026");
    s.set_style(0, 0, title);
    s.set(1, 0, "Projet Plus · pilotage des coûts");
    s.set_style(1, 0, CellStyle { ink: 1, ..CellStyle::default() });

    let head = CellStyle::header();
    for (c, label) in ["Catégorie", "Budget", "Dépensé", "Reste", "Utilisation"].iter().enumerate() {
        s.set(3, c as u16, *label);
        s.set_style(3, c as u16, head.clone());
    }
    let cats: [(&str, f64, f64); 7] = [
        ("Design", 18400.0, 12600.0),
        ("Développement", 32600.0, 24800.0),
        ("Recherche", 9800.0, 5400.0),
        ("Marketing", 7600.0, 3200.0),
        ("Ops", 12400.0, 6800.0),
        ("Formation", 5400.0, 1800.0),
        ("Contingence", 8600.0, 0.0),
    ];
    for (i, (name, budget, spent)) in cats.iter().enumerate() {
        let r = 4 + i as u16;
        s.set(r, 0, *name);
        s.set(r, 1, format!("{}", budget));
        s.set_style(r, 1, CellStyle { format: NumFormat::Currency, ..CellStyle::default() });
        s.set(r, 2, format!("{}", spent));
        s.set_style(r, 2, CellStyle { format: NumFormat::Currency, ..CellStyle::default() });
        s.set(r, 3, format!("=B{}-C{}", r + 1, r + 1));
        s.set_style(r, 3, CellStyle { format: NumFormat::Currency, ..CellStyle::default() });
        s.set(r, 4, format!("=C{}/B{}", r + 1, r + 1));
        s.set_style(r, 4, CellStyle { format: NumFormat::Percent, align: Some(Align::Right), ..CellStyle::default() });
    }
    let total = CellStyle::total();
    s.set(11, 0, "TOTAL");
    s.set_style(11, 0, total.clone());
    for (c, formula) in ["=SUM(B5:B11)", "=SUM(C5:C11)", "=SUM(D5:D11)", "=C12/B12"].iter().enumerate() {
        let col = c as u16 + 1;
        s.set(11, col, *formula);
        let mut st = total.clone();
        if col == 4 {
            st.format = NumFormat::Percent;
        }
        s.set_style(11, col, st);
    }
    s.set(13, 0, "Seuil d'alerte");
    s.set_style(13, 0, CellStyle { ink: 1, ..CellStyle::default() });
    s.set(13, 1, "0,8");
    s.set_style(13, 1, CellStyle { format: NumFormat::Percent, ..CellStyle::default() });
    s.set(14, 0, "Marge disponible");
    s.set_style(14, 0, CellStyle { ink: 1, ..CellStyle::default() });
    s.set(14, 1, "=B12-C12");
    s.set_style(14, 1, CellStyle { bold: true, format: NumFormat::Currency, fill: Fill::Good, ..CellStyle::default() });
    s.set(16, 0, "Conseil Gridcraft");
    s.set_style(16, 0, CellStyle { ink: 2, bold: true, ..CellStyle::default() });
    s.set(17, 0, "Cliquez une cellule, tapez une formule avec =, puis Entrée. Les onglets de feuilles sont en bas.");
    s.set_style(17, 0, CellStyle { ink: 1, ..CellStyle::default() });
    s.frozen_rows = 4;
    s.widths.insert(0, 32.0);
    s.widths.insert(1, 16.0);
    s.widths.insert(2, 20.0);
    s.widths.insert(3, 16.0);
    s.widths.insert(4, 20.0);
    s
}

fn tasks_sheet() -> GridSheet {
    let mut s = GridSheet::new("Tâches");
    s.tab_color = 2;
    let head = CellStyle::header();
    for (c, label) in ["Tâche", "Responsable", "Statut", "Avancement", "Budget", "Coût engagé"].iter().enumerate() {
        s.set(0, c as u16, *label);
        s.set_style(0, c as u16, head.clone());
    }
    let rows: [(&str, &str, &str, f64, f64); 8] = [
        ("Cadrage du projet", "Camille", "Terminé", 100.0, 4200.0),
        ("Ateliers besoins", "Camille", "Terminé", 100.0, 3600.0),
        ("MVP Kanban", "Léa", "Terminé", 100.0, 9800.0),
        ("Design system", "Yanis", "En cours", 72.0, 8400.0),
        ("Éditeur de pages", "Maxime", "En cours", 58.0, 11200.0),
        ("Base et formules", "Noah", "En cours", 44.0, 12600.0),
        ("Timeline", "Léa", "En cours", 26.0, 10400.0),
        ("Graphiques", "Noah", "À faire", 12.0, 7200.0),
    ];
    for (i, (t, who, status, progress, budget)) in rows.iter().enumerate() {
        let r = i as u16 + 1;
        s.set(r, 0, *t);
        s.set(r, 1, *who);
        s.set(r, 2, *status);
        s.set(r, 3, format!("{}", progress / 100.0));
        s.set_style(r, 3, CellStyle { format: NumFormat::Percent, align: Some(Align::Right), ..CellStyle::default() });
        s.set(r, 4, format!("{}", budget));
        s.set_style(r, 4, CellStyle { format: NumFormat::Currency, ..CellStyle::default() });
        s.set(r, 5, format!("=D{}*E{}", r + 1, r + 1));
        s.set_style(r, 5, CellStyle { format: NumFormat::Currency, ..CellStyle::default() });
    }
    s.set(9, 0, "TOTAL");
    s.set_style(9, 0, CellStyle::total());
    s.set(9, 3, "=AVERAGE(D2:D9)");
    s.set_style(9, 3, CellStyle { bold: true, fill: Fill::Soft, format: NumFormat::Percent, ..CellStyle::default() });
    s.set(9, 4, "=SUM(E2:E9)");
    s.set(9, 5, "=SUM(F2:F9)");
    s.set_style(9, 4, CellStyle::total());
    s.set_style(9, 5, CellStyle::total());
    s.widths.insert(0, 60.0);
    s.widths.insert(1, 30.0);
    s.frozen_rows = 1;
    s
}

fn scenarios_sheet() -> GridSheet {
    let mut s = GridSheet::new("Scénarios");
    s.tab_color = 3;
    s.set(0, 0, "Scénarios budgétaires");
    s.set_style(0, 0, CellStyle::title());
    s.set(2, 0, "Hypothèse");
    s.set(2, 1, "Valeur");
    s.set_style(2, 0, CellStyle::header());
    s.set_style(2, 1, CellStyle::header());
    s.set(3, 0, "Budget initial");
    s.set(3, 1, "=Budget!B12");
    s.set_style(3, 1, CellStyle { format: NumFormat::Currency, ..CellStyle::default() });
    s.set(4, 0, "Dépensé");
    s.set(4, 1, "=Budget!C12");
    s.set_style(4, 1, CellStyle { format: NumFormat::Currency, ..CellStyle::default() });
    s.set(5, 0, "Reste");
    s.set(5, 1, "=B4-B5");
    s.set_style(5, 1, CellStyle { bold: true, format: NumFormat::Currency, fill: Fill::Soft, ..CellStyle::default() });
    s.set(6, 0, "Projection fin de mois");
    s.set(6, 1, "=B5*1,15");
    s.set_style(6, 1, CellStyle { format: NumFormat::Currency, ..CellStyle::default() });
    s.set(7, 0, "Écart projeté");
    s.set(7, 1, "=B4-B7");
    s.set_style(7, 1, CellStyle { format: NumFormat::Currency, fill: Fill::Warn, ..CellStyle::default() });
    s.set(9, 0, "Formule utilisée");
    s.set_style(9, 0, CellStyle { ink: 1, bold: true, ..CellStyle::default() });
    s.set(10, 0, "=SI(B7>B4; \"Dépassement\"; \"Sous contrôle\")");
    s.set(10, 1, "=SI(B7>B4,\"Dépassement\",\"Sous contrôle\")");
    s.set_style(10, 1, CellStyle { bold: true, ink: 4, ..CellStyle::default() });
    s.widths.insert(0, 70.0);
    s.widths.insert(1, 40.0);
    s
}

// --------------------------------------------------------------- serialisation

pub fn serialize_book(b: &GridBook, out: &mut String) {
    out.push_str(&format!(
        "GBOOK\t{}\t{}\t{}\t{}\n",
        esc(&b.id),
        esc(&b.title),
        b.selected_sheet,
        b.updated_at
    ));
    for s in &b.sheets {
        let widths: Vec<String> = s.widths.iter().map(|(c, w)| format!("{}:{}", c, w)).collect();
        out.push_str(&format!(
            "GSHEET\t{}\t{}\t{}\t{}\t{}\t{}\n",
            esc(&b.id),
            esc(&s.id),
            esc(&s.name),
            s.frozen_rows,
            s.tab_color,
            widths.join(",")
        ));
        for ((r, c), cell) in &s.cells {
            if cell.raw.is_empty() {
                continue;
            }
            let st = &cell.style;
            out.push_str(&format!(
                "GCELL\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\n",
                esc(&b.id),
                esc(&s.id),
                r,
                c,
                st.bold as u8,
                st.italic as u8,
                st.underline as u8,
                st.align.map(|a| a.key()).unwrap_or("auto"),
                st.format.key(),
                st.fill.key(),
                st.ink,
                st.size,
                esc(&cell.raw)
            ));
        }
    }
}

pub fn parse_book_parts(parts: &[&str]) -> Option<GridBook> {
    // parts: GBOOK id title selected_sheet updated_at
    if parts.len() < 5 {
        return None;
    }
    Some(GridBook {
        id: unesc(parts[1]),
        title: unesc(parts[2]),
        selected_sheet: parts[3].parse().unwrap_or(0),
        updated_at: parts[4].parse().unwrap_or_else(|_| now_ms()),
        sheets: Vec::new(),
    })
}

pub fn parse_sheet_parts(parts: &[&str]) -> Option<GridSheet> {
    if parts.len() < 7 {
        return None;
    }
    let mut s = GridSheet {
        id: unesc(parts[2]),
        name: unesc(parts[3]),
        frozen_rows: parts[4].parse().unwrap_or(0),
        tab_color: parts[5].parse().unwrap_or(0),
        cells: BTreeMap::new(),
        widths: HashMap::new(),
    };
    for pair in parts[6].split(',').filter(|p| !p.is_empty()) {
        if let Some((c, w)) = pair.split_once(':') {
            if let (Ok(c), Ok(w)) = (c.parse::<u16>(), w.parse::<f32>()) {
                s.widths.insert(c, w);
            }
        }
    }
    Some(s)
}

pub fn parse_cell_parts(parts: &[&str]) -> Option<(u16, u16, GridCell)> {
    if parts.len() < 14 {
        return None;
    }
    let r = parts[3].parse().ok()?;
    let c = parts[4].parse().ok()?;
    let align = match parts[8] {
        "left" => Some(Align::Left),
        "center" => Some(Align::Center),
        "right" => Some(Align::Right),
        _ => None,
    };
    let style = CellStyle {
        bold: parts[5] == "1",
        italic: parts[6] == "1",
        underline: parts[7] == "1",
        align,
        format: NumFormat::from_key(parts[9]),
        fill: Fill::from_key(parts[10]),
        ink: parts[11].parse().unwrap_or(0),
        size: parts[12].parse().unwrap_or(0),
    };
    Some((r, c, GridCell { raw: unesc(parts[13]), style }))
}

fn esc(s: &str) -> String {
    let mut out = String::new();
    for c in s.chars() {
        match c {
            '\\' => out.push_str("\\\\"),
            '\t' => out.push_str("\\t"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            _ => out.push(c),
        }
    }
    out
}

fn unesc(s: &str) -> String {
    let mut out = String::new();
    let mut chars = s.chars();
    while let Some(c) = chars.next() {
        if c == '\\' {
            match chars.next() {
                Some('t') => out.push('\t'),
                Some('n') => out.push('\n'),
                Some('r') => out.push('\r'),
                Some('\\') => out.push('\\'),
                Some(x) => out.push(x),
                None => out.push('\\'),
            }
        } else {
            out.push(c);
        }
    }
    out
}

// --------------------------------------------------------------------- tests

#[cfg(test)]
mod tests {
    use super::*;

    fn sheet() -> GridSheet {
        GridSheet::new("Test")
    }

    #[test]
    fn column_names_follow_a1() {
        assert_eq!(col_name(0), "A");
        assert_eq!(col_name(25), "Z");
        assert_eq!(col_name(26), "AA");
        assert_eq!(cell_ref(0, 0), "A1");
        assert_eq!(cell_ref(11, 2), "C12");
        assert_eq!(parse_ref("$B$4"), Some((3, 1)));
    }

    #[test]
    fn arithmetic_and_ranges() {
        let mut s = sheet();
        s.set(0, 0, "10");
        s.set(1, 0, "20");
        s.set(2, 0, "30");
        s.set(3, 0, "=SUM(A1:A3)");
        s.set(3, 1, "=AVERAGE(A1:A3)");
        s.set(3, 2, "=A1*2+A2/4");
        s.set(3, 3, "=IF(A1>5,\"oui\",\"non\")");
        s.set(3, 4, "=(1+2)^2");
        s.set(3, 5, "=A1%");
        let b = GridBook {
            id: "t".into(),
            title: "t".into(),
            sheets: vec![s],
            selected_sheet: 0,
            updated_at: 0,
        };
        let c = calculate(&b);
        assert_eq!(c.value(0, 3, 0), GridValue::Number(60.0));
        assert_eq!(c.value(0, 3, 1), GridValue::Number(20.0));
        assert_eq!(c.value(0, 3, 2), GridValue::Number(25.0));
        assert_eq!(c.value(0, 3, 3), GridValue::Text("oui".into()));
        assert_eq!(c.value(0, 3, 4), GridValue::Number(9.0));
        assert_eq!(c.value(0, 3, 5), GridValue::Number(0.1));
    }

    #[test]
    fn circular_reference_is_reported() {
        let mut s = sheet();
        s.set(0, 0, "=A2");
        s.set(1, 0, "=A1");
        let b = GridBook { id: "t".into(), title: "t".into(), sheets: vec![s], selected_sheet: 0, updated_at: 0 };
        let c = calculate(&b);
        assert_eq!(c.value(0, 0, 0), GridValue::Error(GridError::Circular));
        assert_eq!(c.value(0, 1, 0), GridValue::Error(GridError::Circular));
    }

    #[test]
    fn errors_are_reported_not_hidden() {
        let mut s = sheet();
        s.set(0, 0, "=1/0");
        s.set(0, 1, "=UNKNOWN(1)");
        s.set(0, 2, "=\"a\"&\"b\"");
        s.set(0, 3, "=ROUND(12,345;2)");
        let b = GridBook { id: "t".into(), title: "t".into(), sheets: vec![s], selected_sheet: 0, updated_at: 0 };
        let c = calculate(&b);
        assert_eq!(c.value(0, 0, 0), GridValue::Error(GridError::Div0));
        assert_eq!(c.value(0, 0, 1), GridValue::Error(GridError::Name));
        assert_eq!(c.value(0, 0, 2), GridValue::Text("ab".into()));
        // French decimal comma is not a number separator; the parser reports a value error.
        assert!(matches!(c.value(0, 0, 3), GridValue::Error(_)));
    }

    #[test]
    fn seed_totals_are_right() {
        let b = seed_workbook();
        let c = calculate(&b);
        assert_eq!(c.value(0, 11, 1), GridValue::Number(94800.0));
        assert_eq!(c.value(0, 11, 2), GridValue::Number(54600.0));
        assert_eq!(c.value(0, 11, 3), GridValue::Number(40200.0));
        assert_eq!(c.value(0, 13, 1), GridValue::Number(0.8));
        assert_eq!(c.value(1, 9, 4), GridValue::Number(67400.0));
        assert_eq!(c.value(2, 5, 1), GridValue::Number(40200.0));
        assert_eq!(display(&c.value(0, 11, 4), NumFormat::Percent), "57,6 %");
    }
}
