//! Runs the checked-in markdown-v1 cases against the Rust renderer.

use std::collections::BTreeMap;

use djanki_parser::json::{self, Json};
use djanki_parser::markdown::render_markdown;

const FIXTURE: &str = include_str!("../../../apps/parser/contracts/markdown-v1.json");

#[test]
fn rust_markdown_satisfies_markdown_v1() {
    let contract = json::parse(FIXTURE).expect("fixture must be valid JSON");
    assert_eq!(
        contract.get("contract").and_then(Json::as_str),
        Some("markdown-renderer")
    );
    match contract.get("version") {
        Some(Json::Number(version)) => assert_eq!(*version, 1.0),
        other => panic!("version must be numeric, got {other:?}"),
    }
    let cases = contract
        .get("cases")
        .and_then(Json::as_array)
        .expect("cases array");
    let images = BTreeMap::new();
    for case in cases {
        let name = case.get("name").and_then(Json::as_str).unwrap();
        let markdown = case.get("markdown").and_then(Json::as_str).unwrap();
        let expected = case.get("html").and_then(Json::as_str).unwrap();
        assert_eq!(
            render_markdown(markdown, "/wiki/", &images),
            expected,
            "{name}"
        );
    }
}
