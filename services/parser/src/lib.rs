//! Djanki wikitext parser: the Rust implementation of contract `parse-v1`.
//!
//! The contract and canonical cases live in `docs/contracts/parse-v1.md` and
//! `apps/parser/contracts/parse-v1.json`. This crate intentionally has no
//! dependencies so the service builds in constrained environments and its
//! supply-chain surface stays empty.

pub mod json;
pub mod markdown;
pub mod parser;
pub mod render;

pub use markdown::render_markdown;
pub use parser::{parse, ParsedWikitext};
pub use render::render_html;
