FROM rust:1.89-slim-bookworm AS build
WORKDIR /src
COPY Cargo.toml Cargo.lock ./
COPY src ./src
ENV CARGO_BUILD_JOBS=2
RUN cargo test --locked && cargo build --locked --release

FROM debian:bookworm-slim
COPY --from=build /src/target/release/museum-retrieval /usr/local/bin/museum-retrieval
USER 10001:10001
EXPOSE 8080
ENTRYPOINT ["/usr/local/bin/museum-retrieval"]
