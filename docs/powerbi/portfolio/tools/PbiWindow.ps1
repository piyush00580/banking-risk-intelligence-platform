# Helpers for Invoke-PortfolioDesktopValidation.ps1: find the Power BI Desktop window of ONE process,
# switch report pages through UI Automation, and capture that window only (PrintWindow), never the
# rest of the screen.
Add-Type -AssemblyName System.Drawing
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
if (-not ('PbiWin' -as [type])) {
Add-Type @"
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Text;
public static class PbiWin {
  public delegate bool EnumProc(IntPtr h, IntPtr l);
  [DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc cb, IntPtr l);
  [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
  [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetWindowText(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
  [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h, IntPtr hdc, uint flags);
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int cmd);
  [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
  [DllImport("user32.dll")] public static extern void mouse_event(uint f, uint x, uint y, uint d, UIntPtr e);
  [DllImport("user32.dll")] public static extern IntPtr SetThreadDpiAwarenessContext(IntPtr ctx);
  [StructLayout(LayoutKind.Sequential)] public struct RECT { public int L, T, R, B; }
  public static IntPtr Largest(uint pid) {
    IntPtr best = IntPtr.Zero; long area = 0;
    EnumWindows((h, l) => {
      uint p; GetWindowThreadProcessId(h, out p);
      if (p == pid && IsWindowVisible(h)) { RECT r; GetWindowRect(h, out r); long a = (long)(r.R - r.L) * (r.B - r.T); if (a > area) { area = a; best = h; } }
      return true; }, IntPtr.Zero);
    return best;
  }
  public static void Click(int x, int y) { SetCursorPos(x, y); mouse_event(0x0002, 0, 0, 0, UIntPtr.Zero); mouse_event(0x0004, 0, 0, 0, UIntPtr.Zero); }
}
"@
}
if (-not ('PbiImage' -as [type])) {
Add-Type -ReferencedAssemblies System.Drawing @"
using System;
using System.Drawing;
using System.Drawing.Imaging;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
public static class PbiImage {
  static byte[] Bytes(Bitmap b, out int stride) {
    var d = b.LockBits(new Rectangle(0, 0, b.Width, b.Height), ImageLockMode.ReadOnly, PixelFormat.Format32bppArgb);
    stride = d.Stride; var buf = new byte[stride * b.Height];
    Marshal.Copy(d.Scan0, buf, 0, buf.Length); b.UnlockBits(d); return buf;
  }
  public static string Hash(Bitmap b) { int s; using (var md5 = MD5.Create()) return Convert.ToBase64String(md5.ComputeHash(Bytes(b, out s))); }
  // Bounding box of the report page: the largest run of rows/columns made mostly of the page colour.
  public static Rectangle PageBox(Bitmap b, int r, int g, int bl, int tol) {
    int stride; var px = Bytes(b, out stride); int w = b.Width, h = b.Height;
    int minX = w, minY = h, maxX = -1, maxY = -1;
    for (int y = 0; y < h; y++) {
      int run = 0, best = 0, bestStart = 0, start = 0;
      for (int x = 0; x < w; x++) {
        int i = y * stride + x * 4;
        bool hit = Math.Abs(px[i + 2] - r) <= tol && Math.Abs(px[i + 1] - g) <= tol && Math.Abs(px[i] - bl) <= tol;
        if (hit) { if (run == 0) start = x; run++; if (run > best) { best = run; bestStart = start; } } else run = 0;
      }
      if (best > w / 3) { minY = Math.Min(minY, y); maxY = y; minX = Math.Min(minX, bestStart); maxX = Math.Max(maxX, bestStart + best - 1); }
    }
    if (maxX < 0) return Rectangle.Empty;
    // Rows partly covered by an overlay (e.g. a Desktop tip balloon) fail the run test above. The page's
    // own left and right margins are page-coloured all the way down, so extend the box while BOTH edge
    // columns still show the page colour.
    Func<int, int, bool> at = (x, y) => { int i = y * stride + x * 4;
      return Math.Abs(px[i + 2] - r) <= tol && Math.Abs(px[i + 1] - g) <= tol && Math.Abs(px[i] - bl) <= tol; };
    int lx = minX + 2, rx = maxX - 2;
    while (minY > 0 && at(lx, minY - 1) && at(rx, minY - 1)) minY--;
    while (maxY < h - 1 && at(lx, maxY + 1) && at(rx, maxY + 1)) maxY++;
    return new Rectangle(minX, minY, maxX - minX + 1, maxY - minY + 1);
  }
}
"@
}

# Power BI Desktop is per-monitor DPI-aware. A DPI-unaware caller sees its window in scaled-down logical
# pixels (1550x830 for a maximised window at 125% scaling on a 1920x1080 display), but PrintWindow paints
# in physical pixels (1938x1038), so a bitmap sized from the logical rectangle cuts off the right and
# bottom of the report page. SetProcessDPIAware cannot help once powershell.exe has fixed its process
# DPI mode, so every call that measures or paints the window first makes ITS THREAD per-monitor aware.
function Enable-PbiDpiAwareness { [void][PbiWin]::SetThreadDpiAwarenessContext([IntPtr](-4)) }  # PER_MONITOR_AWARE_V2
Enable-PbiDpiAwareness

function Show-PbiWindow([IntPtr]$WindowHandle) {
    # The report canvas is a WebView2 control, which stops painting while its window is covered by other
    # windows; PrintWindow would then return a stale frame. Maximise the window and bring it to the front.
    [void][PbiWin]::ShowWindow($WindowHandle, 3)   # SW_MAXIMIZE
    [void][PbiWin]::SetForegroundWindow($WindowHandle)
    Start-Sleep -Milliseconds 500
}

function Move-PbiPointerAway([IntPtr]$WindowHandle) {
    # Park the pointer on the empty lower part of Desktop's left view rail, away from the page tabs (whose
    # hover tooltip would otherwise cover the report footer) and away from every report visual.
    # Selecting a tab through UI Automation also gives it keyboard focus, and a FOCUSED tab shows its
    # tooltip even with the pointer elsewhere. A click on the empty middle of Desktop's bottom status
    # bar moves focus off the tab without touching the report.
    Enable-PbiDpiAwareness
    $r = New-Object PbiWin+RECT; [void][PbiWin]::GetWindowRect($WindowHandle, [ref]$r)
    [PbiWin]::Click([int](($r.L + $r.R) / 2), $r.B - 22)
    Start-Sleep -Milliseconds 300
    [void][PbiWin]::SetCursorPos($r.L + 34, $r.B - 240)
}

function Get-PbiWindowBitmap([IntPtr]$WindowHandle) {
    Enable-PbiDpiAwareness
    $r = New-Object PbiWin+RECT
    if (-not [PbiWin]::GetWindowRect($WindowHandle, [ref]$r) -or ($r.R - $r.L) -lt 100 -or ($r.B - $r.T) -lt 100) {
        return $null   # the window was closed or replaced (e.g. the start-up window); the caller re-resolves it
    }
    $bmp = New-Object System.Drawing.Bitmap ($r.R - $r.L), ($r.B - $r.T)
    $g = [System.Drawing.Graphics]::FromImage($bmp); $hdc = $g.GetHdc()
    [void][PbiWin]::PrintWindow($WindowHandle, $hdc, 2)   # PW_RENDERFULLCONTENT
    $g.ReleaseHdc($hdc); $g.Dispose()
    return $bmp
}

function Get-PbiPageImage([IntPtr]$WindowHandle, [string]$PageColour = '#F6F2E9') {
    # Returns the report page cropped out of the Power BI window, or $null if the page is not found.
    $c = [System.Drawing.ColorTranslator]::FromHtml($PageColour)
    $bmp = Get-PbiWindowBitmap $WindowHandle
    if (-not $bmp) { return $null }
    $box = [PbiImage]::PageBox($bmp, $c.R, $c.G, $c.B, 2)
    if ($box.Width -lt 300 -or $box.Height -lt 200) { $bmp.Dispose(); return $null }
    $page = $bmp.Clone($box, $bmp.PixelFormat); $bmp.Dispose()
    return $page
}

function Wait-PbiStablePage([IntPtr]$WindowHandle, [int]$MinSeconds = 15, [int]$MaxSeconds = 180, [int]$IntervalSeconds = 5) {
    # Re-captures the page until two consecutive captures are identical (all visuals finished
    # loading), after at least MinSeconds. Returns @{ image; stable; seconds }.
    $start = Get-Date; $lastHash = $null; $last = $null
    while ($true) {
        Start-Sleep -Seconds $IntervalSeconds
        $img = Get-PbiPageImage $WindowHandle
        $elapsed = ((Get-Date) - $start).TotalSeconds
        if ($img) {
            $hash = [PbiImage]::Hash($img)
            if ($last) { $last.Dispose() }
            $last = $img
            if ($hash -eq $lastHash -and $elapsed -ge $MinSeconds) { return @{ image = $img; stable = $true; seconds = [int]$elapsed } }
            $lastHash = $hash
        }
        if ($elapsed -ge $MaxSeconds) { return @{ image = $last; stable = $false; seconds = [int]$elapsed } }
    }
}

function Wait-PbiMainWindow([int]$ProcessId, [int]$TimeoutSeconds = 120) {
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        # Prefer the process's main window: during start-up the largest window can be a temporary one.
        $h = (Get-Process -Id $ProcessId -ErrorAction SilentlyContinue).MainWindowHandle
        if (-not $h -or $h -eq [IntPtr]::Zero) { $h = [PbiWin]::Largest([uint32]$ProcessId) }
        if ($h -ne [IntPtr]::Zero) {
            $r = New-Object PbiWin+RECT; [void][PbiWin]::GetWindowRect($h, [ref]$r)
            if (($r.R - $r.L) -gt 400) { return $h }
        }
        Start-Sleep -Seconds 2
    }
    throw "No Power BI window appeared for process $ProcessId"
}

function Find-PbiPageTab([IntPtr]$WindowHandle, [string]$DisplayName) {
    # The automation tree is briefly unavailable while Desktop rebuilds its view (for example after its
    # WebView2 renderer restarts); report 'not found' so the caller retries instead of failing.
    try {
        $root = [System.Windows.Automation.AutomationElement]::FromHandle($WindowHandle)
        $cond = New-Object System.Windows.Automation.PropertyCondition ([System.Windows.Automation.AutomationElement]::NameProperty), $DisplayName
        foreach ($el in $root.FindAll([System.Windows.Automation.TreeScope]::Descendants, $cond)) {
            if ($el.Current.ControlType.ProgrammaticName -eq 'ControlType.TabItem') { return $el }
        }
    } catch { }
    return $null
}

function Test-PbiPageSelected([IntPtr]$WindowHandle, [string]$DisplayName) {
    # Desktop marks the active page tab with the CSS class 'selected'.
    $tab = Find-PbiPageTab $WindowHandle $DisplayName
    return [bool]($tab -and (" $($tab.Current.ClassName) " -match ' selected '))
}

function Select-PbiPage([IntPtr]$WindowHandle, [string]$DisplayName) {
    # Returns how the page was reached: 'select', 'click', 'not selected' or 'not found'. Success is
    # confirmed from the tab's own state, because SelectionItemPattern.Select() can return without
    # switching the page.
    Enable-PbiDpiAwareness
    $tab = Find-PbiPageTab $WindowHandle $DisplayName
    if (-not $tab) { return 'not found' }
    $pattern = $null
    if ($tab.TryGetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern, [ref]$pattern)) {
        $pattern.Select(); Start-Sleep -Seconds 2
        if (Test-PbiPageSelected $WindowHandle $DisplayName) { return 'select' }
    }
    $rect = $tab.Current.BoundingRectangle   # physical pixels (this thread is DPI-aware)
    if ($rect.Width -gt 0) {
        [void][PbiWin]::SetForegroundWindow($WindowHandle); Start-Sleep -Milliseconds 500
        [PbiWin]::Click([int]($rect.X + $rect.Width / 2), [int]($rect.Y + $rect.Height / 2)); Start-Sleep -Seconds 2
        if (Test-PbiPageSelected $WindowHandle $DisplayName) { return 'click' }
    }
    return 'not selected'
}

function Close-PbiTips([IntPtr]$WindowHandle) {
    # Dismisses Desktop's first-run tip balloons ("Live Edit semantic models ..."). Only buttons with the
    # balloon's own class 'close-btn' are pressed, never the window's Close button.
    $n = 0
    try {
        $root = [System.Windows.Automation.AutomationElement]::FromHandle($WindowHandle)
        $cond = New-Object System.Windows.Automation.PropertyCondition ([System.Windows.Automation.AutomationElement]::ClassNameProperty), 'close-btn'
        foreach ($el in $root.FindAll([System.Windows.Automation.TreeScope]::Descendants, $cond)) {
            $p = $null
            if ($el.Current.Name -eq 'Close' -and $el.TryGetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern, [ref]$p)) { $p.Invoke(); $n++ }
        }
    } catch { }
    return $n
}

function Save-PbiWindow([IntPtr]$WindowHandle, [string]$Path) {
    $bmp = Get-PbiWindowBitmap $WindowHandle
    if (-not $bmp) { return }
    $bmp.Save($Path, [System.Drawing.Imaging.ImageFormat]::Png); $bmp.Dispose()
}

function Select-PbiPageWithRetry([IntPtr]$WindowHandle, [string]$DisplayName, [int]$Attempts = 12) {
    for ($i = 0; $i -lt $Attempts; $i++) {
        $how = Select-PbiPage -WindowHandle $WindowHandle -DisplayName $DisplayName
        if ($how -in @('select', 'click')) { return $how }
        Start-Sleep -Seconds 5
    }
    return 'not found'
}
