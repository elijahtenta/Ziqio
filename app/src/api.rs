//! Talking to Ziqio's backend: the shapes it sends back and the calls the app makes.

use std::sync::OnceLock;
use std::time::Duration;

use serde::de::DeserializeOwned;
use serde::{Deserialize, Serialize};

/// Where the backend runs. The iOS Simulator shares the Mac's network, so the Mac's own
/// loopback address works from inside the app. Set ZIQIO_BACKEND to point somewhere else.
pub fn backend() -> String {
    std::env::var("ZIQIO_BACKEND").unwrap_or_else(|_| "http://127.0.0.1:8787".to_string())
}

#[derive(Clone, Debug, PartialEq)]
pub enum ApiError {
    /// The backend could not be reached at all.
    Unreachable(String),
    /// The backend answered and said no; the text is its reason.
    Refused(String),
}

impl ApiError {
    pub fn text(&self) -> String {
        match self {
            ApiError::Unreachable(why) => format!(
                "I can't reach the Ziqio backend at {}. Start it on this Mac with run-backend.sh in the ziqio folder. ({why})",
                backend()
            ),
            ApiError::Refused(why) => why.clone(),
        }
    }
}

#[derive(Clone, Debug, Default, PartialEq, Deserialize)]
#[serde(default)]
pub struct Analysis {
    pub id: String,
    pub dataset: DatasetInfo,
    pub money_floor: f64,
    pub totals: Totals,
    pub songs: Vec<Song>,
    pub model: ModelInfo,
    pub read: Vec<String>,
    pub suggestions: Vec<String>,
    /// Present when the analysis is of one song loaded from its link.
    pub track: Option<Track>,
}

#[derive(Clone, Debug, Default, PartialEq, Deserialize)]
#[serde(default)]
pub struct DatasetInfo {
    pub name: String,
    pub is_sample: bool,
    /// "link" for a song from its link, "sample" for a built-in sample, "data" for pasted rows.
    pub kind: String,
    pub songs: u32,
    pub first_date: String,
    pub last_date: String,
    pub notes: Vec<String>,
    pub ignored_columns: Vec<String>,
}

#[derive(Clone, Debug, Default, PartialEq, Deserialize)]
#[serde(default)]
pub struct Totals {
    pub revenue_28: Option<f64>,
    pub listeners_7_avg: Option<f64>,
    pub listeners_basis: String,
    pub posts_7: Option<f64>,
}

#[derive(Clone, Debug, Default, PartialEq, Deserialize)]
#[serde(default)]
pub struct Song {
    pub title: String,
    pub artist: Option<String>,
    pub days: u32,
    pub listeners: Listeners,
    pub money: Money,
    pub social: Social,
    pub call: Option<Call>,
    pub no_call_reason: Option<String>,
    pub spark: Vec<Option<f64>>,
}

#[derive(Clone, Debug, Default, PartialEq, Deserialize)]
#[serde(default)]
pub struct Listeners {
    pub has_listeners: bool,
    pub avg_7: Option<f64>,
    pub change_pct: Option<f64>,
}

#[derive(Clone, Debug, Default, PartialEq, Deserialize)]
#[serde(default)]
pub struct Money {
    pub has_revenue: bool,
    pub span_days: u32,
    pub revenue_28: Option<f64>,
    pub net_28: Option<f64>,
    pub status: String,
}

#[derive(Clone, Debug, Default, PartialEq, Deserialize)]
#[serde(default)]
pub struct Social {
    pub has_posts: bool,
    pub posts_7: Option<f64>,
    pub per_post_7: Option<f64>,
}

#[derive(Clone, Debug, Default, PartialEq, Deserialize)]
#[serde(default)]
pub struct Call {
    pub label: String,
    pub probability: f64,
    pub headline: String,
    pub reasons: Vec<String>,
    pub against: Vec<String>,
}

impl Call {
    pub fn is_take_off(&self) -> bool {
        self.label == "take_off"
    }
}

#[derive(Clone, Debug, Default, PartialEq, Deserialize)]
#[serde(default)]
pub struct ModelInfo {
    pub note: String,
    pub accuracy: Option<f64>,
    pub songs_test: Option<f64>,
}

#[derive(Clone, Debug, Default, PartialEq, Deserialize)]
#[serde(default)]
pub struct ChatReply {
    pub intent: String,
    pub answer: String,
    /// Set when the question held a song link: the song that link loaded.
    pub analysis: Option<Analysis>,
}

/// One song loaded from its link: the same song on each platform, with what is real, what is
/// estimated and what is not published.
#[derive(Clone, Debug, Default, PartialEq, Deserialize)]
#[serde(default)]
pub struct Track {
    pub track_id: i64,
    pub title: String,
    pub artist: String,
    pub release_date: String,
    pub service_name: String,
    pub url: String,
    pub checked_words: String,
    pub platforms: Vec<PlatformRow>,
    pub money: MoneySummary,
    pub rates: Vec<Rate>,
    pub tracking: Tracking,
    pub spotify: Option<Song>,
    pub call: Option<Call>,
    pub call_status: CallStatus,
    pub suggestions: Ideas,
    pub unavailable: Vec<Unavailable>,
    pub problems: Vec<String>,
}

#[derive(Clone, Debug, Default, PartialEq, Deserialize)]
#[serde(default)]
pub struct PlatformRow {
    pub platform: String,
    pub name: String,
    pub found: bool,
    pub match_words: String,
    pub item_title: String,
    pub item_by: String,
    pub streams: Option<f64>,
    pub streams_label: String,
    pub source_words: String,
    pub status: String,
    pub extra: Vec<Extra>,
    pub money: Option<RowMoney>,
    pub money_words: String,
    pub average_per_day: Option<f64>,
    pub published: Option<String>,
}

#[derive(Clone, Debug, Default, PartialEq, Deserialize)]
#[serde(default)]
pub struct Extra {
    pub name: String,
    pub value: f64,
}

#[derive(Clone, Debug, Default, PartialEq, Deserialize)]
#[serde(default)]
pub struct RowMoney {
    /// "actual" from the user's royalty report, or "estimate".
    pub kind: String,
}

#[derive(Clone, Debug, Default, PartialEq, Deserialize)]
#[serde(default)]
pub struct MoneySummary {
    pub actual_total: Option<f64>,
    pub actual_period: String,
    pub estimate_low: Option<f64>,
    pub estimate_high: Option<f64>,
    pub estimate_platforms: Vec<String>,
    pub note: String,
}

#[derive(Clone, Debug, Default, PartialEq, Deserialize)]
#[serde(default)]
pub struct Rate {
    pub platform: String,
    pub name: String,
    pub low: f64,
    pub high: f64,
}

#[derive(Clone, Debug, Default, PartialEq, Deserialize)]
#[serde(default)]
pub struct Tracking {
    pub message: String,
    pub series: Vec<Series>,
}

#[derive(Clone, Debug, Default, PartialEq, Deserialize)]
#[serde(default)]
pub struct Series {
    pub name: String,
    pub days: u32,
    pub daily: Vec<Day>,
    pub today_so_far: Option<f64>,
}

#[derive(Clone, Debug, Default, PartialEq, Deserialize)]
#[serde(default)]
pub struct Day {
    pub day: String,
    pub value: f64,
    pub averaged: bool,
}

#[derive(Clone, Debug, Default, PartialEq, Deserialize)]
#[serde(default)]
pub struct CallStatus {
    pub ready: bool,
    pub message: String,
    pub have_days: u32,
    pub need_days: u32,
}

#[derive(Clone, Debug, Default, PartialEq, Deserialize)]
#[serde(default)]
pub struct Ideas {
    pub growth: Vec<Idea>,
    pub promotion: Vec<Idea>,
    pub note: String,
}

#[derive(Clone, Debug, Default, PartialEq, Deserialize)]
#[serde(default)]
pub struct Idea {
    pub title: String,
    pub text: String,
    pub because: String,
}

#[derive(Clone, Debug, Default, PartialEq, Deserialize)]
#[serde(default)]
pub struct Unavailable {
    pub what: String,
    pub why: String,
}

/// A song loaded earlier, as listed on the Data tab.
#[derive(Clone, Debug, Default, PartialEq, Deserialize)]
#[serde(default)]
pub struct TrackListItem {
    pub track_id: i64,
    pub title: String,
    pub artist: String,
    pub service_name: String,
    pub checked_words: String,
}

#[derive(Serialize)]
struct SampleRequest<'a> {
    sample: &'a str,
}

#[derive(Serialize)]
struct LinkRequest<'a> {
    url: &'a str,
}

#[derive(Serialize)]
struct ImportRequest<'a> {
    data: &'a str,
    #[serde(skip_serializing_if = "Option::is_none")]
    track_id: Option<i64>,
    #[serde(skip_serializing_if = "Option::is_none")]
    name: Option<&'a str>,
}

#[derive(Serialize)]
struct RatesRequest {
    rates: std::collections::HashMap<String, [f64; 2]>,
    track_id: i64,
}

#[derive(Serialize)]
struct ChatRequest<'a> {
    question: &'a str,
    #[serde(skip_serializing_if = "Option::is_none")]
    analysis_id: Option<&'a str>,
}

fn client() -> &'static reqwest::Client {
    static CLIENT: OnceLock<reqwest::Client> = OnceLock::new();
    CLIENT.get_or_init(|| {
        // Reading a new song means opening several public pages one after another.
        reqwest::Client::builder()
            .timeout(Duration::from_secs(120))
            .build()
            .expect("an http client with a timeout")
    })
}

async fn read<T: DeserializeOwned>(sent: Result<reqwest::Response, reqwest::Error>) -> Result<T, ApiError> {
    let response = sent.map_err(|err| ApiError::Unreachable(err.to_string()))?;
    if response.status().is_success() {
        return response
            .json::<T>()
            .await
            .map_err(|err| ApiError::Refused(format!("The backend's reply could not be read: {err}")));
    }
    // The backend explains a refusal in "detail": a sentence, or a list of field problems.
    let status = response.status();
    let detail = response
        .json::<serde_json::Value>()
        .await
        .ok()
        .and_then(|body| match body.get("detail") {
            Some(serde_json::Value::String(text)) => Some(text.clone()),
            Some(other) => Some(other.to_string()),
            None => None,
        })
        .unwrap_or_else(|| format!("The backend answered with an error ({status})."));
    Err(ApiError::Refused(detail))
}

async fn post<B: Serialize, T: DeserializeOwned>(path: &str, body: &B) -> Result<T, ApiError> {
    read(client().post(format!("{}{}", backend(), path)).json(body).send().await).await
}

async fn get<T: DeserializeOwned>(path: &str) -> Result<T, ApiError> {
    read(client().get(format!("{}{}", backend(), path)).send().await).await
}

pub async fn sample(id: &str) -> Result<Analysis, ApiError> {
    post("/api/analyze", &SampleRequest { sample: id }).await
}

/// Reads a song from its link: who it is, where else it is, and its public numbers.
pub async fn link(url: &str) -> Result<Analysis, ApiError> {
    post("/api/link", &LinkRequest { url }).await
}

pub async fn tracks() -> Result<Vec<TrackListItem>, ApiError> {
    get("/api/tracks").await
}

pub async fn open_track(track_id: i64) -> Result<Analysis, ApiError> {
    post(&format!("/api/tracks/{track_id}/open"), &serde_json::json!({})).await
}

pub async fn remove_track(track_id: i64) -> Result<serde_json::Value, ApiError> {
    read(client().delete(format!("{}/api/tracks/{track_id}", backend())).send().await).await
}

/// Says which page is this song on one platform, by that page's link.
pub async fn set_platform(track_id: i64, url: &str) -> Result<Analysis, ApiError> {
    post(&format!("/api/tracks/{track_id}/platform"), &LinkRequest { url }).await
}

/// An export of the user's own: Spotify for Artists, a royalty report, or daily rows.
pub async fn import(data: &str, track_id: Option<i64>, name: &str) -> Result<Analysis, ApiError> {
    let name = name.trim();
    post("/api/import", &ImportRequest { data, track_id, name: if name.is_empty() { None } else { Some(name) } }).await
}

pub async fn set_rates(track_id: i64, rates: Vec<(String, f64, f64)>) -> Result<Analysis, ApiError> {
    let rates = rates.into_iter().map(|(platform, low, high)| (platform, [low, high])).collect();
    post("/api/rates", &RatesRequest { rates, track_id }).await
}

pub async fn ask(analysis_id: Option<&str>, question: &str) -> Result<ChatReply, ApiError> {
    post("/api/chat", &ChatRequest { question, analysis_id }).await
}
