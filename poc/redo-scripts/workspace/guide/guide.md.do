#!/bin/bash
# The guide: an introduction, then the help text of each command that ship has.
set -euo pipefail

redo-ifchange intro.md ../ship/commands.txt
cat intro.md
while read -r command; do
  redo-ifchange "../ship/$command.txt"
  cat "../ship/$command.txt"
done < ../ship/commands.txt
