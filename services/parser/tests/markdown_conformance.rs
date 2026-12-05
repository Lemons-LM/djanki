//! Runs the checked-in markdown-v1 cases against the Rust renderer.

use std::collections::BTreeMap;

use djanki_parser::json::{self, Json};
use djanki_parser::markdown::{parse_markdown, render_markdown};

const FIXTURE: &str = include_str!("../../../apps/parser/contracts/markdown-v1.json");

const FACTS_FIXTURE: &str = include_str!("../../../apps/parser/contracts/parse-markdown-v1.json");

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

fn strings(value: &Json) -> Vec<String> {
    value
        .as_array()
        .expect("expected an array")
        .iter()
        .map(|item| item.as_str().expect("expected a string").to_string())
        .collect()
}

#[test]
fn rust_markdown_satisfies_parse_markdown_v1() {
    let contract = json::parse(FACTS_FIXTURE).expect("fixture must be valid JSON");
    assert_eq!(
        contract.get("contract").and_then(Json::as_str),
        Some("markdown-parser")
    );
    match contract.get("version") {
        Some(Json::Number(version)) => assert_eq!(*version, 1.0),
        other => panic!("version must be numeric, got {other:?}"),
    }
    let cases = contract
        .get("cases")
        .and_then(Json::as_array)
        .expect("cases array");
    for case in cases {
        let name = case.get("name").and_then(Json::as_str).unwrap();
        let markdown = case.get("markdown").and_then(Json::as_str).unwrap();
        let expected = case.get("expected").unwrap();
        let facts = parse_markdown(markdown);
        assert_eq!(
            facts.link_targets,
            strings(expected.get("link_targets").unwrap()),
            "{name}: link_targets"
        );
        assert_eq!(
            facts.template_targets,
            strings(expected.get("template_targets").unwrap()),
            "{name}: template_targets"
        );
        assert_eq!(
            facts.external_links,
            strings(expected.get("external_links").unwrap()),
            "{name}: external_links"
        );
        assert_eq!(
            facts.images,
            strings(expected.get("images").unwrap()),
            "{name}: images"
        );
    }
}
