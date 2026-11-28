#!/bin/sh
# Führt die Pipeline in einer Schleife aus (Standard: alle 6 Stunden).
INTERVAL="${SCHEDULE_INTERVAL_SECONDS:-21600}"
PIPELINE="${PIPELINE:-pipelines/bundestag.yaml}"

while true; do
  echo "[scheduler] Lauf startet: $(date -Iseconds)"
  if dataplatform run "$PIPELINE" && dataplatform transform "$PIPELINE"; then
    echo "[scheduler] Lauf erfolgreich"
  else
    echo "[scheduler] Lauf fehlgeschlagen"
  fi
  echo "[scheduler] nächster Lauf in ${INTERVAL}s"
  sleep "$INTERVAL"
done
