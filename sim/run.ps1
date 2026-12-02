<#
    run.ps1 -- regenerate the SPICE deck from netlist.py, run ngspice headlessly,
    parse the measured values and assert the rev F design pass criteria.

    Exit code 0 = all assertions pass, 1 = at least one assertion failed
    (ngspice does NOT exit nonzero on a .meas miss by itself, so we parse here).

    Usage:   pwsh -File run.ps1        (or)   powershell -File run.ps1
#>
[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
# use '.' as the decimal separator regardless of the machine's locale
[System.Threading.Thread]::CurrentThread.CurrentCulture =
    [System.Globalization.CultureInfo]::InvariantCulture
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $here

# --- 1. regenerate the deck (single source of truth = ../netlist.py) ----------
Write-Host "== regenerating p48.cir from ../netlist.py ==" -ForegroundColor Cyan
python gen_deck.py
if ($LASTEXITCODE -ne 0) { throw "gen_deck.py failed" }

# --- 2. locate ngspice --------------------------------------------------------
$ng = $null
foreach ($n in 'ngspice_con.exe','ngspice.exe') {
    $c = Get-Command $n -ErrorAction SilentlyContinue
    if ($c) { $ng = $c.Source; break }
}
if (-not $ng) {
    foreach ($c in @(
        "$env:LOCALAPPDATA\Programs\ngspice\Spice64\bin\ngspice_con.exe",
        "$HOME\tools\ngspice-46\Spice64\bin\ngspice_con.exe",
        "$env:LOCALAPPDATA\Programs\KiCad\10.0\bin\ngspice.exe")) {
        if (Test-Path $c) { $ng = $c; break }
    }
}
if (-not $ng) {
    throw "ngspice not found. Install it (see README.md) and add it to PATH."
}
Write-Host "== ngspice: $ng ==" -ForegroundColor Cyan

# --- 3. run headlessly, capture the full listing to out.log -------------------
& $ng -b p48.cir *>&1 | Tee-Object -FilePath out.log | Out-Null

# --- 4. parse "name = value" pairs (last occurrence wins) and the THD line ----
$vals = @{}
foreach ($line in Get-Content out.log) {
    $m = [regex]::Match($line, '^\s*([A-Za-z0-9_()]+)\s*=\s*([-+0-9.]+[eE][-+]?[0-9]+|[-+0-9.]+)')
    if ($m.Success) { $vals[$m.Groups[1].Value.ToLower()] = [double]$m.Groups[2].Value }
    $t = [regex]::Match($line, 'THD:\s*([-+0-9.eE]+)\s*%')
    if ($t.Success) { $vals['thd_pct'] = [double]$t.Groups[1].Value }
}
function V($k) {
    if ($vals.ContainsKey($k.ToLower())) { return $vals[$k.ToLower()] }
    return $null
}

# --- 5. assertions ------------------------------------------------------------
$fail = New-Object System.Collections.Generic.List[string]
$pass = 0
function Check($label, $val, $lo, $hi, $unit='') {
    if ($null -eq $val) { $script:fail.Add("MISSING  $label (value not found in out.log)"); return }
    $ok = ($val -ge $lo) -and ($val -le $hi)
    $tag = if ($ok) { 'PASS' } else { 'FAIL' }
    $col = if ($ok) { 'Green' } else { 'Red' }
    Write-Host ("  [{0}] {1,-40} = {2,12:g6} {3}  (expect {4}..{5})" -f $tag,$label,$val,$unit,$lo,$hi) -ForegroundColor $col
    if ($ok) { $script:pass++ } else { $script:fail.Add($label) }
}
function Note($label, $val, $unit='') {
    Write-Host ("  [info] {0,-40} = {1,12:g6} {2}" -f $label,$val,$unit) -ForegroundColor DarkGray
}
function AbsDiff($a, $b) {
    if (($null -eq $a) -or ($null -eq $b)) { return $null }
    return [math]::Abs($a - $b)
}

Write-Host "`n== 1. OPERATING POINT (P48 through 6.81 k feeds) ==" -ForegroundColor Cyan
Check 'V(P2)  hot pin'               (V 'v(p2)')   26.0 30.5 'V'
Check 'V(P3)  cold pin'              (V 'v(p3)')   26.0 30.5 'V'
Check 'I(RF2) pin-2 current'         (V 'irf2')    2.6e-3 3.3e-3 'A'
Check 'I(RF3) pin-3 current'         (V 'irf3')    2.6e-3 3.3e-3 'A'
Check 'pin imbalance |I3-I2|'        (AbsDiff (V 'irf3') (V 'irf2')) 0.0 0.05e-3 'A'
Check 'V(VRAW) zener rail'           (V 'v(vraw)') 7.8 8.6 'V'
Check 'V(VPIP) capsule rail'         (V 'v(vpip)') 6.8 7.8 'V'
Check 'I(D1)  zener current'         (V 'izener')  3.5e-3 7.0e-3 'A'
Check 'Vce of each follower'         (V 'vce2')    5.0 30.0 'V'
Check 'follower dissipation'         (V 'pq2')     0.0 0.10 'W'
Check 'DC across CB2 (6.3 V part)'   (V 'vcb2')    0.3 2.0 'V'
Check 'DC across C2 (50 V part)'     (V 'vc2')     10.0 30.0 'V'
Note  'V(MICOUT) capsule node'       (V 'v(micout)') 'V'

Write-Host "`n== 2. SOURCE IMPEDANCE of each leg (must be low AND matched) ==" -ForegroundColor Cyan
Check 'hot leg  Z @ 1 kHz'           (V 'zout2_1k')  55 85 'ohm'
Check 'cold leg Z @ 1 kHz'           (V 'zout3_1k')  55 85 'ohm'
Check 'leg mismatch @ 1 kHz'         (AbsDiff (V 'zout2_1k') (V 'zout3_1k')) 0.0 5.0 'ohm'
Check 'hot leg  Z @ 50 Hz'           (V 'zout2_50')  55 110 'ohm'
Check 'cold leg Z @ 50 Hz'           (V 'zout3_50')  55 110 'ohm'
Check 'leg mismatch @ 50 Hz'         (AbsDiff (V 'zout2_50') (V 'zout3_50')) 0.0 8.0 'ohm'
Check 'hot leg Z flat 1k..20k'       ((AbsDiff (V 'zout2_20k') (V 'zout2_1k')) / (V 'zout2_1k')) 0.0 0.05 ''

Write-Host "`n== 3. AC GAIN capsule node -> differential output ==" -ForegroundColor Cyan
Check 'gain @ 1 kHz (near unity)'    (V 'g_1k') -1.5 0.0 'dB'
Check 'flatness 20 Hz..20 kHz'       ((V 'g_mid_hi') - (V 'g_mid_lo')) 0.0 0.3 'dB'
Check 'polarity: real(vdiff)@1k < 0' (V 'vdre_1k') -1e9 0.0 'V'
Note  'gain @ 20 Hz'                 (V 'g_20')  'dB'

Write-Host "`n== 4. COMMON-MODE REJECTION (nominal parts, matched feeds) ==" -ForegroundColor Cyan
Check 'CM -> differential @ 50 Hz'   (V 'cm_50')  -200 -55 'dB'
Check 'CM -> differential @ 1 kHz'   (V 'cm_1k')  -200 -60 'dB'
Check 'CM -> differential @ 10 kHz'  (V 'cm_10k') -200 -60 'dB'

Write-Host "`n== 5. COLD START, then fast power-off ==" -ForegroundColor Cyan
Check 'max pin voltage during start' (V 'p2_max')       0.0 40.0 'V'
Check 'max follower Vce'             (V 'vce_max')      0.0 40.0 'V'
Check 'max capsule-node voltage'     (V 'micout_max')   0.0 9.0 'V'
Check 'reverse V(EB) during start'   (V 'reb_on_max')   -5.0 1.0 'V'
Check 'pin settled by 1 s'           (V 'p2_1s')        26.0 30.5 'V'
Check 'V(VPIP) settled @ 10 s'       (V 'vpip_10s')     6.8 7.8 'V'
Check 'reverse V(EB) Q2 at power-off' (V 'reb2_off_max') -5.0 1.0 'V'
Check 'reverse V(EB) Q3 at power-off' (V 'reb3_off_max') -5.0 1.0 'V'
Check 'capsule node min at power-off' (V 'micout_off_min') -1.0 9.0 'V'
Note  'pin voltage @ 0.1 s (soft start)' (V 'p2_0p1') 'V'
Note  'V(VPIP) @ 0.3 s'              (V 'vpip_0p3') 'V'

Write-Host "`n== 6. POLARITY cross-check (transient blip) ==" -ForegroundColor Cyan
Check 'blip up for down-step at gate' (V 'vd_blip') 1e-4 1e9 'V'

Write-Host "`n== 7. LARGE SIGNAL (about the capsule's 110 dB SPL maximum) ==" -ForegroundColor Cyan
Check 'test level at capsule node'   (V 'mic_vrms') 1.0 2.0 'Vrms'
Check 'THD at that level'            (V 'thd_pct')  0.0 1.0 '%'
Note  'differential output level'    (V 'out_vrms') 'Vrms'

Write-Host "`n== 8. NOISE (informational: includes the JFET stand-in, excludes zener noise) ==" -ForegroundColor Cyan
Note 'output noise 20 Hz..20 kHz'    (V 'onoise_total') 'V'

# --- 6. verdict ---------------------------------------------------------------
Write-Host ""
if ($fail.Count -eq 0) {
    Write-Host "ALL $pass ASSERTIONS PASSED" -ForegroundColor Green
    exit 0
} else {
    Write-Host ("{0} passed, {1} FAILED:" -f $pass, $fail.Count) -ForegroundColor Red
    $fail | ForEach-Object { Write-Host "  - $_" -ForegroundColor Red }
    exit 1
}
