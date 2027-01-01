### Fixed

- **The publisher no longer treats a hidden folder as a show (#276).** A folder whose name starts with a dot and has no `{tvdb-<digits>}` tag, such as a recycle bin, is not listed or published by the scheduled run or the backfill, whether it is at the top of the library or inside a show. A show whose name starts with a dot, such as the `.hack` series, is published when its folder carries the tag.
