#!/bin/sh
cd "$(dirname "$0")"
while true; do
  .venv/bin/python app.py
  sleep 5
done
