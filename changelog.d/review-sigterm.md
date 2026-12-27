### Fixed

- **The review server stops on SIGTERM instead of holding the container to its grace period (#311).** The container supervisor sends the review server SIGTERM on a stop; the server now stops accepting connections, lets a write already in its handler finish (bounded at 10 seconds), does not wait for idle or long-lived read connections, and exits 0. The supervisor waits for that exit before PID 1 finishes, so an in-flight review write is not cut off.
