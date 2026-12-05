//! Djanki search service: the Rust implementation of contract `search-v1`.
//!
//! The canonical corpus and cases live in `docs/contracts/search-v1.md` and
//! `apps/search/contracts/search-v1.json`. The in-memory index is fed by the
//! Django outbox sink (or a full rebuild push); this crate has no dependencies.

pub mod index;
pub mod json;
pub mod store;

pub use index::{Document, Hit, Index};
