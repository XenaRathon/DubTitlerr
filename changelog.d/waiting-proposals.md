### Fixed

- **A waiting correction no longer blocks its line for ever.** In the checked-lines record a
  pending proposal expires after 30 days, and one install can hold at most 16 waiting
  proposals (64 KiB) per episode, so it cannot fill the record.
