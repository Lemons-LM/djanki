//! Runs the checked-in parse-v1 conformance cases against the Rust parser.
//!
//! The fixture is embedded at compile time so the test works from any working
//! directory and cannot drift from the repository copy.

use djanki_parser::json::{self, Json};
use djanki_parser::parse;

const FIXTURE: &str = include_str!("../../../apps/parser/contracts/parse-v1.json");

fn strings(value: &Json) -> Vec<String> {
    value
        .as_array()
        .expect("expected an array")
        .iter()
        .map(|item| item.as_str().expect("expected a string").to_string())
        .collect()
}

fn optional_string(value: &Json) -> Option<String> {
    match value {
        Json::Null => None,
        Json::String(text) => Some(text.clone()),
        _ => panic!("expected a string or null"),
    }
}

#[test]
fn rust_parser_satisfies_parse_v1() {
    let contract = json::parse(FIXTURE).expect("fixture must be valid JSON");
    assert_eq!(
        contract.get("contract").and_then(Json::as_str),
        Some("wikitext-parser")
    );
    match contract.get("version") {
        Some(Json::Number(version)) => assert_eq!(*version, 1.0),
        other => panic!("version must be numeric, got {other:?}"),
    }
    let cases = contract
        .get("cases")
        .and_then(Json::as_array)
        .expect("cases array");
    assert!(cases.len() >= 10);

    for case in cases {
        let name = case.get("name").and_then(Json::as_str).unwrap();
        let wikitext = case.get("wikitext").and_then(Json::as_str).unwrap();
        let expected = case.get("expected").unwrap();
        let facts = parse(wikitext);

        assert_eq!(
            facts.redirect_target,
            optional_string(expected.get("redirect_target").unwrap()),
            "{name}: redirect_target"
        );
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
            facts.sections,
            strings(expected.get("sections").unwrap()),
            "{name}: sections"
        );
        assert_eq!(
            facts.categories,
            strings(expected.get("categories").unwrap()),
            "{name}: categories"
        );
        assert_eq!(
            facts.images,
            strings(expected.get("images").unwrap()),
            "{name}: images"
        );
        assert_eq!(
            facts.external_links,
            strings(expected.get("external_links").unwrap()),
            "{name}: external_links"
        );
    }
}

#[test]
fn redirect_and_namespace_prefixes_are_case_insensitive() {
    let facts = parse("#ReDiReCt: [[Foo]]");
    assert_eq!(facts.redirect_target.as_deref(), Some("Foo"));
    let facts = parse("[[cAtEgOrY:Science]] [[FILE:Photo.jpg]] [[image:Other.png]]");
    assert_eq!(facts.categories, vec!["Science"]);
    assert_eq!(facts.images, vec!["Photo.jpg", "Other.png"]);
}
