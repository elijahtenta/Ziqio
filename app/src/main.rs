//! Ziqio's app. Paste a song's link and it shows the song's real numbers on each platform, what
//! it has earned or an estimate of it, and what could grow it; then ask about any of it. The
//! reading and analysis are done by the Python backend; this is the front end.

mod api;
mod chat;
mod data;
mod format;
mod song;
mod songs;

use dioxus::prelude::*;

use api::{Analysis, ApiError, TrackListItem};

const STYLE: Asset = asset!("/assets/main.css");

/// The page the app's web view starts from. `viewport-fit=cover` lets the backdrop and the glass
/// run under the status bar and the home indicator; the layout then keeps clear of them itself.
const INDEX: &str = r#"<!DOCTYPE html>
<html>
    <head>
        <title>Ziqio</title>
        <meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no, viewport-fit=cover" />
        <style>
            /* Until the stylesheet arrives, show the page colour and nothing unstyled. */
            html, body { background: #e6eefb; }
            @media (prefers-color-scheme: dark) { html, body { background: #0a1222; } }
            #main { visibility: hidden; }
        </style>
    </head>
    <body>
        <div id="main"></div>
    </body>
</html>"#;

const WELCOME: &str = "Nothing is loaded yet. Paste a link to one of your songs, on the Song tab or right here, and I will \
read its real numbers: streams on each platform, what it has earned or an estimate of it, and what could grow it.";

fn main() {
    let config = dioxus::mobile::Config::new()
        .with_custom_index(INDEX.to_string())
        .with_background_color((230, 238, 251, 255));
    dioxus::LaunchBuilder::new().with_cfg(config).launch(App);
}

/// By default the iOS web view keeps the page inside the safe areas and clips anything pinned
/// to the screen at the bottom one. Turning that adjustment off lets the backdrop and the glass
/// reach every edge; the stylesheet keeps the controls clear of the status bar and the home
/// indicator itself.
#[cfg(target_os = "ios")]
fn run_edge_to_edge() {
    use dioxus::mobile::wry::WebViewExtIOS;
    use objc2::rc::Retained;
    use objc2::runtime::AnyObject;

    const NEVER: isize = 2; // UIScrollViewContentInsetAdjustmentNever
    let webview = dioxus::mobile::window().webview.webview();
    unsafe {
        let scroll_view: Retained<AnyObject> = objc2::msg_send![&webview, scrollView];
        let _: () = objc2::msg_send![&scroll_view, setContentInsetAdjustmentBehavior: NEVER];
        // The web view sized its page before this ran; a layout pass makes it measure again.
        let _: () = objc2::msg_send![&webview, setNeedsLayout];
    }
}

#[cfg(not(target_os = "ios"))]
fn run_edge_to_edge() {}

#[derive(Clone, Copy, PartialEq)]
pub enum Tab {
    Song,
    Chat,
    Data,
}

#[derive(Clone, Copy, PartialEq)]
pub enum Speaker {
    Ziqio,
    User,
}

#[derive(Clone, PartialEq)]
pub struct Message {
    pub speaker: Speaker,
    pub text: String,
    pub problem: bool,
}

impl Message {
    fn ziqio(text: impl Into<String>) -> Self {
        Self { speaker: Speaker::Ziqio, text: text.into(), problem: false }
    }
    fn user(text: impl Into<String>) -> Self {
        Self { speaker: Speaker::User, text: text.into(), problem: false }
    }
    fn problem(text: impl Into<String>) -> Self {
        Self { speaker: Speaker::Ziqio, text: text.into(), problem: true }
    }
}

/// Whether the backend is answering.
#[derive(Clone, Copy, PartialEq)]
pub enum Link {
    Connecting,
    Online,
    Offline,
}

/// Something to load and show.
#[derive(Clone, PartialEq)]
pub enum Load {
    /// A song, from its link on any supported service.
    Link(String),
    /// A song loaded before, by its id.
    Track(i64),
    /// A link that says which page is the open song on one platform.
    Platform(String),
    /// An export of the user's own, or daily rows.
    Import { data: String, name: String },
    /// New per-stream ranges for the money estimates: (platform, low, high).
    Rates(Vec<(String, f64, f64)>),
    /// Forget a loaded song.
    Remove(i64),
    /// A built-in sample (simulated numbers).
    Sample(String),
}

/// What every screen shares.
#[derive(Clone, Copy)]
pub struct AppState {
    pub tab: Signal<Tab>,
    pub analysis: Signal<Option<Analysis>>,
    pub tracks: Signal<Vec<TrackListItem>>,
    pub messages: Signal<Vec<Message>>,
    pub busy: Signal<bool>,
    pub busy_words: Signal<String>,
    pub link: Signal<Link>,
    pub load_problem: Signal<Option<String>>,
    pub load: Callback<Load>,
    pub ask: Callback<String>,
}

/// Screenshots and checks can start the app on a given tab (ZIQIO_TAB=chat), with a song link
/// already pasted (ZIQIO_LINK), a sample open (ZIQIO_SAMPLE=catalog), a first question asked
/// (ZIQIO_ASK), or scrolled down (ZIQIO_SCROLL).
fn starting_tab() -> Tab {
    match std::env::var("ZIQIO_TAB").unwrap_or_default().as_str() {
        "chat" => Tab::Chat,
        "data" => Tab::Data,
        _ => Tab::Song,
    }
}

/// ZIQIO_SCROLL=900 scrolls the page that far down once it has loaded, so a screenshot can show
/// a part of it that is below the first screen.
fn scroll_for_a_screenshot() {
    if let Ok(Ok(pixels)) = std::env::var("ZIQIO_SCROLL").map(|text| text.parse::<u32>()) {
        document::eval(&format!(
            "setTimeout(() => {{ const page = document.querySelector('.page'); if (page) page.scrollTop = {pixels}; }}, 600);"
        ));
    }
}

fn looks_like_a_link(text: &str) -> bool {
    let text = text.to_lowercase();
    ["http", "spotify:", "youtu.be/", "youtube.com/", "spotify.com/", "apple.com/", "soundcloud.com/", "deezer.com/"]
        .iter()
        .any(|part| text.contains(part))
}

#[component]
fn App() -> Element {
    let mut tab = use_signal(starting_tab);
    let mut analysis = use_signal(|| None::<Analysis>);
    let mut tracks = use_signal(Vec::<TrackListItem>::new);
    let mut messages = use_signal(|| vec![Message::ziqio(WELCOME)]);
    let mut busy = use_signal(|| false);
    let mut busy_words = use_signal(String::new);
    let mut link = use_signal(|| Link::Connecting);
    let mut load_problem = use_signal(|| None::<String>);
    let mut asked_at_start = use_signal(|| false);

    let ask = use_callback(move |question: String| {
        let question = question.trim().to_string();
        if question.is_empty() {
            return;
        }
        messages.write().push(Message::user(question.clone()));
        let id = analysis.read().as_ref().map(|a| a.id.clone());
        spawn(async move {
            busy_words.set(if looks_like_a_link(&question) { "Reading the song's public pages…" } else { "Reading the numbers…" }.to_string());
            busy.set(true);
            match api::ask(id.as_deref(), &question).await {
                Ok(reply) => {
                    link.set(Link::Online);
                    if let Some(loaded) = reply.analysis {
                        // The question held a song link, and that song is now the one on screen.
                        analysis.set(Some(loaded));
                        if let Ok(list) = api::tracks().await {
                            tracks.set(list);
                        }
                    }
                    messages.write().push(Message::ziqio(reply.answer));
                }
                Err(err) => {
                    if matches!(err, ApiError::Unreachable(_)) {
                        link.set(Link::Offline);
                    }
                    messages.write().push(Message::problem(err.text()));
                }
            }
            busy.set(false);
        });
    });

    let load = use_callback(move |request: Load| {
        spawn(async move {
            load_problem.set(None);
            busy_words.set(match &request {
                Load::Link(_) | Load::Platform(_) => "Reading the song's public pages…",
                Load::Track(_) => "Reading its counters…",
                _ => "Reading the numbers…",
            }.to_string());
            busy.set(true);
            let open = analysis.read().as_ref().and_then(|a| a.track.as_ref().map(|t| t.track_id));
            let no_song = || Err(ApiError::Refused("Load a song from its link first.".to_string()));
            let result = match &request {
                Load::Link(url) => api::link(url).await,
                Load::Track(id) => api::open_track(*id).await,
                Load::Platform(url) => match open {
                    Some(id) => api::set_platform(id, url).await,
                    None => no_song(),
                },
                Load::Import { data, name } => api::import(data, open, name).await,
                Load::Rates(rates) => match open {
                    Some(id) => api::set_rates(id, rates.clone()).await,
                    None => no_song(),
                },
                Load::Sample(id) => api::sample(id).await,
                Load::Remove(id) => match api::remove_track(*id).await {
                    Ok(_) => {
                        if open == Some(*id) {
                            analysis.set(None);
                            messages.set(vec![Message::ziqio(WELCOME)]);
                        }
                        if let Ok(list) = api::tracks().await {
                            tracks.set(list);
                        }
                        busy.set(false);
                        return;
                    }
                    Err(err) => Err(err),
                },
            };
            match result {
                Ok(result) => {
                    link.set(Link::Online);
                    // What is loaded starts a new conversation, opened by Ziqio's read of it.
                    messages.set(vec![Message::ziqio(result.read.join("\n\n"))]);
                    analysis.set(Some(result));
                    scroll_for_a_screenshot();
                    if !asked_at_start() {
                        asked_at_start.set(true);
                        if let Ok(question) = std::env::var("ZIQIO_ASK") {
                            busy.set(false);
                            ask.call(question);
                            return;
                        }
                        if std::env::var("ZIQIO_TAB").is_err() {
                            tab.set(Tab::Song);
                        }
                    } else {
                        tab.set(Tab::Song);
                    }
                }
                Err(err) => {
                    if matches!(err, ApiError::Unreachable(_)) {
                        link.set(Link::Offline);
                    }
                    load_problem.set(Some(err.text()));
                }
            }
            if let Ok(list) = api::tracks().await {
                tracks.set(list);
            }
            busy.set(false);
        });
    });

    use_context_provider(|| AppState { tab, analysis, tracks, messages, busy, busy_words, link, load_problem, load, ask });
    use_hook(run_edge_to_edge);

    // Open with the song loaded last, if there is one. Nothing is shown that the user did not load:
    // with no song yet, the first screen is the box to paste a link into.
    use_effect(move || {
        spawn(async move {
            if let Ok(url) = std::env::var("ZIQIO_LINK") {
                load.call(Load::Link(url));
                return;
            }
            if let Ok(id) = std::env::var("ZIQIO_SAMPLE") {
                load.call(Load::Sample(id));
                return;
            }
            match api::tracks().await {
                Ok(list) => {
                    link.set(Link::Online);
                    let latest = list.first().map(|t| t.track_id);
                    tracks.set(list);
                    if let Some(id) = latest {
                        load.call(Load::Track(id));
                    }
                }
                Err(err) => {
                    if matches!(err, ApiError::Unreachable(_)) {
                        link.set(Link::Offline);
                    }
                    load_problem.set(Some(err.text()));
                }
            }
        });
    });

    // Keep the app's frame on the part of the screen that is visible. When the keyboard comes
    // up, iOS shrinks that part and may slide the page upwards; following it keeps the top bar
    // under the status bar and the question box just above the keyboard.
    use_effect(move || {
        document::eval(
            r#"
            const view = window.visualViewport;
            if (view) {
                const root = document.documentElement;
                const fit = () => {
                    const covered = Math.max(0, window.innerHeight - view.height);
                    root.style.setProperty('--view-top', view.offsetTop + 'px');
                    root.style.setProperty('--view-height', view.height + 'px');
                    root.style.setProperty('--safe-bottom', covered > 1 ? '0px' : 'env(safe-area-inset-bottom, 0px)');
                };
                view.addEventListener('resize', fit);
                view.addEventListener('scroll', fit);
                window.addEventListener('resize', fit);
                fit();
                setTimeout(fit, 300);
                setTimeout(fit, 1200);
            }
            "#,
        );
    });

    rsx! {
        document::Stylesheet { href: STYLE }

        // The opening screen: the app's name for a moment, then it fades away (see .opening in main.css).
        div { class: "opening", "Ziqio" }

        match tab() {
            Tab::Song => rsx! { song::SongPage {} },
            Tab::Chat => rsx! { chat::ChatPage {} },
            Tab::Data => rsx! { data::DataPage {} },
        }
        TopBar {}
    }
}

/// The floating bar at the top: the name, what is loaded, and the three tabs.
#[component]
fn TopBar() -> Element {
    let state = use_context::<AppState>();
    let mut tab = state.tab;
    let (dot, words) = match (state.link)() {
        Link::Connecting => ("dot", "Connecting"),
        Link::Online => ("dot on", "Connected"),
        Link::Offline => ("dot off", "Backend offline"),
    };
    let loaded = state.analysis.read().as_ref().map(|a| a.dataset.name.clone());
    let tabs = [(Tab::Song, "Song"), (Tab::Chat, "Chat"), (Tab::Data, "Data")];

    rsx! {
        header { class: "glass top",
            div { class: "brand",
                h1 { "Ziqio" }
                div { class: "loaded",
                    if let Some(name) = &loaded {
                        "{name}"
                    } else {
                        "Song stats analyst"
                    }
                }
                div { class: "status",
                    span { class: "{dot}" }
                    "{words}"
                }
            }
            nav { class: "tabs",
                for (which, label) in tabs {
                    button {
                        key: "{label}",
                        class: if tab() == which { "tab on" } else { "tab" },
                        onclick: move |_| tab.set(which),
                        "{label}"
                    }
                }
            }
        }
    }
}
