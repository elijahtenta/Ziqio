//! The main screen: the box to paste a song link into, then that song's real numbers.
//!
//! The centre is one row per platform: the stream count where one is published or was imported,
//! where it came from and when, or a plain "not published". Money is the user's real royalty
//! figure where a report was imported and otherwise an estimate, always marked as one.

use dioxus::prelude::*;

use crate::api::{Idea, PlatformRow, Track};
use crate::format::{count, money, percent};
use crate::songs::{DatasetView, Spark};
use crate::{AppState, Load};

#[component]
pub fn SongPage() -> Element {
    let state = use_context::<AppState>();
    let analysis = state.analysis.read().clone();
    let busy = state.busy;
    let words = state.busy_words;

    rsx! {
        div { class: "page",
            LinkBox {}
            if busy() {
                div { class: "glass working", "{words}" }
            }
            match analysis {
                None => rsx! { Welcome {} },
                Some(analysis) => match analysis.track.clone() {
                    Some(track) => rsx! { TrackView { track, model_note: analysis.model.note.clone() } },
                    None => rsx! { DatasetView { analysis } },
                },
            }
        }
    }
}

/// Where a song's link goes. It is the first thing on the screen.
#[component]
fn LinkBox() -> Element {
    let state = use_context::<AppState>();
    let mut draft = use_signal(String::new);
    let busy = state.busy;
    let problem = state.load_problem.read().clone();

    rsx! {
        form {
            class: "glass linkbox",
            onsubmit: move |event| {
                event.prevent_default();
                let url = draft().trim().to_string();
                if !url.is_empty() && !busy() {
                    draft.set(String::new());
                    state.load.call(Load::Link(url));
                }
            },
            input {
                r#type: "url",
                value: "{draft}",
                placeholder: "Paste a song link",
                autocomplete: "off",
                "autocapitalize": "off",
                "autocorrect": "off",
                spellcheck: "false",
                "enterkeyhint": "go",
                "aria-label": "A link to a song",
                oninput: move |event| draft.set(event.value()),
            }
            button { class: "go", r#type: "submit", disabled: busy() || draft().trim().is_empty(), "Read" }
        }
        p { class: "hint", "YouTube, YouTube Music, Spotify, Apple Music, SoundCloud or Deezer. One song's link." }
        if let Some(problem) = problem {
            div { class: "problem-text", style: "padding: 0 10px", "{problem}" }
        }
    }
}

#[component]
fn Welcome() -> Element {
    let state = use_context::<AppState>();
    rsx! {
        div { class: "glass panel first",
            h2 { "Start with a song link" }
            p { class: "plain",
                "Ziqio reads the song's public pages and finds the same song on the other platforms. You get its real "
                "stream counts where a platform publishes them, what it has earned or an estimate of it, how its plays "
                "move day by day, and what could grow it."
            }
            p {
                "Nothing here is sample data unless you ask for a sample. Where a platform does not publish a number, "
                "Ziqio says so."
            }
            div { class: "buttons",
                button {
                    class: "glass button small",
                    disabled: (state.busy)(),
                    onclick: move |_| state.load.call(Load::Sample("catalog".to_string())),
                    "See a sample instead"
                }
            }
        }
    }
}

#[component]
fn TrackView(track: Track, model_note: String) -> Element {
    let by = if track.artist.is_empty() { String::new() } else { format!("by {}", track.artist) };
    let released = if track.release_date.is_empty() { String::new() } else { format!("Released {}. ", track.release_date) };
    let ideas = track.suggestions.clone();

    rsx! {
        div { class: "glass panel first",
            span { class: "tag real", "Real data" }
            h2 { class: "song-title", "{track.title}" }
            p { class: "plain", "{by}" }
            p { class: "num", "{released}Read from its {track.service_name} link, checked {track.checked_words}." }
            for problem in track.problems.iter() {
                p { key: "{problem}", class: "problem-text", "{problem}" }
            }
        }

        div { class: "glass panel",
            div { class: "label", "Streams by platform" }
            for row in track.platforms.iter() {
                Platform { key: "{row.platform}", row: row.clone() }
            }
        }

        MoneyCard { track: track.clone() }
        DailyCard { track: track.clone() }
        CallCard { track: track.clone(), model_note }

        IdeasCard { title: "Growth opportunities", lead: "Ways this song could earn more, from its own numbers. Suggestions, not predictions.", ideas: ideas.growth.clone(), empty: ideas.note.clone() }
        IdeasCard { title: "Promotion suggestions", lead: "Ways to widen its reach and make it connect, from its own numbers.", ideas: ideas.promotion.clone(), empty: ideas.note.clone() }

        CorrectCard {}
        RatesCard { track: track.clone() }

        div { class: "glass panel",
            div { class: "label", "What a link cannot give" }
            for item in track.unavailable.iter() {
                div { key: "{item.what}", class: "idea",
                    h3 { "{item.what}" }
                    p { "{item.why}" }
                }
            }
        }
    }
}

/// One platform's row: its count and where it came from, or why there is none; then the money.
#[component]
fn Platform(row: PlatformRow) -> Element {
    let match_class = match row.match_words.as_str() {
        "Possible match" => "tag warn",
        "" => "tag plain",
        _ => "tag plain",
    };
    let (money_tag, money_class) = match row.money.as_ref().map(|m| m.kind.as_str()) {
        Some("actual") => ("Actual", "tag real"),
        Some("estimate") => ("Estimate", "tag estimate"),
        _ => ("", ""),
    };
    // The words already begin "Estimate: " or "Actual: "; the tag says that, so the rest follows it.
    let money_text = row
        .money_words
        .strip_prefix("Estimate: ")
        .or_else(|| row.money_words.strip_prefix("Actual: "))
        .unwrap_or(&row.money_words)
        .to_string();
    let extras = row
        .extra
        .iter()
        .map(|x| format!("{} {}", count(Some(x.value)), x.name.to_lowercase()))
        .collect::<Vec<_>>()
        .join(" · ");
    let average = match (row.average_per_day, &row.published) {
        (Some(per_day), Some(published)) => format!(
            "About {} a day on average since {} (a lifetime average, not a daily count).",
            count(Some(per_day)),
            published
        ),
        _ => String::new(),
    };

    rsx! {
        div { class: "plat",
            div { class: "plat-top",
                span { class: "name", "{row.name}" }
                if !row.match_words.is_empty() {
                    span { class: "{match_class}", "{row.match_words}" }
                }
            }
            if let Some(streams) = row.streams {
                div { class: "plat-num num",
                    "{count(Some(streams))} "
                    small { "{row.streams_label}" }
                }
                div { class: "plat-line num", "{row.source_words}" }
                if !extras.is_empty() && row.streams_label != "streams" {
                    div { class: "plat-line num", "{extras}" }
                }
                if !average.is_empty() {
                    div { class: "plat-line num", "{average}" }
                }
            } else {
                div { class: "plat-line dark num", "{row.status}" }
            }
            if row.found && !row.item_title.is_empty() {
                div { class: "plat-line",
                    if row.match_words == "Possible match" {
                        "Check it is your song: "
                    }
                    "“{row.item_title}” by {row.item_by}"
                }
            }
            div { class: "plat-money num",
                if !money_tag.is_empty() {
                    span { class: "{money_class}", "{money_tag}" }
                }
                span { "{money_text}" }
            }
        }
    }
}

#[component]
fn MoneyCard(track: Track) -> Element {
    let m = &track.money;
    rsx! {
        div { class: "glass panel",
            div { class: "label", "Money" }
            if let Some(actual) = m.actual_total {
                div { class: "big num",
                    "{money(Some(actual))} "
                    span { class: "tag real", "Actual" }
                }
                p { class: "num", "From your royalty report, {m.actual_period}." }
            }
            if let (Some(low), Some(high)) = (m.estimate_low, m.estimate_high) {
                div { class: "big num",
                    "{money(Some(low))} to {money(Some(high))} "
                    span { class: "tag estimate", "Estimate" }
                }
                p { "For {m.estimate_platforms.join(\" and \")}, where there is a real count to work from. {m.note}" }
            }
            if m.actual_total.is_none() && m.estimate_low.is_none() {
                p { class: "plain", "No money figure. There is no stream count to base an estimate on, and no royalty report is loaded." }
            }
            if m.actual_total.is_none() {
                p { "What the song really earned is in your distributor's royalty report. Import it on the Data tab." }
            }
        }
    }
}

#[component]
fn DailyCard(track: Track) -> Element {
    rsx! {
        div { class: "glass panel",
            div { class: "label", "Plays per day" }
            p { class: "plain num", "{track.tracking.message}" }
            for series in track.tracking.series.iter() {
                div { key: "{series.name}",
                    if series.daily.len() >= 2 {
                        Spark {
                            values: series.daily.iter().map(|d| Some(d.value)).collect::<Vec<_>>(),
                            tone: "flat",
                            what: series.name.clone(),
                        }
                    }
                    if let Some(so_far) = series.today_so_far {
                        p { class: "num", "{series.name} so far today: {count(Some(so_far))}." }
                    }
                }
            }
            if let Some(spotify) = &track.spotify {
                p { class: "num",
                    "Spotify, from your export: {count(spotify.listeners.avg_7)} "
                    if spotify.listeners.has_listeners { "listeners" } else { "streams" }
                    " a day over its last 7 days."
                }
            } else {
                p { "Daily listeners are not published anywhere. They come from your Spotify for Artists export." }
            }
        }
    }
}

#[component]
fn CallCard(track: Track, model_note: String) -> Element {
    let status = &track.call_status;
    rsx! {
        div { class: "glass panel",
            div { class: "label", "Take off or stagnate" }
            if let Some(call) = &track.call {
                div { class: "meter",
                    div { class: "row",
                        strong { "{call.headline}" }
                        strong { class: "num", "{percent(call.probability)}" }
                    }
                    div { class: "track",
                        div {
                            class: if call.is_take_off() { "fill up" } else { "fill flat" },
                            width: "{call.probability * 100.0:.0}%",
                        }
                    }
                }
                p { class: "num", "Chance of taking off in the next 28 days. {status.message}" }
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
                p { class: "note", style: "padding: 0", "{model_note}" }
            } else {
                p { class: "plain num", "{status.message}" }
                div { class: "progress",
                    div { width: "{(status.have_days as f64 / status.need_days.max(1) as f64 * 100.0).min(100.0):.0}%" }
                }
                p { class: "num", "{status.have_days} of {status.need_days} days." }
            }
        }
    }
}

#[component]
fn IdeasCard(title: String, lead: String, ideas: Vec<Idea>, empty: String) -> Element {
    rsx! {
        div { class: "glass panel",
            div { class: "label", "{title}" }
            if ideas.is_empty() {
                p { class: "plain",
                    if empty.is_empty() {
                        "Nothing in this song's numbers points to one yet. More will come with tracked days and your exports."
                    } else {
                        "{empty}"
                    }
                }
            } else {
                p { "{lead}" }
                for idea in ideas.iter() {
                    div { key: "{idea.title}", class: "idea",
                        h3 { "{idea.title}" }
                        p { class: "plain num", "{idea.text}" }
                        div { class: "because num", "Based on: {idea.because}" }
                    }
                }
            }
        }
    }
}

/// Fixing a wrong or missing match: the right page's link replaces it.
#[component]
fn CorrectCard() -> Element {
    let state = use_context::<AppState>();
    let mut draft = use_signal(String::new);
    let busy = state.busy;
    rsx! {
        div { class: "glass panel",
            div { class: "label", "Wrong or missing match?" }
            p {
                "If a platform above shows a different song, or says it was not found, paste the right link for that "
                "platform here. Ziqio uses it for this song from then on."
            }
            form {
                onsubmit: move |event| {
                    event.prevent_default();
                    let url = draft().trim().to_string();
                    if !url.is_empty() && !busy() {
                        draft.set(String::new());
                        state.load.call(Load::Platform(url));
                    }
                },
                input {
                    class: "field",
                    r#type: "url",
                    value: "{draft}",
                    placeholder: "This song's link on that platform",
                    autocomplete: "off",
                    "autocapitalize": "off",
                    spellcheck: "false",
                    oninput: move |event| draft.set(event.value()),
                }
                div { class: "buttons",
                    button { class: "glass button small", r#type: "submit", disabled: busy() || draft().trim().is_empty(), "Use this link" }
                }
            }
        }
    }
}

/// The per-stream ranges behind the estimates, open to change.
#[component]
fn RatesCard(track: Track) -> Element {
    let state = use_context::<AppState>();
    let busy = state.busy;
    let mut drafts = use_signal(|| {
        track.rates.iter().map(|r| (r.platform.clone(), r.name.clone(), format!("{:.4}", r.low), format!("{:.4}", r.high))).collect::<Vec<_>>()
    });
    let mut problem = use_signal(|| None::<String>);

    rsx! {
        div { class: "glass panel",
            div { class: "label", "Rates behind the estimates" }
            p {
                "Dollars per stream, low and high. These are typical ranges reported in the industry, not any platform's "
                "official rates: no platform pays a fixed amount per stream. Change them to match your own statements."
            }
            div { class: "rates",
                div { class: "head", "Platform" }
                div { class: "head", "Low $" }
                div { class: "head", "High $" }
                for (i, (platform, name, low, high)) in drafts().into_iter().enumerate() {
                    div { key: "{platform}", class: "rate-row",
                        div { "{name}" }
                        input {
                            class: "field",
                            r#type: "text",
                            inputmode: "decimal",
                            value: "{low}",
                            "aria-label": "{name} low rate",
                            oninput: move |event| drafts.write()[i].2 = event.value(),
                        }
                        input {
                            class: "field",
                            r#type: "text",
                            inputmode: "decimal",
                            value: "{high}",
                            "aria-label": "{name} high rate",
                            oninput: move |event| drafts.write()[i].3 = event.value(),
                        }
                    }
                }
            }
            if let Some(problem) = problem() {
                div { class: "problem-text", "{problem}" }
            }
            div { class: "buttons",
                button {
                    class: "glass button small",
                    disabled: busy(),
                    onclick: move |_| {
                        let mut rates = Vec::new();
                        for (platform, name, low, high) in drafts() {
                            match (low.trim().parse::<f64>(), high.trim().parse::<f64>()) {
                                (Ok(low), Ok(high)) if low >= 0.0 && high >= low && high <= 1.0 => rates.push((platform, low, high)),
                                _ => {
                                    problem.set(Some(format!("{name}: enter two amounts in dollars, such as 0.003 and 0.005, low first.")));
                                    return;
                                }
                            }
                        }
                        problem.set(None);
                        state.load.call(Load::Rates(rates));
                    },
                    "Update the estimates"
                }
            }
        }
    }
}
