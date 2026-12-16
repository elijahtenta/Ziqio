//! The songs loaded so far, the user's own exports, and the built-in samples.

use dioxus::prelude::*;

use crate::api::backend;
use crate::{AppState, Link, Load};

#[component]
pub fn DataPage() -> Element {
    let state = use_context::<AppState>();
    let mut pasted = use_signal(String::new);
    let mut name = use_signal(String::new);
    let busy = state.busy;
    let analysis = state.analysis.read().clone();
    let tracks = state.tracks.read().clone();
    let problem = state.load_problem.read().clone();
    let open_song = analysis.as_ref().and_then(|a| a.track.as_ref().map(|t| t.title.clone()));
    let open_id = analysis.as_ref().and_then(|a| a.track.as_ref().map(|t| t.track_id));
    let link_words = match (state.link)() {
        Link::Connecting => "Connecting to the backend…".to_string(),
        Link::Online => format!("Connected to the backend at {}.", backend()),
        Link::Offline => format!("The backend at {} is not answering.", backend()),
    };

    rsx! {
        div { class: "page",
            div { class: "glass panel",
                div { class: "label", "Your songs" }
                if tracks.is_empty() {
                    p { class: "plain", "No song loaded yet. Paste a song link on the Song tab." }
                } else {
                    p { "Songs you loaded from a link. Ziqio reads their public counters again every few hours while the backend runs, which is what gives plays per day." }
                    for track in tracks {
                        div { key: "{track.track_id}", class: "item",
                            div { class: "what",
                                strong { "{track.title}" }
                                span { class: "num",
                                    "{track.artist} · from {track.service_name}"
                                    if !track.checked_words.is_empty() {
                                        " · checked {track.checked_words}"
                                    }
                                }
                            }
                            if open_id == Some(track.track_id) {
                                span { class: "tag real", "Open" }
                            } else {
                                button {
                                    class: "glass button small",
                                    disabled: busy(),
                                    onclick: move |_| state.load.call(Load::Track(track.track_id)),
                                    "Open"
                                }
                            }
                            button {
                                class: "glass button small",
                                disabled: busy(),
                                onclick: move |_| state.load.call(Load::Remove(track.track_id)),
                                "Remove"
                            }
                        }
                    }
                }
            }

            div { class: "glass panel",
                if let Some(song) = &open_song {
                    h2 { "Add your exports to {song}" }
                } else {
                    h2 { "Your exports" }
                }
                p {
                    "For what no public page shows. Open the file, copy all of it and paste it here. Ziqio tells the kind "
                    "from its column headings."
                }
                p { class: "plain", strong { "Spotify for Artists timeline" } }
                p {
                    "Real Spotify streams and daily listeners. Columns: "
                    code { "date" }
                    ", "
                    code { "streams" }
                    ", "
                    code { "listeners" }
                    ", "
                    code { "followers" }
                    "."
                }
                p { class: "plain", strong { "Distributor royalty report" } }
                p {
                    "What the song really earned, by store and month. It needs a month or date column and an earnings "
                    "column, and usually has a title and a store column (DistroKid and TuneCore reports work as they come)."
                    if open_song.is_none() {
                        " Load the song from its link first, so Ziqio knows which song's rows to read."
                    }
                }
                p { class: "plain", strong { "Daily rows per song" } }
                p {
                    "Your own table with "
                    code { "date" }
                    " and "
                    code { "streams" }
                    ", and optionally "
                    code { "song" }
                    ", "
                    code { "listeners" }
                    ", "
                    code { "revenue" }
                    ", "
                    code { "posts" }
                    ", "
                    code { "likes" }
                    ", "
                    code { "comments" }
                    ", "
                    code { "shares" }
                    ". This opens as its own data, separate from a linked song."
                }
                input {
                    class: "field",
                    r#type: "text",
                    value: "{name}",
                    placeholder: "A name for daily rows (optional)",
                    autocomplete: "off",
                    oninput: move |event| name.set(event.value()),
                }
                textarea {
                    class: "field",
                    value: "{pasted}",
                    placeholder: "date,listeners,streams,followers\n2026-11-01,800,1200,5000",
                    autocomplete: "off",
                    "autocapitalize": "off",
                    spellcheck: "false",
                    oninput: move |event| pasted.set(event.value()),
                }
                if let Some(problem) = &problem {
                    for (i, line) in problem.lines().enumerate() {
                        div { key: "{i}", class: "problem-text", "{line}" }
                    }
                }
                div { class: "buttons",
                    button {
                        class: "glass button primary",
                        disabled: busy() || pasted().trim().is_empty(),
                        onclick: move |_| state.load.call(Load::Import { data: pasted(), name: name() }),
                        if busy() { "Reading…" } else { "Import" }
                    }
                }
            }

            div { class: "glass panel",
                h2 {
                    "Samples "
                    span { class: "tag sample", "Simulated" }
                }
                p { "Made-up songs with simulated numbers, to see how Ziqio reads daily rows. They are never shown in answer to a link." }
                div { class: "buttons",
                    button {
                        class: "glass button small",
                        disabled: busy(),
                        onclick: move |_| state.load.call(Load::Sample("catalog".to_string())),
                        "Sample catalog"
                    }
                    button {
                        class: "glass button small",
                        disabled: busy(),
                        onclick: move |_| state.load.call(Load::Sample("single".to_string())),
                        "Sample single"
                    }
                }
            }
            p { class: "note", "{link_words}" }
            p { class: "note",
                "Links you paste are opened on the services' public pages from this Mac. Your exports stay on this Mac, in the ziqio folder."
            }
        }
    }
}
