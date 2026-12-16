//! How numbers are written on screen.

/// A whole number with thousands separators: 12340 -> "12,340".
pub fn count(value: Option<f64>) -> String {
    let Some(value) = value else { return "–".to_string() };
    let rounded = value.round() as i64;
    let digits = rounded.abs().to_string();
    let mut out = String::new();
    for (i, ch) in digits.chars().enumerate() {
        if i > 0 && (digits.len() - i) % 3 == 0 {
            out.push(',');
        }
        out.push(ch);
    }
    if rounded < 0 {
        out.insert(0, '−');
    }
    out
}

/// Dollars: whole dollars from $100 up, cents below that.
pub fn money(value: Option<f64>) -> String {
    match value {
        None => "–".to_string(),
        Some(v) if v.abs() >= 100.0 => format!("${}", count(Some(v))),
        Some(v) if v < 0.0 => format!("−${:.2}", v.abs()),
        Some(v) => format!("${v:.2}"),
    }
}

#[derive(Clone, Copy, PartialEq)]
pub enum Trend {
    Up,
    Down,
    Level,
    Unknown,
}

/// A week-over-week change in percent, as words and a direction.
pub fn change(pct: Option<f64>) -> (String, Trend) {
    match pct {
        None => ("no earlier week".to_string(), Trend::Unknown),
        Some(p) if p.abs() < 3.0 => ("level on last week".to_string(), Trend::Level),
        Some(p) if p > 0.0 => (format!("+{p:.0}% on last week"), Trend::Up),
        Some(p) => (format!("−{:.0}% on last week", p.abs()), Trend::Down),
    }
}

pub fn percent(share: f64) -> String {
    format!("{:.0}%", share * 100.0)
}
