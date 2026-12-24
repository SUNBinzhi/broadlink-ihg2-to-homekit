using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text;
using System.Web.Script.Serialization;
using Windows.Globalization;
using Windows.Graphics.Imaging;
using Windows.Media.Ocr;

// Windows 10/11. No desktop fallback, no image files, no input events.
class MiniWindow {
    delegate bool Visit(IntPtr h, IntPtr arg);
    [DllImport("user32.dll")] static extern bool EnumWindows(Visit cb, IntPtr arg);
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
    [DllImport("user32.dll")] static extern bool IsIconic(IntPtr h);
    [DllImport("user32.dll")] static extern bool SetProcessDPIAware();
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern int GetWindowText(IntPtr h, StringBuilder t, int size);
    [DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr h, out Rectangle rect);
    [DllImport("user32.dll")] static extern bool PrintWindow(IntPtr h, IntPtr dc, uint flags);

    static bool Eligible(IntPtr h) {
        if (!IsWindowVisible(h) || IsIconic(h)) return false;
        var title = new StringBuilder(256);
        GetWindowText(h, title, title.Capacity);
        if (!new[]{"全屋智控", "全屋智控 - 微信", "全屋智控 - 小程序", "全屋智控 - WeChat"}.Contains(title.ToString())) return false;
        uint pid;
        GetWindowThreadProcessId(h, out pid);
        try {
            using (var p = Process.GetProcessById((int)pid))
                return new[]{"WeChat", "Weixin", "WeChatAppEx", "WeixinAppEx"}.Contains(p.ProcessName, StringComparer.OrdinalIgnoreCase);
        } catch { return false; }
    }

    static string[] Read(Bitmap b, bool test) {
        var engine = OcrEngine.TryCreateFromLanguage(new Language(test ? "en-US" : "zh-Hans-CN"));
        if (engine == null) Environment.Exit(7);
        using (var mem = new MemoryStream()) {
            b.Save(mem, ImageFormat.Png);
            mem.Position = 0;
            using (var stream = mem.AsRandomAccessStream()) {
                var dec = BitmapDecoder.CreateAsync(stream).AsTask().GetAwaiter().GetResult();
                using (var img = dec.GetSoftwareBitmapAsync(BitmapPixelFormat.Bgra8, BitmapAlphaMode.Ignore).AsTask().GetAwaiter().GetResult()) {
                    var result = engine.RecognizeAsync(img).AsTask().GetAwaiter().GetResult();
                    return result.Lines.Select(line => line.Text).ToArray();
                }
            }
        }
    }

    static int Main(string[] args) {
        try {
            SetProcessDPIAware();
            Console.OutputEncoding = new UTF8Encoding(false);
            if (args.Contains("--self-test")) {
                using (var b = new Bitmap(600, 140)) {
                    using (var g = Graphics.FromImage(b)) {
                        g.Clear(Color.White);
                        g.DrawString("Living Room", new Font("Arial", 44), Brushes.Black, 15, 15);
                    }
                    if (!String.Join("", Read(b, true)).Contains("Living")) return 9;
                    Console.WriteLine("OK");
                    return 0;
                }
            }
            var list = new List<IntPtr>();
            EnumWindows(delegate(IntPtr h, IntPtr arg) { if (Eligible(h)) list.Add(h); return true; }, IntPtr.Zero);
            if (list.Count != 1) return list.Count == 0 ? 4 : 5;
            var win = list[0];
            Rectangle r; // Native RECT has right/bottom in the last two fields.
            if (!GetWindowRect(win, out r) || !Eligible(win)) return 4;
            int w = r.Width-r.X, hgt = r.Height-r.Y;
            if (w < 50 || hgt < 50 || w > 4096 || hgt > 4096) return 6;
            using (var b = new Bitmap(w, hgt, PixelFormat.Format24bppRgb)) {
                using (var g = Graphics.FromImage(b)) {
                    var dc = g.GetHdc();
                    try { if (!PrintWindow(win, dc, 2)) return 6; }
                    finally { g.ReleaseHdc(dc); }
                }
                if (!Eligible(win)) return 4;
                Console.WriteLine(new JavaScriptSerializer().Serialize(Read(b, false)));
            }
            return 0;
        } catch { return 6; }
    }
}
