### Fixed

- **Repair trigger ignores English contractions and possessives.** `glossary.name_suspect` no longer treats common contractions such as `It's`, `That's`, `You're`, `I'll`, `Let's`, `He's`, `We've`, `Don't`, `Aren't`, `Won't` and `Can't`, or possessives of English words and exact glossary names such as `Gyro's`, as unknown proper names. Apostrophe names such as `O'Brien` and possessives of unknown names such as `Zorblax's` are still flagged.
