#!/usr/bin/env bash
# Chart the higher of mccabe (radon) and cognitive (complexipy).
# No args: the tree. Paths: one line per function, highest score first.
set -euo pipefail

cd "$(dirname "$0")/.."
PATH="$PWD/.venv/bin:$PATH"

radon_rows() {
  radon cc -s --md "$@" | awk '
    /\.py/ {
      gsub(/ /, "")
      split($0, a, "|")
      split(a[5], ln, ":")
      print a[2] ":" ln[1], a[3], a[6] + 0
    }
  '
}

rows() {
  local cog cc
  cog="$(complexipy --plain --max-complexity-allowed 999 "$@")" || return $?
  cc="$(radon_rows "$@")" || return $?
  printf '%s\n%s\n' "$cog" "$cc" | awk '{
      path = $1
      sub(/:[0-9]+$/, "", path)
      name = $2
      gsub(/::/, ".", name)
      print path " " name "\t" ($NF + 0) "\t" $0
    }' \
    | sort -s -t $'\t' -k1,1 -k2,2nr \
    | awk -F '\t' '!seen[$1]++ { print $3 }'
}

chart() {
  awk '
    BEGIN {
      split("2 3 4 5 6 7 9 11 13 15 17 19 21 23 25 27 29 31", col)
      pipe = 8
      width = 31
    }
    function poke(s, col, text) {
      return substr(s, 1, col - 1) text substr(s, col + length(text))
    }
    function rows_of(n, p, r) {
      if (n < 1) return 0
      p = 2
      r = 1
      while (p < n) { p *= 2; r++ }
      return r
    }
    { s = $NF + 0
      if (s < 4) next
      if (s > 20) s = 21
      count[s]++
    }
    END {
      maxr = 0
      for (s = 4; s <= 21; s++) {
        h[s] = rows_of(count[s] + 0)
        if (h[s] > maxr) maxr = h[s]
      }
      blank = sprintf("%*s", width, "")
      for (r = maxr; r >= 1; r--) {
        row = blank
        for (s = 4; s <= 21; s++) {
          if (h[s] < r) continue
          row = poke(row, col[s - 3], s >= 15 ? "X" : "#")
        }
        print r poke(row, pipe, "|")
      }
      even = odd = blank
      odd = poke(odd, 1, "<")
      split("4 6 8 10 12 14 16 18 20", ev)
      split("5 7 9 11 13 15 17 19", od)
      for (i = 1; i <= 9; i++) even = poke(even, col[i * 2 - 1], ev[i])
      for (i = 1; i <= 8; i++) odd = poke(odd, col[i * 2], od[i])
      odd = poke(odd, col[18], "<")
      print " " poke(even, pipe, "|")
      print " " poke(odd, pipe, "|")
    }
  '
}

if [ "$#" -eq 0 ]; then
  data="$(rows src tests scripts examples)" || exit $?
  printf '%s\n' "$data" | chart
else
  data="$(rows "$@")" || exit $?
  printf '%s\n' "$data" | sort -k3,3nr
fi
