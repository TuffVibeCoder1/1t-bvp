#!/bin/sh
cd "$(dirname "$0")"
py=.venv/bin/python
[ -x "$py" ] || py=python3
while true; do
  "$py" app.py
  [ $? -eq 42 ] && break  # the Stop button
  sleep 5
done
