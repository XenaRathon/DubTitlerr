### Fixed

- **A show with `#` or `?` in its name keeps its checked-lines record.** Such shows were published without one, so their human-checked lines were not recorded publicly (#520). An episode already published gets its record the next time it is rebuilt, or on the next export run if a saved verdict checks one of its lines. These shows can now be contributed to through the submission intake too.
