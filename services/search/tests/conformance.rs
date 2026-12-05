//! Runs the checked-in search-v1 conformance cases against the Rust index.

use std::collections::BTreeMap;

use djanki_search::index::Index;
use djanki_search::json::{self, Json};

const FIXTURE: &str = include_str!("../../../apps/search/contracts/search-v1.json");

fn strings(value: &Json) -> Vec<String> {
    value
        .as_array()
        .expect("expected an array")
        .iter()
        .map(|item| item.as_str().expect("expected a string").to_string())
        .collect()
}

#[test]
fn rust_search_satisfies_search_v1() {
    let contract = json::parse(FIXTURE).expect("fixture must be valid JSON");
    assert_eq!(
        contract.get("contract").and_then(Json::as_str),
        Some("search")
    );
    match contract.get("version") {
        Some(Json::Number(version)) => assert_eq!(*version, 1.0),
        other => panic!("version must be numeric, got {other:?}"),
    }
    let corpus = contract
        .get("corpus")
        .and_then(Json::as_array)
        .expect("corpus array");
    let cases = contract
        .get("cases")
        .and_then(Json::as_array)
        .expect("cases array");

    for case in cases {
        let name = case.get("name").and_then(Json::as_str).unwrap();
        let query = case.get("query").and_then(Json::as_str).unwrap();
        let limit = case
            .get("limit")
            .and_then(|value| match value {
                Json::Number(number) => Some(*number as usize),
                _ => None,
            })
            .unwrap_or(20);
        let offset = case
            .get("offset")
            .and_then(|value| match value {
                Json::Number(number) => Some(*number as usize),
                _ => None,
            })
            .unwrap_or(0);

        let mut index = Index::new();
        let mut key_by_page_id: BTreeMap<u64, String> = BTreeMap::new();
        for entry in corpus {
            let key = entry.get("key").and_then(Json::as_str).unwrap();
            let title = entry.get("title").and_then(Json::as_str).unwrap();
            let text = entry.get("text").and_then(Json::as_str).unwrap();
            let properties = entry
                .get("properties")
                .map(json::compact)
                .unwrap_or_else(|| "{}".to_string());
            let page_id = index.index_anonymous(title.into(), text.into(), properties);
            key_by_page_id.insert(page_id, key.to_string());
        }

        let hits = index.search(query, limit, offset);
        let actual: Vec<String> = hits
            .iter()
            .filter_map(|hit| key_by_page_id.get(&hit.page_id).cloned())
            .collect();

        if let Some(expected) = case.get("expected_keys") {
            let expected = strings(expected);
            let mut actual_sorted = actual.clone();
            actual_sorted.sort();
            let mut expected_sorted = expected.clone();
            expected_sorted.sort();
            assert_eq!(actual_sorted, expected_sorted, "{name}: expected keys");
        }
        if let Some(max_results) = case.get("max_results").and_then(|value| match value {
            Json::Number(number) => Some(*number as usize),
            _ => None,
        }) {
            assert!(hits.len() <= max_results, "{name}: too many hits");
        }
        if case
            .get("snippet_contains_query")
            .and_then(Json::as_bool)
            .unwrap_or(false)
        {
            let needle = query.to_lowercase();
            for hit in &hits {
                assert!(
                    hit.snippet.to_lowercase().contains(&needle),
                    "{name}: snippet missing query: {:?}",
                    hit.snippet
                );
            }
        }
    }
}
