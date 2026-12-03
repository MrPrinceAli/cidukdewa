//! CidukDewa edge gateway (Rust + Axum).
//!
//! Sits in front of the FastAPI backend and provides:
//! - reverse proxying for all routes (API + JSON sign-in flow),
//! - a lightweight per-IP token-bucket rate limiter,
//! - health and upstream status endpoints,
//! - CORS for the Next.js frontend.
//!
//! It intentionally does no business logic: the FastAPI service stays the source
//! of truth for data and policy.

use std::collections::HashMap;
use std::net::SocketAddr;
use std::sync::Arc;
use std::time::{Duration, Instant};

use axum::body::Body;
use axum::extract::{ConnectInfo, Request, State};
use axum::http::{HeaderMap, HeaderName, HeaderValue, StatusCode};
use axum::response::{IntoResponse, Response};
use axum::routing::get;
use axum::Router;
use serde_json::json;
use std::sync::Mutex;
use tower_http::cors::{Any, CorsLayer};

#[derive(Clone)]
struct RateLimiter {
    max_requests: u32,
    window: Duration,
    buckets: Arc<Mutex<HashMap<String, (Instant, u32)>>>,
}

impl RateLimiter {
    fn new(max_requests: u32, window: Duration) -> Self {
        Self {
            max_requests,
            window,
            buckets: Arc::new(Mutex::new(HashMap::new())),
        }
    }

    fn allow(&self, key: &str) -> bool {
        let now = Instant::now();
        let mut map = self.buckets.lock().unwrap_or_else(|poisoned| poisoned.into_inner());
        // Drop expired windows so the map cannot grow without bound.
        if map.len() > 10_000 {
            let window = self.window;
            map.retain(|_, (start, _)| now.duration_since(*start) <= window);
        }
        let entry = map.entry(key.to_string()).or_insert((now, 0));
        if now.duration_since(entry.0) > self.window {
            *entry = (now, 0);
        }
        if entry.1 >= self.max_requests {
            return false;
        }
        entry.1 += 1;
        true
    }
}

struct AppState {
    upstream: String,
    client: reqwest::Client,
    limiter: RateLimiter,
}

fn is_hop_by_hop(name: &str) -> bool {
    matches!(
        name,
        "connection"
            | "keep-alive"
            | "proxy-authenticate"
            | "proxy-authorization"
            | "te"
            | "trailer"
            | "transfer-encoding"
            | "upgrade"
            | "host"
            | "content-length"
    )
}

async fn health() -> impl IntoResponse {
    axum::Json(json!({ "status": "ok", "service": "gateway" }))
}

async fn upstream_health(State(state): State<Arc<AppState>>) -> impl IntoResponse {
    let url = format!("{}/api/v1/health", state.upstream);
    match state.client.get(url).send().await {
        Ok(resp) => {
            let status = resp.status().as_u16();
            let body = resp.text().await.unwrap_or_default();
            (
                StatusCode::OK,
                axum::Json(json!({ "upstream_status": status, "body": body })),
            )
                .into_response()
        }
        Err(err) => (
            StatusCode::BAD_GATEWAY,
            axum::Json(json!({ "error": err.to_string() })),
        )
            .into_response(),
    }
}

async fn proxy(
    State(state): State<Arc<AppState>>,
    ConnectInfo(addr): ConnectInfo<SocketAddr>,
    req: Request,
) -> Response {
    if !state.limiter.allow(&addr.ip().to_string()) {
        return (StatusCode::TOO_MANY_REQUESTS, "rate limit terlampaui").into_response();
    }

    let method = req.method().clone();
    let uri = req.uri().clone();
    let req_headers = req.headers().clone();

    let body_bytes = match axum::body::to_bytes(req.into_body(), 10 * 1024 * 1024).await {
        Ok(bytes) => bytes,
        Err(_) => return (StatusCode::PAYLOAD_TOO_LARGE, "body terlalu besar").into_response(),
    };

    let path = uri.path();
    let query = uri
        .query()
        .map(|q| format!("?{q}"))
        .unwrap_or_default();
    let url = format!("{}{}{}", state.upstream, path, query);

    let reqwest_method = match reqwest::Method::from_bytes(method.as_str().as_bytes()) {
        Ok(m) => m,
        Err(_) => return (StatusCode::METHOD_NOT_ALLOWED, "method tidak didukung").into_response(),
    };

    let mut builder = state.client.request(reqwest_method, &url).body(body_bytes.to_vec());
    for (name, value) in req_headers.iter() {
        let lname = name.as_str().to_lowercase();
        if is_hop_by_hop(&lname) {
            continue;
        }
        builder = builder.header(name.as_str(), value.as_bytes());
    }

    match builder.send().await {
        Ok(resp) => {
            let status = StatusCode::from_u16(resp.status().as_u16()).unwrap_or(StatusCode::BAD_GATEWAY);
            let resp_headers: HeaderMap = resp.headers().clone();
            let bytes = resp.bytes().await.unwrap_or_default();

            let mut out = HeaderMap::new();
            for (name, value) in resp_headers.iter() {
                let lname = name.as_str().to_lowercase();
                if is_hop_by_hop(&lname) {
                    continue;
                }
                if let (Ok(hn), Ok(hv)) = (
                    HeaderName::from_bytes(name.as_str().as_bytes()),
                    HeaderValue::from_bytes(value.as_bytes()),
                ) {
                    // append, not insert: multiple Set-Cookie headers must all survive.
                    out.append(hn, hv);
                }
            }
            (status, out, Body::from(bytes)).into_response()
        }
        Err(err) => (
            StatusCode::BAD_GATEWAY,
            format!("upstream error: {err}"),
        )
            .into_response(),
    }
}

#[tokio::main]
async fn main() {
    tracing_subscriber::fmt()
        .with_env_filter(
            tracing_subscriber::EnvFilter::try_from_default_env()
                .unwrap_or_else(|_| "info".into()),
        )
        .init();

    let upstream = std::env::var("UPSTREAM_URL")
        .unwrap_or_else(|_| "http://localhost:8000".to_string())
        .trim_end_matches('/')
        .to_string();
    let port: u16 = std::env::var("GATEWAY_PORT")
        .ok()
        .and_then(|v| v.parse().ok())
        .unwrap_or(8080);
    let max_requests: u32 = std::env::var("GATEWAY_RATE_MAX")
        .ok()
        .and_then(|v| v.parse().ok())
        .unwrap_or(240);

    let state = Arc::new(AppState {
        upstream,
        client: reqwest::Client::builder()
            .timeout(Duration::from_secs(120))
            // A proxy must hand redirects (and their Set-Cookie headers) to the browser.
            .redirect(reqwest::redirect::Policy::none())
            .build()
            .expect("client"),
        limiter: RateLimiter::new(max_requests, Duration::from_secs(60)),
    });

    let cors = CorsLayer::new()
        .allow_origin(Any)
        .allow_methods(Any)
        .allow_headers(Any);

    let app = Router::new()
        .route("/health", get(health))
        .route("/gateway/upstream-health", get(upstream_health))
        .fallback(proxy)
        .layer(cors)
        .with_state(state);

    let addr = SocketAddr::from(([0, 0, 0, 0], port));
    let listener = tokio::net::TcpListener::bind(addr)
        .await
        .expect("bind gateway port");
    tracing::info!("CidukDewa gateway listening on {addr}");
    axum::serve(
        listener,
        app.into_make_service_with_connect_info::<SocketAddr>(),
    )
    .await
    .expect("serve");
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn limiter_blocks_after_max_and_isolates_keys() {
        let limiter = RateLimiter::new(2, Duration::from_secs(60));
        assert!(limiter.allow("a"));
        assert!(limiter.allow("a"));
        assert!(!limiter.allow("a"));
        assert!(limiter.allow("b"));
    }

    #[test]
    fn limiter_evicts_expired_entries() {
        let limiter = RateLimiter::new(5, Duration::from_millis(1));
        for i in 0..10_001 {
            limiter.allow(&format!("ip-{i}"));
        }
        std::thread::sleep(Duration::from_millis(5));
        limiter.allow("trigger");
        assert!(limiter.buckets.lock().unwrap().len() < 10);
    }

    #[test]
    fn hop_by_hop_headers_are_filtered() {
        assert!(is_hop_by_hop("connection"));
        assert!(!is_hop_by_hop("set-cookie"));
    }
}
