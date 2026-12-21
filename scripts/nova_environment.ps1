# Session-only storage configuration for development and tests.
$NovaCache = 'E:\AI-Cache\nova'
$env:OLLAMA_MODELS = Join-Path (Split-Path -Parent $PSScriptRoot) 'models'
$env:NOVA_MODELS_DIR = $env:OLLAMA_MODELS
$env:TEMP = $NovaCache
$env:TMP = $NovaCache
$env:PIP_CACHE_DIR = Join-Path $NovaCache 'pip'
$env:npm_config_cache = 'E:\AI-Cache\npm'
$env:PLAYWRIGHT_BROWSERS_PATH = Join-Path $NovaCache 'playwright'
$env:HF_HOME = Join-Path $NovaCache 'huggingface'
New-Item -ItemType Directory -Force -Path $NovaCache | Out-Null
