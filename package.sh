set -eu
R=runs/v1
git ls-files -z | xargs -0 sha256sum > "$R/manifest.tmp"
find data/v1 "$R" -type f ! -name '*.tmp' ! -name '*.log' ! -name '*.exit' ! -name manifest.sha256 ! -name '*.tar.gz*' -print0 | sort -z | xargs -0 sha256sum >> "$R/manifest.tmp"
mv "$R/manifest.tmp" "$R/manifest.sha256"
sha256sum --quiet -c "$R/manifest.sha256"
git ls-files -z > .local/code.list
tar czf "$R/demo.tar.gz.tmp" --null -T .local/code.list "$R"/{*.json,*.md,*.pt,*.yaml,*.sha256,*.freeze,*.csv,replay.html,comparison.png,first} data/v1/100/dry/{daily_enriched.parquet,hourly.parquet,mission.json,source/layout.json,none-45-12/sheet.png}
mv "$R/demo.tar.gz.tmp" "$R/demo.tar.gz"
tar tzf "$R/demo.tar.gz" >/dev/null
sha256sum "$R/demo.tar.gz" > "$R/demo.tar.gz.sha256"
