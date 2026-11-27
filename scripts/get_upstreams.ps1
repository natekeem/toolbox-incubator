$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Upstreams = Join-Path $Root "upstreams"
New-Item -ItemType Directory -Force -Path $Upstreams | Out-Null

$Repos = @(
  @{ Name = "folio";     Url = "https://github.com/doktorigi/folio.git";        Sha = "b366581f27953a18b057a15d7c3fb028011e8eb6" },
  @{ Name = "CyberChef"; Url = "https://github.com/gchq/CyberChef.git";         Sha = "f464d62c7c943cda9749a765932a7548ba9bfb16" },
  @{ Name = "PairDrop";  Url = "https://github.com/schlagmichdoch/PairDrop.git"; Sha = "372814cf19d13dcc77300b23f4ff9f638458bb42" }
)

foreach ($r in $Repos) {
  $Target = Join-Path $Upstreams $r.Name
  if (!(Test-Path $Target)) {
    git clone $r.Url $Target
  }
  git -C $Target checkout $r.Sha
  Write-Host "[$($r.Name)] Pinned at $(git -C $Target rev-parse HEAD)"
}
