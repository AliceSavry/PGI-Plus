//! Civil-date helpers (no chrono dependency): French date parsing, ISO dates,
//! day arithmetic and "today" from the system clock.

use std::time::{SystemTime, UNIX_EPOCH};

#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord)]
pub struct Date {
    pub y: i32,
    pub m: u32,
    pub d: u32,
}

impl Date {
    pub fn new(y: i32, m: u32, d: u32) -> Option<Date> {
        if !(1..=12).contains(&m) || d < 1 || d > days_in_month(y, m) {
            return None;
        }
        Some(Date { y, m, d })
    }
    pub fn days(self) -> i64 {
        days_from_civil(self.y, self.m, self.d)
    }
    pub fn add_days(self, days: i64) -> Date {
        let (y, m, d) = civil_from_days(self.days() + days);
        Date { y, m, d }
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

/// Parse the four formats the workbook app accepts:
/// JJ/MM/AAAA, JJ-MM-AAAA, AAAA-MM-JJ, JJ.MM.AAAA.
pub fn parse_date(text: &str) -> Option<Date> {
    let t = text.trim();
    if t.is_empty() {
        return None;
    }
    let sep = t.chars().find(|c| matches!(c, '/' | '-' | '.'));
    let sep = sep?;
    let parts: Vec<&str> = t.split(sep).map(|p| p.trim()).collect();
    if parts.len() != 3 {
        return None;
    }
    let (y, m, d) = if parts[0].len() == 4 {
        (parts[0], parts[1], parts[2])
    } else {
        (parts[2], parts[1], parts[0])
    };
    if y.len() != 4 || m.is_empty() || d.is_empty() {
        return None;
    }
    if !y.chars().all(|c| c.is_ascii_digit())
        || !m.chars().all(|c| c.is_ascii_digit())
        || !d.chars().all(|c| c.is_ascii_digit())
    {
        return None;
    }
    let y: i32 = y.parse().ok()?;
    let m: u32 = m.parse().ok()?;
    let d: u32 = d.parse().ok()?;
    Date::new(y, m, d)
}

pub fn parse_iso(text: &str) -> Option<Date> {
    let t = text.trim();
    let date_part = t.split('T').next().unwrap_or(t);
    let mut it = date_part.split('-');
    let y: i32 = it.next()?.parse().ok()?;
    let m: u32 = it.next()?.parse().ok()?;
    let d: u32 = it.next()?.parse().ok()?;
    Date::new(y, m, d)
}

pub fn today() -> Date {
    let days = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs() as i64 / 86_400)
        .unwrap_or(0);
    let (y, m, d) = civil_from_days(days);
    Date { y, m, d }
}

pub fn today_fr() -> String {
    format_fr(today())
}

pub fn format_fr(d: Date) -> String {
    format!("{:02}/{:02}/{:04}", d.d, d.m, d.y)
}

pub fn format_iso(d: Date) -> String {
    format!("{:04}-{:02}-{:02}", d.y, d.m, d.d)
}

/// Parse either a French or ISO date, returning a canonical French string.
pub fn normalize_fr(text: &str) -> Option<String> {
    parse_date(text).map(format_fr)
}

pub fn days_between(a: Date, b: Date) -> i64 {
    b.days() - a.days()
}

pub fn add_days_fr(text: &str, days: i64) -> String {
    match parse_date(text) {
        Some(d) => format_fr(d.add_days(days)),
        None => String::new(),
    }
}

// Howard Hinnant's civil calendar algorithms.
fn days_from_civil(y: i32, m: u32, d: u32) -> i64 {
    let y = if m <= 2 { y - 1 } else { y } as i64;
    let era = if y >= 0 { y } else { y - 399 } / 400;
    let yoe = y - era * 400;
    let mp = ((m + 9) % 12) as i64;
    let doy = (153 * mp + 2) / 5 + d as i64 - 1;
    let doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    era * 146_097 + doe - 719_468
}

fn civil_from_days(z: i64) -> (i32, u32, u32) {
    let z = z + 719_468;
    let era = if z >= 0 { z } else { z - 146_096 } / 146_097;
    let doe = z - era * 146_097;
    let yoe = (doe - doe / 1460 + doe / 36_524 - doe / 146_096) / 365;
    let y = yoe + era * 400;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let d = (doy - (153 * mp + 2) / 5 + 1) as u32;
    let m = if mp < 10 { mp + 3 } else { mp - 9 } as u32;
    (if m <= 2 { y + 1 } else { y } as i32, m, d)
}

pub fn month_label(m: u32) -> &'static str {
    match m {
        1 => "janvier",
        2 => "février",
        3 => "mars",
        4 => "avril",
        5 => "mai",
        6 => "juin",
        7 => "juillet",
        8 => "août",
        9 => "septembre",
        10 => "octobre",
        11 => "novembre",
        _ => "décembre",
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn dates() {
        let d = parse_date("27/11/2026").unwrap();
        assert_eq!(format_iso(d), "2026-11-27");
        assert_eq!(format_fr(d.add_days(1)), "28/11/2026");
        assert_eq!(parse_date("2027-01-05").unwrap().m, 1);
        assert!(parse_date("6 mois").is_none());
    }
}
