//! Daily rows per song (a sample, or rows the user pasted): one card per song with the call,
//! the daily listeners, the money and the social numbers.

use dioxus::prelude::*;

use crate::api::{Analysis, Song};
use crate::format::{change, count, money, percent, Trend};

/// A dataset of daily rows: a built-in sample, or rows the user pasted. Every sample is marked
/// as one, so its simulated numbers cannot be taken for a real song's.
#[component]
pub fn DatasetView(analysis: Analysis) -> Element {
    // Strongest outlook first; songs with no call yet go last.
    let mut songs = analysis.songs.clone();
    songs.sort_by(|a, b| {
        let chance = |song: &Song| song.call.as_ref().map(|call| call.probability).unwrap_or(-1.0);
        chance(b).total_cmp(&chance(a))
    });
    let is_sample = analysis.dataset.is_sample;

    rsx! {
        div { class: "glass panel first",
            if is_sample {
                span { class: "tag sample", "Sample data" }
                h2 { class: "song-title", "{analysis.dataset.name}" }
                p { class: "plain", "Every number below is simulated and the songs are made up. This is not your song." }
                p { "Paste a song link above to see real numbers." }
            } else {
                span { class: "tag real", "Your data" }
                h2 { class: "song-title", "{analysis.dataset.name}" }
                p { class: "num", "{analysis.dataset.songs} songs, {analysis.dataset.first_date} to {analysis.dataset.last_date}." }
            }
        }
        div { class: "tiles", style: "margin-top: 12px",
            TotalTiles { analysis: analysis.clone() }
        }
        for song in songs {
            SongCard { key: "{song.title}", song, is_sample }
        }
        p { class: "note", "{analysis.model.note}" }
        if let (Some(accuracy), Some(tested)) = (analysis.model.accuracy, analysis.model.songs_test) {
            p { class: "note num",
                "On {count(Some(tested))} simulated songs it had not seen, the model called {percent(accuracy)} correctly. "
                "That measures the simulation, not real releases."
            }
        }
    }
}

#[component]
fn TotalTiles(analysis: Analysis) -> Element {
    let totals = &analysis.totals;
    let basis = if totals.listeners_basis == "listeners" { "Daily listeners" } else { "Daily streams" };
    rsx! {
        div { class: "glass tile",
            div { class: "label", "Revenue" }
            div { class: "value num", "{money(totals.revenue_28)}" }
            div { class: "sub", "last 28 days" }
        }
        div { class: "glass tile",
            div { class: "label", "{basis}" }
            div { class: "value num", "{count(totals.listeners_7_avg)}" }
            div { class: "sub", "songs added up" }
        }
        div { class: "glass tile",
            div { class: "label", "Posts" }
            div { class: "value num", "{count(totals.posts_7)}" }
            div { class: "sub", "last 7 days" }
        }
    }
}

fn money_words(status: &str) -> &'static str {
    match status {
        "earning" => "earning",
        "small" => "earning a little",
        "not_earning" => "not earning",
        "profit" => "in profit",
        "loss" => "losing money",
        _ => "no revenue data",
    }
}

#[component]
fn SongCard(song: Song, is_sample: bool) -> Element {
    let tone = match &song.call {
        Some(call) if call.is_take_off() => "up",
        _ => "flat",
    };
    let by = match &song.artist {
        Some(artist) => format!("{artist} · {} days of data", song.days),
        None => format!("{} days of data", song.days),
    };
    let (listener_change, trend) = change(song.listeners.change_pct);
    let trend_class = match trend {
        Trend::Up => "sub up-text",
        Trend::Down => "sub down-text",
        _ => "sub",
    };
    let unit = if song.listeners.has_listeners { "Listeners / day" } else { "Streams / day" };
    let money_value = if song.money.has_revenue {
        money(song.money.net_28.or(song.money.revenue_28))
    } else {
        "–".to_string()
    };
    let money_sub = if song.money.has_revenue {
        format!("{} days · {}", song.money.span_days, money_words(&song.money.status))
    } else {
        "no revenue data".to_string()
    };
    let posts_sub = match song.social.per_post_7 {
        Some(per_post) => format!("{} reactions each", count(Some(per_post))),
        None if song.social.has_posts => "this week".to_string(),
        None => "no social data".to_string(),
    };

    rsx! {
        article { class: "glass song",
            div { class: "song-head",
                div {
                    h2 { "{song.title}" }
                    div { class: "by",
                        if is_sample {
                            span { class: "tag sample", "Sample" }
                            " "
                        }
                        "{by}"
                    }
                }
                if let Some(call) = &song.call {
                    div { class: "call {tone}", "{call.headline}" }
                } else {
                    div { class: "call flat", "No call yet" }
                }
            }

            if let Some(call) = &song.call {
                div { class: "meter",
                    div { class: "row",
                        span { "Chance of taking off in the next 28 days" }
                        strong { class: "num", "{percent(call.probability)}" }
                    }
                    div { class: "track",
                        div { class: "fill {tone}", width: "{call.probability * 100.0:.0}%" }
                    }
                }
            } else if let Some(reason) = &song.no_call_reason {
                p { class: "note", "{reason}" }
            }

            Spark {
                values: song.spark.clone(),
                tone: tone.to_string(),
                what: if song.listeners.has_listeners { "Daily listeners" } else { "Daily streams" },
            }

            div { class: "facts",
                div { class: "fact",
                    div { class: "label", "Money" }
                    div { class: "value num", "{money_value}" }
                    div { class: "sub", "{money_sub}" }
                }
                div { class: "fact",
                    div { class: "label", "{unit}" }
                    div { class: "value num", "{count(song.listeners.avg_7)}" }
                    div { class: "{trend_class} num", "{listener_change}" }
                }
                div { class: "fact",
                    div { class: "label", "Posts / week" }
                    div { class: "value num", "{count(song.social.posts_7)}" }
                    div { class: "sub num", "{posts_sub}" }
                }
            }

            if let Some(call) = &song.call {
                div { class: "why",
                    div { class: "label", "Why" }
                    ul {
                        for reason in call.reasons.iter() {
                            li { key: "{reason}", class: "num", "{reason}" }
                        }
                    }
                    if !call.against.is_empty() {
                        div { class: "label against", "Against that" }
                        ul {
                            for reason in call.against.iter() {
                                li { key: "{reason}", class: "num", "{reason}" }
                            }
                        }
                    }
                }
            }
        }
    }
}

/// The daily numbers as a small line chart, with the range it covers written underneath.
#[component]
pub fn Spark(values: Vec<Option<f64>>, tone: String, what: String) -> Element {
    let points: Vec<f64> = values.iter().map(|v| v.unwrap_or(0.0)).collect();
    if points.len() < 2 {
        return rsx! {};
    }
    const W: f64 = 300.0;
    const H: f64 = 54.0;
    const PAD: f64 = 3.0;
    let low = points.iter().cloned().fold(f64::INFINITY, f64::min);
    let high = points.iter().cloned().fold(f64::NEG_INFINITY, f64::max);
    let span = if high > low { high - low } else { 1.0 };
    let step = W / (points.len() - 1) as f64;
    let at = |i: usize, v: f64| (i as f64 * step, H - PAD - (v - low) / span * (H - 2.0 * PAD));

    let mut line = String::new();
    for (i, v) in points.iter().enumerate() {
        let (x, y) = at(i, *v);
        line.push_str(&format!("{}{x:.1},{y:.1} ", if i == 0 { "M" } else { "L" }));
    }
    let area = format!("{line}L{W:.1},{H:.1} L0,{H:.1} Z");

    rsx! {
        div { class: "spark {tone}",
            svg { view_box: "0 0 300 54", preserve_aspect_ratio: "none",
                path { d: "{area}", fill: "currentColor", opacity: "0.14" }
                path {
                    d: "{line}",
                    fill: "none",
                    stroke: "currentColor",
                    stroke_width: "2",
                    stroke_linejoin: "round",
                    stroke_linecap: "round",
                }
            }
            div { class: "caption num",
                span { "{what}, last {points.len()} days" }
                span { "{count(Some(low))} to {count(Some(high))}" }
            }
        }
    }
}
