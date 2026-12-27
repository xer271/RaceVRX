# Makes assets\racevrx.ico (the exe, windows and installer) from the two drawings, after changing either of them:
#   web\logo.svg           48 px and up, also the mark in the app's top bar
#   assets\logo-small.svg  up to 32 px, where the signal arcs would be a smudge
#   powershell -ExecutionPolicy Bypass -File assets\make-icon.ps1
# Drawn by Microsoft Edge (part of Windows).
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
$root = Split-Path $PSScriptRoot
$edge = "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe"
$sizes = 16, 20, 24, 32, 48, 64, 128, 256
$tmp = Join-Path $env:TEMP ("racevrx-icon-" + [guid]::NewGuid())
New-Item -ItemType Directory $tmp | Out-Null
try {
  $x = 0; $tags = ''
  foreach ($s in $sizes) {
    $svg = if ($s -le 32) { "$root\assets\logo-small.svg" } else { "$root\web\logo.svg" }
    $tags += "<img src='$(([uri]$svg).AbsoluteUri)' style='position:absolute;top:0;left:${x}px;width:${s}px;height:${s}px'>"
    $x += $s
  }
  [IO.File]::WriteAllText("$tmp\sheet.html", "<body style='margin:0'>$tags</body>")
  $a = '--headless', '--disable-gpu', "--user-data-dir=`"$tmp\edge`"", '--force-device-scale-factor=1',
       '--default-background-color=00000000', "--window-size=$($x + 100),400", "--screenshot=`"$tmp\sheet.png`"", ([uri]"$tmp\sheet.html").AbsoluteUri
  Start-Process $edge $a -Wait
  $sheet = New-Object Drawing.Bitmap "$tmp\sheet.png"
  $images = @(); $x = 0
  foreach ($s in $sizes) {
    $bmp = $sheet.Clone((New-Object Drawing.Rectangle $x, 0, $s, $s), [Drawing.Imaging.PixelFormat]::Format32bppArgb)
    $x += $s
    $m = New-Object IO.MemoryStream
    if ($s -eq 256) { $bmp.Save($m, [Drawing.Imaging.ImageFormat]::Png) }
    else {  # a 32-bit DIB, bottom row first, then an empty mask (makensis takes PNG only at 256)
      $w = New-Object IO.BinaryWriter $m
      $w.Write([int]40); $w.Write([int]$s); $w.Write([int](2 * $s)); $w.Write([int16]1); $w.Write([int16]32)
      0..5 | ForEach-Object { $w.Write([int]0) }
      for ($r = $s - 1; $r -ge 0; $r--) { for ($c = 0; $c -lt $s; $c++) { $w.Write([int]$bmp.GetPixel($c, $r).ToArgb()) } }
      $w.Write((New-Object byte[] ([int][Math]::Ceiling($s / 32) * 4 * $s)))
      $w.Flush()
    }
    $images += , $m.ToArray()
  }
  $sheet.Dispose()
  $o = New-Object IO.MemoryStream; $w = New-Object IO.BinaryWriter $o
  $w.Write([int16]0); $w.Write([int16]1); $w.Write([int16]$sizes.Count)
  $at = 6 + 16 * $sizes.Count
  for ($i = 0; $i -lt $sizes.Count; $i++) {
    $b = [byte]($sizes[$i] % 256)
    $w.Write($b); $w.Write($b); $w.Write([int16]0); $w.Write([int16]1); $w.Write([int16]32); $w.Write([int]$images[$i].Length); $w.Write([int]$at)
    $at += $images[$i].Length
  }
  foreach ($d in $images) { $w.Write([byte[]]$d) }
  $w.Flush()
  [IO.File]::WriteAllBytes("$root\assets\racevrx.ico", $o.ToArray())
} finally { Remove-Item -Recurse -Force $tmp -ErrorAction SilentlyContinue }
