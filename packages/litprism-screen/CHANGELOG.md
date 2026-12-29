# Changelog

## [0.1.1] - Unreleased

- Retry every transient LLM failure (`is_transient`: 429/500/503, overload, connection errors, wrapped 429s) up to 6 times with jittered exponential backoff.
- Send a fixed seed (and temperature 0 where the provider allows it) for repeatable answers; Gemini 3.x keeps the default temperature.

## [0.1.0] - Unreleased

Initial release.
