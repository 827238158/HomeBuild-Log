[CmdletBinding()]
param(
    [string]$ImageTag,
    [string]$Platform = "linux/amd64"
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$commit = git -C $projectRoot rev-parse HEAD
if ($LASTEXITCODE -ne 0) { throw "无法获取当前 Git 提交。" }
$changes = git -C $projectRoot status --porcelain
if ($LASTEXITCODE -ne 0) { throw "无法确认 Git 工作区状态。" }
if (!$ImageTag) {
    if ($changes) { throw "工作区有改动，请先提交或用 -ImageTag 指定独立测试版本。" }
    $ImageTag = "homebuild-log:" + $commit.Substring(0, 12)
}
if ($ImageTag -cnotmatch '^[a-z0-9][a-z0-9._/-]*(?::[0-9]+/[a-z0-9._/-]+)?:[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}$') {
    throw "请指定带版本的镜像标签，例如 homebuild-log:release-1。"
}
$platformName = $Platform -replace '/', '-'
if ($platformName -notmatch '^[a-z0-9_-]+$') { throw "无效镜像平台。" }
$versionName = ($ImageTag -replace '[^A-Za-z0-9_.-]', '-')
$artifactRoot = Join-Path $projectRoot ".local-artifacts"
$outputDirectory = Join-Path $artifactRoot "$versionName-$platformName"
$tarName = "$versionName-$platformName.tar"
$archiveName = "$tarName.gz"

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw "未找到 docker 命令，请先安装并启动 Docker Desktop。"
}
docker version | Out-Null
if ($LASTEXITCODE -ne 0) { throw "无法连接 Docker Engine。" }
docker buildx version | Out-Null
if ($LASTEXITCODE -ne 0) { throw "未找到 Docker Buildx。" }

if (Test-Path -LiteralPath $outputDirectory) {
    throw "输出目录已存在，请先核对已生成的包或指定新版本：$outputDirectory"
}

Write-Host "正在构建 $Platform 镜像 $ImageTag……" -ForegroundColor Cyan
docker buildx build `
    --platform $Platform `
    --load `
    --tag $ImageTag `
    --build-arg "APP_VERSION=$($ImageTag.Split(':')[-1])" `
    $projectRoot
if ($LASTEXITCODE -ne 0) { throw "Docker 镜像构建失败。" }

$inspectedPlatform = docker image inspect $ImageTag --format '{{.Os}}/{{.Architecture}}'
if ($inspectedPlatform.Trim() -ne $Platform) {
    throw "镜像平台不符：期望 $Platform，实际 $inspectedPlatform。"
}

New-Item -ItemType Directory -Path $outputDirectory | Out-Null
$tarPath = Join-Path $outputDirectory $tarName
$archivePath = Join-Path $outputDirectory $archiveName
docker save --output $tarPath $ImageTag
if ($LASTEXITCODE -ne 0) { throw "Docker 镜像导出失败。" }

# 直接压缩 docker save 归档，保证 docker load 可读取顶层 manifest.json。
$source = [IO.File]::OpenRead($tarPath)
try {
    $destination = [IO.File]::Open($archivePath, [IO.FileMode]::CreateNew)
    try {
        $gzip = [IO.Compression.GZipStream]::new($destination, [IO.Compression.CompressionMode]::Compress)
        try { $source.CopyTo($gzip) } finally { $gzip.Dispose() }
    } finally { $destination.Dispose() }
} finally {
    $source.Dispose()
}
Remove-Item -LiteralPath $tarPath -Force

# 复制部署材料，并生成不带 BOM 的 Linux 校验文件和环境配置。
$deployFiles = @(
    'deploy/Caddyfile', 'deploy/compose.yaml', 'deploy/compose.qq.yaml',
    'deploy/deploy.sh', 'deploy/import-data.sh', 'deploy/offline.sh', 'deploy/quick-start.sh',
    'deploy/rollback.sh', 'deploy/upgrade.sh', 'deploy/verify.sh', 'deploy/README-UBUNTU.md',
    'deploy/README-DOCKER-QUICKSTART.md', 'deploy/README-HTTPS-LAN.md', 'deploy/README-LAN.md'
)
foreach ($item in $deployFiles) {
    Copy-Item -LiteralPath (Join-Path $projectRoot $item) -Destination $outputDirectory
}
$envText = @(
    "HOMEBUILD_IMAGE=$ImageTag"
    "HOMEBUILD_BIND_ADDRESS=127.0.0.1"
    "HOMEBUILD_PORT=8000"
    ""
    "DEEPSEEK_API_KEY="
    "MIMO_API_KEY="
) -join "`n"
$utf8NoBom = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllText((Join-Path $outputDirectory ".env"), $envText + "`n", $utf8NoBom)
$example = Get-Content -LiteralPath (Join-Path $projectRoot 'deploy/.env.example') -Encoding UTF8
$example = $example -replace '^HOMEBUILD_IMAGE=.*$', "HOMEBUILD_IMAGE=$ImageTag"
[System.IO.File]::WriteAllText((Join-Path $outputDirectory ".env.example"), ($example -join "`n") + "`n", $utf8NoBom)

$hash = (Get-FileHash -LiteralPath $archivePath -Algorithm SHA256).Hash.ToLowerInvariant()
[System.IO.File]::WriteAllText(
    (Join-Path $outputDirectory "SHA256SUMS"),
    "$hash  $archiveName`n",
    $utf8NoBom
)

$metadata = [ordered]@{
    image = $ImageTag
    platform = $Platform
    image_id = (docker image inspect $ImageTag --format '{{.Id}}').Trim()
    created_at = (Get-Date).ToUniversalTime().ToString("o")
    git_commit = $commit
    git_dirty = [bool]$changes
}
$metadataJson = $metadata | ConvertTo-Json
[System.IO.File]::WriteAllText(
    (Join-Path $outputDirectory "BUILD-METADATA.json"),
    $metadataJson + "`n",
    $utf8NoBom
)

Write-Host "离线部署包已生成：$outputDirectory" -ForegroundColor Green
