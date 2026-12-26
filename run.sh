#!/bin/sh
cd "$(dirname "$0")"
while true; do
  .venv/bin/python app.py
  [ $? -eq 42 ] && break  # the Stop button
  sleep 5
done
