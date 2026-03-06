# MQSim Compilation Script
$ErrorActionPreference = "Stop"

$GCC = "C:\msys64\mingw64\bin\g++.exe"
$CC_FLAGS = "-std=c++11 -O3 -g"
$BUILD_DIR = "build"
$SRC_DIR = "src"

# Create build directory structure
Write-Host "Creating build directories..." -ForegroundColor Green
$MODULES = @("exec", "host", "nvm_chip", "nvm_chip/flash_memory", "sim", "ssd", "utils")
$MODULES | ForEach-Object {
    $dir = Join-Path $BUILD_DIR $_
    if (!(Test-Path $dir)) {
        New-Item -ItemType Directory -Path $dir -Force | Out-Null
    }
}

# Find all source files
Write-Host "Collecting source files..." -ForegroundColor Green
$SRC_FILES = @()
Get-ChildItem -Path $SRC_DIR -Filter "*.cpp" -Recurse | ForEach-Object {
    $SRC_FILES += $_.FullName
}
$SRC_FILES = $SRC_FILES | Sort-Object

Write-Host "Found $($SRC_FILES.Count) source files" -ForegroundColor Cyan

# Compile each file
Write-Host "Compiling..." -ForegroundColor Green
$INCLUDES = ""
$MODULES | ForEach-Object {
    $INCLUDES += " -I" + (Join-Path $SRC_DIR $_)
}

$OBJ_FILES = @()
$SRC_FILES | ForEach-Object {
    $SRC_FILE = $_
    $REL_PATH = $SRC_FILE -replace "^.*\\src\\", "src\"
    $OBJ_FILE = $BUILD_DIR + "\" + ($REL_PATH -replace "^src\\", "" -replace "\.cpp$", ".o")
    
    Write-Host "  Compiling: $REL_PATH" -ForegroundColor Yellow
    $output = & $GCC $CC_FLAGS.Split() $INCLUDES.Split() -c "$SRC_FILE" -o "$OBJ_FILE" 2>&1
    
    if ($LASTEXITCODE -ne 0) {
        Write-Host "  ERROR: Compilation failed for $REL_PATH" -ForegroundColor Red
        Write-Host $output -ForegroundColor Red
        exit 1
    }
    
    $OBJ_FILES += "`"$OBJ_FILE`""
}

# Link
Write-Host "Linking..." -ForegroundColor Green
$OUTPUT = "MQSim.exe"
& $GCC $OBJ_FILES -o $OUTPUT

if ($LASTEXITCODE -ne 0) {
    Write-Host "ERROR: Linking failed" -ForegroundColor Red
    exit 1
}

Write-Host "Build complete: $OUTPUT" -ForegroundColor Green
Write-Host "Executable size: $(((Get-Item $OUTPUT).Length / 1MB).ToString('F2')) MB" -ForegroundColor Cyan
