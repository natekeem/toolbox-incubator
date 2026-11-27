#!/usr/bin/env bash
set -euo pipefail
# 개발 머신에서 공식 원본을 수집하는 보조 스크립트입니다.
# 실제 적용 시 검토한 태그/커밋 SHA로 반드시 고정하십시오.
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
mkdir -p "$ROOT/upstreams"
cd "$ROOT/upstreams"
[[ -d folio ]] || git clone https://github.com/doktorigi/folio.git folio
[[ -d CyberChef ]] || git clone https://github.com/gchq/CyberChef.git CyberChef
[[ -d PairDrop ]] || git clone https://github.com/schlagmichdoch/PairDrop.git PairDrop
for repo in folio CyberChef PairDrop; do
  echo "==== $repo ===="
  git -C "$repo" rev-parse HEAD
  git -C "$repo" status --short
  echo
  echo "Pin and review the upstream SHA/license before integration."
done
