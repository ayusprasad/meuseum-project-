use axum::{
    Json, Router,
    extract::{DefaultBodyLimit, State},
    http::{HeaderMap, StatusCode, header::AUTHORIZATION},
    response::IntoResponse,
    routing::{get, post},
};
use deadpool_postgres::{Manager, ManagerConfig, Pool, RecyclingMethod};
use serde::{Deserialize, Serialize};
use std::{
    env,
    io::{Read, Write},
    net::TcpStream,
    sync::Arc,
    time::{Duration, Instant},
};
use tokio_postgres::NoTls;
use tracing::info;

const DEFAULT_LIMIT: i64 = 32;
const MAX_LIMIT: i64 = 64;
const MAX_ALLOWED: usize = 10_000;
const SEARCH_SQL: &str = r#"
WITH allowed AS (
    SELECT * FROM unnest($1::text[], $2::text[]) AS a(doc_id, sha256)
), terms AS MATERIALIZED (
    SELECT websearch_to_tsquery('simple',
        array_to_string(tsvector_to_array(to_tsvector('simple', $4)), ' OR ')) AS query
), corpus AS MATERIALIZED (
    SELECT c.chunk_id, c.doc_id, c.embedding <=> $3::text::vector AS distance,
           ts_rank_cd(c.tsv, (SELECT query FROM terms), 32) AS keyword
      FROM folder_chunks_v2 c
      JOIN folder_documents d USING (doc_id, folder_id)
      JOIN allowed a ON a.doc_id = c.doc_id AND a.sha256 = d.sha256
     WHERE c.folder_id = $5 AND c.folder_name = $6 AND d.embed_model = $7
), ranks AS (
    SELECT chunk_id, doc_id,
           1.0 / (60 + row_number() OVER (ORDER BY distance, chunk_id)) +
           CASE WHEN keyword > 0 THEN
               1.0 / (60 + row_number() OVER (ORDER BY keyword DESC, chunk_id))
               ELSE 0 END AS score
      FROM corpus
), candidates AS (
    SELECT chunk_id,
           score / (1.0 + 0.12 * (row_number() OVER (
               PARTITION BY doc_id ORDER BY score DESC, chunk_id
           ) - 1)::double precision) AS weight
      FROM ranks
     ORDER BY weight DESC, chunk_id LIMIT $8
)
SELECT c.folder_id, c.folder_name, c.doc_id, c.doc_name, c.page, c.chunk_index,
       c.text, d.sha256, c.language, c.section, c.parent_index
  FROM candidates x
  JOIN folder_chunks_v2 c USING (chunk_id)
  JOIN folder_documents d USING (doc_id, folder_id)
 WHERE c.folder_id = $5 AND c.folder_name = $6
 ORDER BY x.weight DESC, c.chunk_id
"#;

#[derive(Clone)]
struct AppState {
    pool: Pool,
    expected_model: String,
    dimensions: usize,
    token: Option<String>,
}

#[derive(Debug, Deserialize)]
struct SearchRequest {
    folder_id: String,
    folder_name: String,
    question: String,
    query_vector: Vec<f32>,
    approved: std::collections::BTreeMap<String, String>,
    embed_model: String,
    #[serde(default = "default_limit")]
    limit: i64,
}

fn default_limit() -> i64 {
    DEFAULT_LIMIT
}

#[derive(Debug, Serialize)]
struct Evidence {
    folder_id: String,
    folder_name: String,
    doc_id: String,
    doc_name: String,
    page: i32,
    chunk_index: i64,
    text: String,
    sha256: String,
    language: String,
    section: Option<String>,
    parent_index: i64,
}

#[derive(Serialize)]
struct SearchResponse {
    results: Vec<Evidence>,
    db_ms: f64,
}

#[derive(Serialize)]
struct ErrorResponse {
    error: &'static str,
}

fn error(status: StatusCode, message: &'static str) -> (StatusCode, Json<ErrorResponse>) {
    (status, Json(ErrorResponse { error: message }))
}

fn env_value(name: &str, fallback: &str) -> String {
    env::var(name).ok().filter(|value| !value.trim().is_empty()).unwrap_or_else(|| fallback.to_owned())
}

fn secret(name: &str) -> Result<Option<String>, Box<dyn std::error::Error>> {
    if let Ok(path) = env::var(format!("{name}_FILE")) {
        if path.trim().is_empty() {
            return Err(format!("{name}_FILE is set to an empty path").into());
        }
        let value = std::fs::read_to_string(path)?;
        let value = value.trim().to_owned();
        if value.is_empty() {
            return Err(format!("{name}_FILE contains an empty secret").into());
        }
        return Ok(Some(value));
    }
    Ok(env::var(name).ok().filter(|value| !value.is_empty()))
}

fn constant_time_equal(left: &[u8], right: &[u8]) -> bool {
    if left.len() != right.len() {
        return false;
    }
    left.iter().zip(right).fold(0u8, |difference, (a, b)| difference | (a ^ b)) == 0
}

fn validate_request(request: &SearchRequest, expected_model: &str, dimensions: usize) -> Result<(), &'static str> {
    if request.folder_id.is_empty() || request.folder_id.len() > 128 || request.folder_name.is_empty()
        || request.folder_name.len() > 100 || request.folder_name.contains('/') || request.folder_name.contains('\\')
    {
        return Err("invalid_collection_scope");
    }
    if request.question.trim().is_empty() || request.question.chars().count() > 4096 {
        return Err("invalid_question");
    }
    if request.embed_model != expected_model {
        return Err("embedding_model_mismatch");
    }
    if request.query_vector.len() != dimensions || request.query_vector.iter().any(|value| !value.is_finite())
        || request.query_vector.iter().all(|value| *value == 0.0) {
        return Err("invalid_query_vector");
    }
    if request.approved.is_empty() || request.approved.len() > MAX_ALLOWED {
        return Err("invalid_document_allowlist");
    }
    for (doc_id, sha256) in &request.approved {
        if doc_id.is_empty() || doc_id.len() > 64 || !doc_id.bytes().all(|byte| byte.is_ascii_alphanumeric())
            || sha256.len() != 64 || !sha256.bytes().all(|byte| byte.is_ascii_hexdigit())
        {
            return Err("invalid_document_allowlist");
        }
    }
    if !(1..=MAX_LIMIT).contains(&request.limit) {
        return Err("invalid_result_limit");
    }
    Ok(())
}

async fn health(State(state): State<Arc<AppState>>) -> impl IntoResponse {
    match tokio::time::timeout(Duration::from_secs(2), async {
        let client = state.pool.get().await.map_err(|_| ())?;
        client.query_one("SELECT 1", &[]).await.map_err(|_| ())?;
        Ok::<(), ()>(())
    }).await {
        Ok(Ok(())) => (StatusCode::OK, Json(serde_json::json!({"status":"ok"}))),
        _ => (StatusCode::SERVICE_UNAVAILABLE, Json(serde_json::json!({"status":"unavailable"}))),
    }
}

async fn retrieve(
    State(state): State<Arc<AppState>>,
    headers: HeaderMap,
    Json(request): Json<SearchRequest>,
) -> Result<Json<SearchResponse>, (StatusCode, Json<ErrorResponse>)> {
    if let Some(token) = &state.token {
        let supplied = headers.get(AUTHORIZATION).and_then(|value| value.to_str().ok()).unwrap_or("");
        let expected = format!("Bearer {token}");
        if !constant_time_equal(supplied.as_bytes(), expected.as_bytes()) {
            return Err(error(StatusCode::UNAUTHORIZED, "unauthorized"));
        }
    }
    validate_request(&request, &state.expected_model, state.dimensions)
        .map_err(|message| error(StatusCode::UNPROCESSABLE_ENTITY, message))?;

    let vector = format!("[{}]", request.query_vector.iter().map(|value| format!("{value:.9}")).collect::<Vec<_>>().join(","));
    let doc_ids: Vec<String> = request.approved.keys().cloned().collect();
    let hashes: Vec<String> = request.approved.values().cloned().collect();
    let started = Instant::now();
    let client = tokio::time::timeout(Duration::from_secs(2), state.pool.get())
        .await.map_err(|_| error(StatusCode::SERVICE_UNAVAILABLE, "database_pool_timeout"))?
        .map_err(|_| error(StatusCode::SERVICE_UNAVAILABLE, "database_unavailable"))?;
    // Let the index's parser tokenize the original question. Splitting it here
    // discards Indic vowel marks and destroys matches in both script families.
    let rows = tokio::time::timeout(Duration::from_secs(5), client.query(
        SEARCH_SQL,
        &[&doc_ids, &hashes, &vector, &request.question, &request.folder_id,
          &request.folder_name, &request.embed_model, &request.limit],
    )).await.map_err(|_| error(StatusCode::GATEWAY_TIMEOUT, "retrieval_timeout"))?
      .map_err(|failure| {
          tracing::error!(error = %failure, "Rust retrieval SQL failed");
          error(StatusCode::SERVICE_UNAVAILABLE, "retrieval_unavailable")
      })?;
    let results = rows.into_iter().map(|row| Evidence {
        folder_id: row.get(0),
        folder_name: row.get(1),
        doc_id: row.get(2),
        doc_name: row.get(3),
        page: row.get(4),
        chunk_index: row.get(5),
        text: row.get(6),
        sha256: row.get(7),
        language: row.get(8),
        section: row.get(9),
        parent_index: row.get(10),
    }).collect();
    Ok(Json(SearchResponse { results, db_ms: started.elapsed().as_secs_f64() * 1000.0 }))
}

fn healthcheck() -> std::io::Result<()> {
    let mut stream = TcpStream::connect_timeout(&"127.0.0.1:8080".parse().unwrap(), Duration::from_secs(1))?;
    stream.set_read_timeout(Some(Duration::from_secs(1)))?;
    stream.write_all(b"GET /health HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n")?;
    let mut response = String::new();
    stream.read_to_string(&mut response)?;
    if response.starts_with("HTTP/1.1 200") || response.starts_with("HTTP/1.0 200") {
        Ok(())
    } else {
        Err(std::io::Error::other("retrieval service is not healthy"))
    }
}

#[tokio::main]
async fn main() -> Result<(), Box<dyn std::error::Error>> {
    if env::args().nth(1).as_deref() == Some("--healthcheck") {
        return healthcheck().map_err(Into::into);
    }
    tracing_subscriber::fmt()
        .json()
        .with_env_filter(env::var("RUST_LOG").unwrap_or_else(|_| "museum_retrieval=info,tower_http=warn".into()))
        .init();

    let mut pg = tokio_postgres::Config::new();
    pg.connect_timeout(Duration::from_secs(2));
    pg.options("-c statement_timeout=4800 -c lock_timeout=1500");
    pg.host(&env_value("VECTOR_DB_HOST", "postgres"));
    pg.port(env_value("VECTOR_DB_PORT", "5432").parse()?);
    pg.dbname(&env_value("VECTOR_DB_NAME", "museum_vectors"));
    pg.user(&env_value("VECTOR_DB_USER", "museum_app"));
    if let Some(password) = secret("VECTOR_DB_PASSWORD")? {
        pg.password(password);
    }
    let pool_size = env_value("RETRIEVAL_POOL_SIZE", "16").parse::<usize>()?.clamp(2, 64);
    let manager = Manager::from_config(pg, NoTls, ManagerConfig { recycling_method: RecyclingMethod::Fast });
    let pool = Pool::builder(manager).max_size(pool_size).build()?;
    let client = tokio::time::timeout(Duration::from_secs(5), pool.get()).await??;
    client.query_one("SELECT 1", &[]).await?;
    drop(client);

    let state = Arc::new(AppState {
        pool,
        expected_model: env_value("EMBEDDING_MODEL", "bge-m3"),
        dimensions: env_value("EMBEDDING_DIMENSIONS", "1024").parse()?,
        token: secret("MUSEUM_RAG_TOKEN")?.or(secret("RAG_RETRIEVAL_TOKEN")?),
    });
    let app = Router::new()
        .route("/health", get(health))
        .route("/retrieve", post(retrieve))
        .layer(DefaultBodyLimit::max(4 * 1024 * 1024))
        .with_state(state);
    let listener = tokio::net::TcpListener::bind(env_value("RETRIEVAL_BIND", "0.0.0.0:8080")).await?;
    info!(address = %listener.local_addr()?, pool_size, "Rust retrieval service ready");
    axum::serve(listener, app).with_graceful_shutdown(async {
        #[cfg(unix)]
        {
            use tokio::signal::unix::{SignalKind, signal};
            let mut terminate = signal(SignalKind::terminate()).ok();
            tokio::select! {
                _ = tokio::signal::ctrl_c() => {}
                _ = async {
                    if let Some(ref mut sig) = terminate {
                        sig.recv().await;
                    } else {
                        std::future::pending::<()>().await;
                    }
                } => {}
            }
        }
        #[cfg(not(unix))]
        {
            let _ = tokio::signal::ctrl_c().await;
        }
    }).await?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::collections::BTreeMap;

    fn request() -> SearchRequest {
        SearchRequest {
            folder_id: "F-1".into(),
            folder_name: "shivaji_maharaj".into(),
            question: "शिवाजी महाराजांनी कोणता किल्ला जिंकला?".into(),
            query_vector: vec![0.1; 1024],
            approved: BTreeMap::from([("doc1".into(), "a".repeat(64))]),
            embed_model: "bge-m3".into(),
            limit: 32,
        }
    }

    #[test]
    fn accepts_multilingual_query_with_exact_source_allowlist() {
        assert!(validate_request(&request(), "bge-m3", 1024).is_ok());
    }

    #[test]
    fn rejects_invalid_vector_model_and_source_scope() {
        let mut input = request();
        input.query_vector.pop();
        assert_eq!(validate_request(&input, "bge-m3", 1024), Err("invalid_query_vector"));
        let input = request();
        assert_eq!(validate_request(&input, "qwen3-embedding:0.6b", 1024), Err("embedding_model_mismatch"));
        let mut input = request();
        input.approved.insert("../../other".into(), "b".repeat(64));
        assert_eq!(validate_request(&input, "bge-m3", 1024), Err("invalid_document_allowlist"));
    }

    #[test]
    fn rejects_zero_vector_for_cosine_search() {
        let mut input = request();
        input.query_vector.fill(0.0);
        assert_eq!(validate_request(&input, "bge-m3", 1024), Err("invalid_query_vector"));
    }

    #[test]
    fn token_comparison_requires_equal_length_and_content() {
        assert!(constant_time_equal(b"same", b"same"));
        assert!(!constant_time_equal(b"same", b"same!"));
        assert!(!constant_time_equal(b"same", b"else"));
    }
}
