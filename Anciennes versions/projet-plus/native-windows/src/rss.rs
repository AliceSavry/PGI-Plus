//! Réception de flux RSS / Atom, sans dépendance : WinHTTP sur Windows.
//! Le contenu est analysé de façon tolérante (RSS 2.0 et Atom).

use crate::model::{new_id, now_ms, Curation, FeedItem};

#[derive(Debug)]
pub struct ParsedFeed {
    pub title: String,
    pub items: Vec<FeedItem>,
}

pub fn fetch(url: &str) -> Result<String, String> {
    match imp::get(url) {
        Ok(body) if body.len() > 8 * 1024 * 1024 => Err("Le flux dépasse 8 Mo.".into()),
        Ok(body) if body.trim().is_empty() => Err("Réponse vide".into()),
        Ok(body) => Ok(body),
        Err(e) if e.contains("12185") || e.contains("SEC_E") || e.contains("crédent") => Err(format!(
            "La connexion sécurisée de Windows n'a pas pu s'établir sur ce poste ({e}). Essayez un flux http:// ou importez le fichier .xml du flux avec « Lire le fichier »."
        )),
        Err(e) if e.contains("12029") || e.contains("12007") => Err(format!(
            "Impossible de joindre le flux ({e}). Vérifiez l'adresse et la connexion, ou importez le fichier .xml."
        )),
        Err(e) => Err(e),
    }
}

/// The original reader's limits: `rss.ts` `parseFeed`/`parseJsonFeed` take the first 40
/// entries and cut the excerpt at 280 characters (`slice(0, 40)`, `slice(0, 280)`).
pub const MAX_ENTRIES: usize = 40;
pub const EXCERPT_CHARS: usize = 280;

/// Parse a feed body. Original `fetchFeed` (`rss.ts:98-127`) reads the text once and sends it
/// to `parseJsonFeed` when it starts with `{`, otherwise to the XML reader.
pub fn parse(body: &str) -> Result<ParsedFeed, String> {
    let body = body.trim_start_matches('\u{feff}').trim();
    if body.is_empty() {
        return Err("Réponse vide".into());
    }
    if body.starts_with('{') {
        return parse_json_feed(body);
    }
    if !body.contains('<') {
        return Err("Flux illisible".into());
    }
    Ok(parse_xml(body))
}

fn parse_xml(xml: &str) -> ParsedFeed {
    let xml = xml.trim_start_matches('\u{feff}');
    let first_item = find_ci(xml, "<item", 0).or_else(|| find_ci(xml, "<entry", 0)).unwrap_or(xml.len());
    let channel = &xml[..first_item.min(xml.len())];
    let title = element_text(channel, "title").unwrap_or_default();
    let item_tag = if find_ci(xml, "<item", 0).is_some() { "item" } else { "entry" };
    let blocks = element_blocks(xml, item_tag);
    let mut items: Vec<FeedItem> = Vec::new();
    for block in blocks.iter().take(MAX_ENTRIES) {
        let title = element_text(block, "title").unwrap_or_else(|| "Sans titre".into());
        let link = element_text(block, "link")
            .or_else(|| element_text(block, "guid"))
            .or_else(|| element_text(block, "id"))
            .unwrap_or_default();
        let summary = element_text(block, "content:encoded")
            .or_else(|| element_text(block, "description"))
            .or_else(|| element_text(block, "summary"))
            .or_else(|| element_text(block, "content"))
            .unwrap_or_default();
        let published = element_text(block, "pubdate")
            .or_else(|| element_text(block, "published"))
            .or_else(|| element_text(block, "updated"))
            .or_else(|| element_text(block, "dc:date"))
            .unwrap_or_default();
        let clean_title = clean_text(&title);
        if clean_title.is_empty() {
            continue;
        }
        let link = clean_text(&link);
        // Original `parseFeed` keeps a link only when it starts with "http" (`rss.ts:69`).
        let link = if link.starts_with("http") { link } else { String::new() };
        if items.iter().any(|i| (!link.is_empty() && i.link == link) || i.title == clean_title) {
            continue;
        }
        items.push(FeedItem {
            id: new_id("fi"),
            title: clean_title,
            link,
            summary: truncate_chars(&clean_text(&summary), EXCERPT_CHARS),
            published: clean_text(&published),
            status: Curation::AQualifier,
            score: 0,
            note: String::new(),
            added_at: now_ms(),
        });
    }
    let title = clean_text(&title);
    ParsedFeed { title: if title.is_empty() { "Flux RSS".into() } else { title }, items }
}

/// Original `parseJsonFeed` (`rss.ts:80-96`): an `items` array is required, the entry limit and
/// excerpt length are the same as the XML reader, and the feed title falls back to "Flux RSS".
fn parse_json_feed(body: &str) -> Result<ParsedFeed, String> {
    let root = JsonReader::new(body).document().map_err(|_| "Flux illisible".to_string())?;
    let list = root.get("items").and_then(Json::as_array).ok_or_else(|| "Réponse inattendue".to_string())?;
    let feed_title = root
        .get("feed")
        .and_then(|feed| feed.get("title"))
        .or_else(|| root.get("title"))
        .and_then(Json::as_str)
        .unwrap_or("");
    let mut items: Vec<FeedItem> = Vec::new();
    for entry in list.iter().take(MAX_ENTRIES) {
        let title = clean_text(entry.get("title").and_then(Json::as_str).unwrap_or(""));
        let title = if title.is_empty() { "Sans titre".to_string() } else { title };
        let link = clean_text(entry.get("link").and_then(Json::as_str).unwrap_or(""));
        let link = if link.starts_with("http") { link } else { String::new() };
        let summary = entry
            .get("description")
            .or_else(|| entry.get("summary"))
            .or_else(|| entry.get("content_text"))
            .and_then(Json::as_str)
            .unwrap_or("");
        let published = entry
            .get("pubDate")
            .or_else(|| entry.get("date_published"))
            .and_then(Json::as_str)
            .unwrap_or("");
        if items.iter().any(|item| (!link.is_empty() && item.link == link) || item.title == title) {
            continue;
        }
        items.push(FeedItem {
            id: new_id("fi"),
            title,
            link,
            summary: truncate_chars(&clean_text(summary), EXCERPT_CHARS),
            published: clean_text(published),
            status: Curation::AQualifier,
            score: 0,
            note: String::new(),
            added_at: now_ms(),
        });
    }
    let title = clean_text(feed_title);
    Ok(ParsedFeed { title: if title.is_empty() { "Flux RSS".into() } else { title }, items })
}

/// A small strict JSON reader, enough for a JSON Feed document (`items`, `feed.title`).
/// Depth is bounded so a hostile document cannot exhaust the stack.
#[allow(dead_code)]
#[derive(Debug)]
enum Json {
    Null,
    Bool(bool),
    Number(f64),
    String(String),
    Array(Vec<Json>),
    Object(Vec<(String, Json)>),
}

impl Json {
    fn get(&self, key: &str) -> Option<&Json> {
        match self {
            Json::Object(entries) => entries.iter().find(|(name, _)| name == key).map(|(_, value)| value),
            _ => None,
        }
    }

    fn as_str(&self) -> Option<&str> {
        match self {
            Json::String(value) => Some(value),
            _ => None,
        }
    }

    fn as_array(&self) -> Option<&[Json]> {
        match self {
            Json::Array(values) => Some(values),
            _ => None,
        }
    }
}

struct JsonReader<'a> {
    bytes: &'a [u8],
    pos: usize,
}

impl<'a> JsonReader<'a> {
    fn new(text: &'a str) -> Self {
        Self { bytes: text.as_bytes(), pos: 0 }
    }

    fn document(mut self) -> Result<Json, ()> {
        let value = self.value(0)?;
        self.skip_ws();
        if self.pos == self.bytes.len() {
            Ok(value)
        } else {
            Err(())
        }
    }

    fn value(&mut self, depth: usize) -> Result<Json, ()> {
        if depth > 64 {
            return Err(());
        }
        self.skip_ws();
        match *self.bytes.get(self.pos).ok_or(())? {
            b'{' => self.object(depth),
            b'[' => self.array(depth),
            b'"' => Ok(Json::String(self.string()?)),
            b't' => {
                self.literal(b"true")?;
                Ok(Json::Bool(true))
            }
            b'f' => {
                self.literal(b"false")?;
                Ok(Json::Bool(false))
            }
            b'n' => {
                self.literal(b"null")?;
                Ok(Json::Null)
            }
            b'-' | b'0'..=b'9' => self.number(),
            _ => Err(()),
        }
    }

    fn object(&mut self, depth: usize) -> Result<Json, ()> {
        self.pos += 1;
        let mut entries = Vec::new();
        self.skip_ws();
        if self.bytes.get(self.pos) == Some(&b'}') {
            self.pos += 1;
            return Ok(Json::Object(entries));
        }
        loop {
            self.skip_ws();
            let key = self.string()?;
            self.skip_ws();
            if self.bytes.get(self.pos) != Some(&b':') {
                return Err(());
            }
            self.pos += 1;
            let value = self.value(depth + 1)?;
            entries.push((key, value));
            self.skip_ws();
            match self.bytes.get(self.pos) {
                Some(b',') => self.pos += 1,
                Some(b'}') => {
                    self.pos += 1;
                    return Ok(Json::Object(entries));
                }
                _ => return Err(()),
            }
        }
    }

    fn array(&mut self, depth: usize) -> Result<Json, ()> {
        self.pos += 1;
        let mut values = Vec::new();
        self.skip_ws();
        if self.bytes.get(self.pos) == Some(&b']') {
            self.pos += 1;
            return Ok(Json::Array(values));
        }
        loop {
            values.push(self.value(depth + 1)?);
            self.skip_ws();
            match self.bytes.get(self.pos) {
                Some(b',') => self.pos += 1,
                Some(b']') => {
                    self.pos += 1;
                    return Ok(Json::Array(values));
                }
                _ => return Err(()),
            }
        }
    }

    fn string(&mut self) -> Result<String, ()> {
        if self.bytes.get(self.pos) != Some(&b'"') {
            return Err(());
        }
        self.pos += 1;
        let mut out: Vec<u8> = Vec::new();
        loop {
            let byte = *self.bytes.get(self.pos).ok_or(())?;
            self.pos += 1;
            match byte {
                b'"' => return String::from_utf8(out).map_err(|_| ()),
                b'\\' => {
                    let escape = *self.bytes.get(self.pos).ok_or(())?;
                    self.pos += 1;
                    match escape {
                        b'"' => out.push(b'"'),
                        b'\\' => out.push(b'\\'),
                        b'/' => out.push(b'/'),
                        b'b' => out.push(8),
                        b'f' => out.push(12),
                        b'n' => out.push(b'\n'),
                        b'r' => out.push(b'\r'),
                        b't' => out.push(b'\t'),
                        b'u' => {
                            let first = self.hex4()?;
                            let code = if (0xD800..=0xDBFF).contains(&first) {
                                if self.bytes.get(self.pos) == Some(&b'\\') && self.bytes.get(self.pos + 1) == Some(&b'u') {
                                    self.pos += 2;
                                    let second = self.hex4()?;
                                    if (0xDC00..=0xDFFF).contains(&second) {
                                        0x10000 + ((first - 0xD800) << 10) + (second - 0xDC00)
                                    } else {
                                        0xFFFD
                                    }
                                } else {
                                    0xFFFD
                                }
                            } else if (0xDC00..=0xDFFF).contains(&first) {
                                0xFFFD
                            } else {
                                first
                            };
                            let character = char::from_u32(code).unwrap_or('\u{FFFD}');
                            let mut buffer = [0u8; 4];
                            out.extend_from_slice(character.encode_utf8(&mut buffer).as_bytes());
                        }
                        _ => return Err(()),
                    }
                }
                0x00..=0x1f => return Err(()),
                _ => out.push(byte),
            }
        }
    }

    fn hex4(&mut self) -> Result<u32, ()> {
        let mut value = 0u32;
        for _ in 0..4 {
            let byte = *self.bytes.get(self.pos).ok_or(())?;
            self.pos += 1;
            value = value * 16 + (byte as char).to_digit(16).ok_or(())?;
        }
        Ok(value)
    }

    fn number(&mut self) -> Result<Json, ()> {
        let start = self.pos;
        if self.bytes.get(self.pos) == Some(&b'-') {
            self.pos += 1;
        }
        while matches!(self.bytes.get(self.pos), Some(b'0'..=b'9')) {
            self.pos += 1;
        }
        if self.bytes.get(self.pos) == Some(&b'.') {
            self.pos += 1;
            while matches!(self.bytes.get(self.pos), Some(b'0'..=b'9')) {
                self.pos += 1;
            }
        }
        if matches!(self.bytes.get(self.pos), Some(b'e' | b'E')) {
            self.pos += 1;
            if matches!(self.bytes.get(self.pos), Some(b'+' | b'-')) {
                self.pos += 1;
            }
            while matches!(self.bytes.get(self.pos), Some(b'0'..=b'9')) {
                self.pos += 1;
            }
        }
        let text = std::str::from_utf8(&self.bytes[start..self.pos]).map_err(|_| ())?;
        text.parse::<f64>().map(Json::Number).map_err(|_| ())
    }

    fn literal(&mut self, word: &[u8]) -> Result<(), ()> {
        if self.bytes.len() >= self.pos + word.len() && &self.bytes[self.pos..self.pos + word.len()] == word {
            self.pos += word.len();
            Ok(())
        } else {
            Err(())
        }
    }

    fn skip_ws(&mut self) {
        while matches!(self.bytes.get(self.pos), Some(b' ' | b'\t' | b'\r' | b'\n')) {
            self.pos += 1;
        }
    }
}

fn truncate_chars(s: &str, max: usize) -> String {
    if s.chars().count() <= max {
        s.to_string()
    } else {
        let mut out: String = s.chars().take(max.saturating_sub(1)).collect();
        out.push('…');
        out
    }
}

fn find_ci(hay: &str, needle: &str, from: usize) -> Option<usize> {
    if from > hay.len() {
        return None;
    }
    hay[from..].to_ascii_lowercase().find(&needle.to_ascii_lowercase()).map(|p| p + from)
}

fn element_blocks<'a>(xml: &'a str, tag: &str) -> Vec<&'a str> {
    let lower = xml.to_ascii_lowercase();
    let open = format!("<{tag}");
    let close = format!("</{tag}>");
    let mut out = Vec::new();
    let mut from = 0;
    while let Some(p) = lower[from..].find(&open) {
        let start = from + p;
        let after = start + open.len();
        let next = lower[after..].chars().next().unwrap_or('>');
        if !(next == '>' || next == ' ' || next == '\n' || next == '\r' || next == '\t') {
            from = after;
            continue;
        }
        let Some(gt_rel) = lower[after..].find('>') else { break };
        let gt = after + gt_rel;
        let Some(close_rel) = lower[gt + 1..].find(&close) else { break };
        let end = gt + 1 + close_rel;
        out.push(&xml[gt + 1..end]);
        from = end + close.len();
    }
    out
}

fn element_text(xml: &str, name: &str) -> Option<String> {
    let lower = xml.to_ascii_lowercase();
    let open = format!("<{name}");
    let close = format!("</{name}>");
    let mut from = 0;
    while let Some(p) = lower[from..].find(&open) {
        let start = from + p;
        let after = start + open.len();
        let next = lower[after..].chars().next().unwrap_or('>');
        if !(next == '>' || next == ' ' || next == '\n' || next == '\r' || next == '\t' || next == '/') {
            from = after;
            continue;
        }
        let Some(gt_rel) = lower[after..].find('>') else { return None };
        let gt = after + gt_rel;
        let open_tag = &xml[start..=gt];
        let self_closing = open_tag.trim_end().ends_with("/>");
        let href = attribute(open_tag, "href");
        if self_closing {
            return href;
        }
        let Some(close_rel) = lower[gt + 1..].find(&close) else { return href };
        let end = gt + 1 + close_rel;
        let inner = &xml[gt + 1..end];
        if inner.trim().is_empty() {
            return href;
        }
        return Some(strip_cdata(inner).to_string());
    }
    None
}

fn attribute(tag: &str, name: &str) -> Option<String> {
    let lower = tag.to_ascii_lowercase();
    let key = format!("{name}=");
    let p = lower.find(&key)?;
    let rest = tag[p + key.len()..].trim_start();
    let quote = rest.chars().next()?;
    if quote != '"' && quote != '\'' {
        return None;
    }
    let rest = &rest[1..];
    let end = rest.find(quote)?;
    Some(rest[..end].to_string())
}

fn strip_cdata(s: &str) -> &str {
    let t = s.trim();
    if let Some(inner) = t.strip_prefix("<![CDATA[") {
        inner.strip_suffix("]]>").unwrap_or(inner)
    } else {
        t
    }
}

fn clean_text(s: &str) -> String {
    let s = strip_cdata(s);
    let mut out = String::with_capacity(s.len());
    let mut in_tag = false;
    for c in s.chars() {
        match c {
            '<' => in_tag = true,
            '>' if in_tag => in_tag = false,
            _ if in_tag => {}
            _ => out.push(c),
        }
    }
    let out = decode_entities(&out);
    out.split_whitespace().collect::<Vec<_>>().join(" ")
}

fn decode_entities(s: &str) -> String {
    let mut out = String::with_capacity(s.len());
    let mut rest = s;
    while let Some(p) = rest.find('&') {
        out.push_str(&rest[..p]);
        let after = &rest[p..];
        let Some(semi) = after.find(';') else {
            out.push_str(after);
            return out;
        };
        let ent = &after[1..semi];
        let decoded = match ent {
            "amp" => Some('&'),
            "lt" => Some('<'),
            "gt" => Some('>'),
            "quot" => Some('"'),
            "apos" => Some('\''),
            "nbsp" => Some(' '),
            "hellip" => Some('…'),
            "mdash" => Some('—'),
            "ndash" => Some('–'),
            "rsquo" => Some('’'),
            "lsquo" => Some('‘'),
            "ldquo" => Some('“'),
            "rdquo" => Some('”'),
            _ => {
                if let Some(num) = ent.strip_prefix("#x").or_else(|| ent.strip_prefix("#X")) {
                    u32::from_str_radix(num, 16).ok().and_then(char::from_u32)
                } else if let Some(num) = ent.strip_prefix('#') {
                    num.parse::<u32>().ok().and_then(char::from_u32)
                } else {
                    None
                }
            }
        };
        if let Some(c) = decoded {
            out.push(c);
            rest = &after[semi + 1..];
        } else {
            out.push('&');
            rest = &after[1..];
        }
    }
    out.push_str(rest);
    out
}

// --- WinHTTP -------------------------------------------------------------------

#[cfg(windows)]
mod imp {
    use std::ffi::{c_void, OsStr};
    use std::os::windows::ffi::OsStrExt;
    use std::ptr;

    type H = *mut c_void;

    #[link(name = "winhttp")]
    extern "system" {
        fn WinHttpOpen(agent: *const u16, access: u32, proxy: *const u16, bypass: *const u16, flags: u32) -> H;
        fn WinHttpConnect(session: H, server: *const u16, port: u16, reserved: u32) -> H;
        fn WinHttpOpenRequest(connect: H, verb: *const u16, path: *const u16, version: *const u16, referrer: *const u16, accept: *const *const u16, flags: u32) -> H;
        fn WinHttpSetTimeouts(h: H, resolve: i32, connect: i32, send: i32, receive: i32) -> i32;
        fn WinHttpSendRequest(req: H, headers: *const u16, headers_len: u32, optional: *const c_void, optional_len: u32, total_len: u32, context: usize) -> i32;
        fn WinHttpReceiveResponse(req: H, reserved: *mut c_void) -> i32;
        fn WinHttpQueryHeaders(req: H, info: u32, name: *const u16, buffer: *mut c_void, len: *mut u32, index: *mut u32) -> i32;
        fn WinHttpQueryDataAvailable(req: H, available: *mut u32) -> i32;
        fn WinHttpReadData(req: H, buffer: *mut c_void, to_read: u32, read: *mut u32) -> i32;
        fn WinHttpSetOption(h: H, option: u32, buffer: *mut c_void, len: u32) -> i32;
        fn WinHttpCloseHandle(h: H) -> i32;
    }

    const FLAG_SECURE: u32 = 0x0080_0000;
    const QUERY_STATUS: u32 = 19;
    const QUERY_CONTENT_TYPE: u32 = 5;
    const QUERY_FLAG_NUMBER: u32 = 0x2000_0000;
    const OPTION_REDIRECT_POLICY: u32 = 110;

    struct Handles {
        session: H,
        connect: H,
        request: H,
    }

    impl Drop for Handles {
        fn drop(&mut self) {
            unsafe {
                if !self.request.is_null() {
                    WinHttpCloseHandle(self.request);
                }
                if !self.connect.is_null() {
                    WinHttpCloseHandle(self.connect);
                }
                if !self.session.is_null() {
                    WinHttpCloseHandle(self.session);
                }
            }
        }
    }

    fn wide(s: &str) -> Vec<u16> {
        OsStr::new(s).encode_wide().chain(std::iter::once(0)).collect()
    }

    fn split_url(url: &str) -> Result<(bool, String, u16, String), String> {
        let url = url.trim();
        if url.is_empty() {
            return Err("Adresse du flux vide.".into());
        }
        let (secure, rest) = if let Some(r) = url.strip_prefix("https://") {
            (true, r)
        } else if let Some(r) = url.strip_prefix("http://") {
            (false, r)
        } else {
            (true, url)
        };
        let rest = rest.split('#').next().unwrap_or(rest);
        let (authority, path) = match rest.find('/') {
            Some(p) => (&rest[..p], &rest[p..]),
            None => (rest, "/"),
        };
        let (host, port) = if let Some((h, p)) = authority.rsplit_once(':') {
            if !h.contains(':') && p.chars().all(|c| c.is_ascii_digit()) && !p.is_empty() {
                (h.to_string(), p.parse::<u16>().map_err(|_| "Port invalide".to_string())?)
            } else {
                (authority.to_string(), if secure { 443 } else { 80 })
            }
        } else {
            (authority.to_string(), if secure { 443 } else { 80 })
        };
        if host.is_empty() {
            return Err("Adresse du flux incomplète.".into());
        }
        let path = if path.is_empty() { "/".to_string() } else { path.to_string() };
        Ok((secure, host, port, path))
    }

    pub fn get(url: &str) -> Result<String, String> {
        // D'abord en direct (le proxy système peut intercepter même 127.0.0.1),
        // puis avec le proxy configuré si le direct échoue.
        match get_with_access(url, 1) {
            Ok(body) => Ok(body),
            Err(direct) => match get_with_access(url, 0) {
                Ok(body) => Ok(body),
                Err(proxy) => Err(format!("{direct} · proxy : {proxy}")),
            },
        }
    }

    fn get_with_access(url: &str, access: u32) -> Result<String, String> {
        let (secure, host, port, path) = split_url(url)?;
        // Original `fetchFeed` aborts after 7 s (`rss.ts:103-104`).
        let started = std::time::Instant::now();
        unsafe {
            let agent = wide("ProjetPlus/1.2 (veille RSS)");
            let session = WinHttpOpen(agent.as_ptr(), access, ptr::null(), ptr::null(), 0);
            if session.is_null() {
                return Err(format!("WinHTTP indisponible : {}", std::io::Error::last_os_error()));
            }
            WinHttpSetTimeouts(session, 3000, 3000, 3000, 7000);
            let mut handles = Handles { session, connect: ptr::null_mut(), request: ptr::null_mut() };
            let host_w = wide(&host);
            handles.connect = WinHttpConnect(session, host_w.as_ptr(), port, 0);
            if handles.connect.is_null() {
                return Err(format!("Connexion à {host} impossible : {}", std::io::Error::last_os_error()));
            }
            let verb = wide("GET");
            let path_w = wide(&path);
            handles.request = WinHttpOpenRequest(
                handles.connect,
                verb.as_ptr(),
                path_w.as_ptr(),
                ptr::null(),
                ptr::null(),
                ptr::null(),
                if secure { FLAG_SECURE } else { 0 },
            );
            if handles.request.is_null() {
                return Err(format!("Requête impossible : {}", std::io::Error::last_os_error()));
            }
            // Suivre les redirections (http -> https, ajout de slash, etc.).
            let mut policy: u32 = 2;
            WinHttpSetOption(handles.request, OPTION_REDIRECT_POLICY, &mut policy as *mut u32 as *mut c_void, 4);
            // Original `fetchFeed` sends this Accept header (`rss.ts:110-113`).
            let headers = wide(
                "Accept: application/rss+xml, application/atom+xml, application/xml, application/json, text/xml, */*\r\n",
            );
            if WinHttpSendRequest(
                handles.request,
                headers.as_ptr(),
                (headers.len() - 1) as u32,
                ptr::null(),
                0,
                0,
                0,
            ) == 0 {
                return Err(format!("Envoi impossible : {}", std::io::Error::last_os_error()));
            }
            if WinHttpReceiveResponse(handles.request, ptr::null_mut()) == 0 {
                return Err(format!("Pas de réponse de {host} : {}", std::io::Error::last_os_error()));
            }
            let mut status: u32 = 0;
            let mut status_len: u32 = 4;
            WinHttpQueryHeaders(
                handles.request,
                QUERY_STATUS | QUERY_FLAG_NUMBER,
                ptr::null(),
                &mut status as *mut u32 as *mut c_void,
                &mut status_len,
                ptr::null_mut(),
            );
            let mut ctype_buf = [0u16; 160];
            let mut ctype_len: u32 = (ctype_buf.len() * 2) as u32;
            WinHttpQueryHeaders(
                handles.request,
                QUERY_CONTENT_TYPE,
                ptr::null(),
                ctype_buf.as_mut_ptr() as *mut c_void,
                &mut ctype_len,
                ptr::null_mut(),
            );
            let ctype = String::from_utf16_lossy(&ctype_buf[..(ctype_len as usize / 2).min(ctype_buf.len())])
                .trim_matches('\0')
                .to_string();
            if !(200..300).contains(&status) {
                return Err(format!("Le flux a répondu HTTP {status}."));
            }
            let mut bytes: Vec<u8> = Vec::new();
            loop {
                if started.elapsed() > std::time::Duration::from_millis(7000) {
                    return Err("Le flux n'a pas répondu en 7 secondes.".into());
                }
                let mut available: u32 = 0;
                if WinHttpQueryDataAvailable(handles.request, &mut available) == 0 || available == 0 {
                    break;
                }
                let to_read = available.min(64 * 1024);
                let mut buf = vec![0u8; to_read as usize];
                let mut read: u32 = 0;
                if WinHttpReadData(handles.request, buf.as_mut_ptr() as *mut c_void, to_read, &mut read) == 0 || read == 0 {
                    break;
                }
                buf.truncate(read as usize);
                bytes.extend_from_slice(&buf);
                if bytes.len() > 8 * 1024 * 1024 {
                    return Err("Le flux dépasse 8 Mo.".into());
                }
            }
            Ok(decode(&bytes, &ctype))
        }
    }

    fn decode(bytes: &[u8], content_type: &str) -> String {
        if bytes.len() >= 2 && bytes[0] == 0xFF && bytes[1] == 0xFE {
            let units: Vec<u16> = bytes[2..].chunks_exact(2).map(|c| u16::from_le_bytes([c[0], c[1]])).collect();
            return String::from_utf16_lossy(&units);
        }
        if bytes.len() >= 2 && bytes[0] == 0xFE && bytes[1] == 0xFF {
            let units: Vec<u16> = bytes[2..].chunks_exact(2).map(|c| u16::from_be_bytes([c[0], c[1]])).collect();
            return String::from_utf16_lossy(&units);
        }
        let lower_ct = content_type.to_ascii_lowercase();
        let head = String::from_utf8_lossy(&bytes[..bytes.len().min(300)]).to_ascii_lowercase();
        let latin = lower_ct.contains("iso-8859-1")
            || lower_ct.contains("latin1")
            || lower_ct.contains("windows-1252")
            || head.contains("encoding=\"iso-8859-1\"")
            || head.contains("encoding=\"windows-1252\"");
        if latin {
            bytes.iter().map(|b| cp1252(*b)).collect()
        } else {
            String::from_utf8_lossy(bytes).to_string()
        }
    }

    fn cp1252(b: u8) -> char {
        match b {
            0x80 => '€',
            0x82 => '‚',
            0x83 => 'ƒ',
            0x84 => '„',
            0x85 => '…',
            0x86 => '†',
            0x87 => '‡',
            0x88 => 'ˆ',
            0x89 => '‰',
            0x8A => 'Š',
            0x8B => '‹',
            0x8C => 'Œ',
            0x8E => 'Ž',
            0x91 => '‘',
            0x92 => '’',
            0x93 => '“',
            0x94 => '”',
            0x95 => '•',
            0x96 => '–',
            0x97 => '—',
            0x98 => '˜',
            0x99 => '™',
            0x9A => 'š',
            0x9B => '›',
            0x9C => 'œ',
            0x9E => 'ž',
            0x9F => 'Ÿ',
            _ => char::from(b),
        }
    }
}

#[cfg(not(windows))]
mod imp {
    pub fn get(_url: &str) -> Result<String, String> {
        Err("La réception RSS est disponible sur Windows.".into())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_rss_2() {
        let xml = r#"<?xml version="1.0" encoding="UTF-8"?>
        <rss version="2.0"><channel><title>Mon flux</title>
        <item><title>Premier article</title><link>https://exemple.fr/a</link>
        <description><![CDATA[<p>Un <b>résumé</b> utile &amp; lisible.</p>]]></description>
        <pubDate>Mon, 24 Nov 2026 09:00:00 +0000</pubDate></item>
        <item><title>Deuxième article</title><link>https://exemple.fr/b</link>
        <description>Court.</description><pubDate>Tue, 25 Nov 2026 09:00:00 +0000</pubDate></item>
        </channel></rss>"#;
        let parsed = parse(xml).unwrap();
        assert_eq!(parsed.title, "Mon flux");
        assert_eq!(parsed.items.len(), 2);
        assert_eq!(parsed.items[0].title, "Premier article");
        assert_eq!(parsed.items[0].link, "https://exemple.fr/a");
        assert!(parsed.items[0].summary.contains("résumé"));
        assert!(!parsed.items[0].summary.contains('<'));
        assert_eq!(parsed.items[0].status, Curation::AQualifier);
    }

    #[test]
    fn parses_atom() {
        let xml = r#"<?xml version="1.0" encoding="utf-8"?>
        <feed xmlns="http://www.w3.org/2005/Atom"><title>Atom</title>
        <entry><title>Billet</title><link href="https://exemple.fr/atom"/><updated>2026-11-26T10:00:00Z</updated><summary>Un texte.</summary></entry>
        </feed>"#;
        let parsed = parse(xml).unwrap();
        assert_eq!(parsed.items.len(), 1);
        assert_eq!(parsed.items[0].link, "https://exemple.fr/atom");
        assert_eq!(parsed.items[0].published, "2026-11-26T10:00:00Z");
    }

    #[test]
    fn parses_json_feed_like_the_original() {
        let mut entries = String::new();
        for index in 0..45 {
            if index > 0 {
                entries.push(',');
            }
            let summary = "x".repeat(400);
            entries.push_str(&format!(
                "{{\"title\":\"Sujet {index}\",\"link\":\"https://exemple.fr/{index}\",\"description\":\"{summary}\",\"pubDate\":\"2026-11-24\"}}"
            ));
        }
        let json = format!("{{\"version\":\"https://jsonfeed.org/version/1.1\",\"title\":\"Mon flux JSON\",\"items\":[{entries}]}}");
        let parsed = parse(&json).unwrap();
        assert_eq!(parsed.title, "Mon flux JSON");
        assert_eq!(parsed.items.len(), MAX_ENTRIES);
        assert_eq!(parsed.items[39].link, "https://exemple.fr/39");
        assert_eq!(parsed.items[0].summary.chars().count(), EXCERPT_CHARS);
        assert_eq!(parsed.items[0].published, "2026-11-24");
        assert_eq!(parsed.items[0].status, Curation::AQualifier);
    }

    #[test]
    fn json_feed_fallbacks_and_safe_links() {
        let json = r#"{"items":[{"title":"","link":"javascript:alert(1)","description":"\u00e9t\u00e9"}]}"#;
        let parsed = parse(json).unwrap();
        assert_eq!(parsed.title, "Flux RSS");
        assert_eq!(parsed.items[0].title, "Sans titre");
        assert_eq!(parsed.items[0].link, "");
        assert_eq!(parsed.items[0].summary, "été");
    }

    #[test]
    fn invalid_bodies_are_reported() {
        assert_eq!(parse("   ").unwrap_err(), "Réponse vide");
        assert_eq!(parse("pas un flux").unwrap_err(), "Flux illisible");
        assert_eq!(parse(r#"{"items":"nope"}"#).unwrap_err(), "Réponse inattendue");
        assert_eq!(parse("{oops").unwrap_err(), "Flux illisible");
    }

    #[test]
    fn xml_links_stay_http_only() {
        let xml = r#"<rss><channel><title></title><item><title>A</title><link>/relatif</link></item></channel></rss>"#;
        let parsed = parse(xml).unwrap();
        assert_eq!(parsed.title, "Flux RSS");
        assert_eq!(parsed.items[0].link, "");
    }
}
