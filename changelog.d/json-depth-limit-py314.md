### Fixed

- Enforced an explicit JSON nesting depth limit (`common.MAX_JSON_DEPTH`) in `community_glossary.validate_shared` and `review_webhooks.handle` so deeply nested payloads are rejected consistently on Python 3.14, and added Python 3.14 to the CI test matrix.
