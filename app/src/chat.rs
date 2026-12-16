//! The conversation: Ziqio's read of the loaded data, then questions and answers about it.

use dioxus::prelude::*;

use crate::{AppState, Speaker};

const DEFAULT_QUESTIONS: [&str; 4] = [
    "How many streams on each platform?",
    "How much money has it made?",
    "How can it earn more?",
    "How do I promote it?",
];

#[component]
pub fn ChatPage() -> Element {
    let state = use_context::<AppState>();
    let messages = state.messages;
    let busy = state.busy;
    let words = state.busy_words;

    // Keep the newest message in view once the conversation is under way. The first message,
    // Ziqio's read, is long and is meant to be read from the top.
    use_effect(move || {
        if messages.read().len() > 1 || busy() {
            document::eval("const page = document.getElementById('thread-page'); if (page) page.scrollTop = page.scrollHeight;");
        }
    });

    let titles: Vec<String> = state
        .analysis
        .read()
        .as_ref()
        .map(|analysis| analysis.songs.iter().map(|song| song.title.clone()).collect())
        .unwrap_or_default();

    rsx! {
        div { id: "thread-page", class: "page chat",
            div { class: "thread",
                for (i, message) in messages.read().iter().enumerate() {
                    Bubble {
                        key: "{i}",
                        speaker: message.speaker,
                        text: message.text.clone(),
                        problem: message.problem,
                        titles: titles.clone(),
                    }
                }
                if busy() {
                    div { class: "glass thinking", "{words}" }
                }
            }
            p { class: "note",
                "Ziqio answers from the song or data that is loaded. Paste a song link here to load that song. It can't answer general questions."
            }
        }
        Composer {}
    }
}

/// One message. Blank lines split it into blocks; a line ending in a colon is a small heading;
/// a line that starts with a song's title has the title set in bold.
#[component]
fn Bubble(speaker: Speaker, text: String, problem: bool, titles: Vec<String>) -> Element {
    let who = match speaker {
        Speaker::Ziqio => "ziqio",
        Speaker::User => "user",
    };
    let extra = if problem { " problem" } else { "" };
    rsx! {
        div { class: "glass bubble {who}{extra}",
            for (b, block) in text.split("\n\n").enumerate() {
                div { key: "{b}", class: "block",
                    for (l, line) in block.lines().enumerate() {
                        Line { key: "{l}", line: line.to_string(), titles: titles.clone() }
                    }
                }
            }
        }
    }
}

#[component]
fn Line(line: String, titles: Vec<String>) -> Element {
    if line.ends_with(':') {
        return rsx! { p { class: "lead", "{line}" } };
    }
    if let Some((head, rest)) = line.split_once(": ") {
        if titles.iter().any(|title| title == head) {
            return rsx! { p { class: "num", strong { "{head}" } ": {rest}" } };
        }
    }
    rsx! { p { class: "num", "{line}" } }
}

/// Suggested questions and the box to type one in, floating over the thread.
#[component]
fn Composer() -> Element {
    let state = use_context::<AppState>();
    let mut draft = use_signal(String::new);
    let busy = state.busy;

    let suggestions: Vec<String> = state
        .analysis
        .read()
        .as_ref()
        .map(|analysis| analysis.suggestions.clone())
        .filter(|list| !list.is_empty())
        .unwrap_or_else(|| DEFAULT_QUESTIONS.iter().map(|q| q.to_string()).collect());

    let mut send = move || {
        let question = draft().trim().to_string();
        if question.is_empty() || busy() {
            return;
        }
        draft.set(String::new());
        state.ask.call(question);
    };

    rsx! {
        div { class: "composer",
            div { class: "chips",
                for question in suggestions {
                    button {
                        key: "{question}",
                        class: "glass chip-button",
                        disabled: busy(),
                        onclick: {
                            let question = question.clone();
                            move |_| state.ask.call(question.clone())
                        },
                        "{question}"
                    }
                }
            }
            form {
                class: "glass ask",
                onsubmit: move |event| {
                    event.prevent_default();
                    send();
                },
                input {
                    r#type: "text",
                    value: "{draft}",
                    placeholder: "Ask, or paste a song link",
                    autocomplete: "off",
                    "enterkeyhint": "send",
                    "aria-label": "Your question",
                    oninput: move |event| draft.set(event.value()),
                }
                button {
                    class: "send",
                    r#type: "submit",
                    disabled: busy() || draft().trim().is_empty(),
                    "aria-label": "Send",
                    "↑"
                }
            }
        }
    }
}
