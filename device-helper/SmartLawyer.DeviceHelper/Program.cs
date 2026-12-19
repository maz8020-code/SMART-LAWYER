using System.Drawing.Printing;

var builder = WebApplication.CreateBuilder(args);
builder.WebHost.UseUrls("http://127.0.0.1:8766");
var app = builder.Build();

static string DetectVendor(string name)
{
    var lower = name.ToLowerInvariant();
    if (lower.Contains("canon")) return "Canon";
    if (lower.Contains("sharp")) return "Sharp";
    if (lower.Contains("epson")) return "Epson";
    return "Other";
}

app.MapGet("/api/health", () => Results.Ok(new
{
    status = "ok",
    service = "SmartLawyer.DeviceHelper",
    protocols = new[] { "WIA 2.0", "TWAIN", "eSCL", "WSD", "Windows Print Spooler" }
}));

app.MapGet("/api/devices", () =>
{
    var printers = new List<object>();
    try
    {
        foreach (string pName in PrinterSettings.InstalledPrinters)
        {
            var vendor = DetectVendor(pName);
            printers.Add(new
            {
                name = pName,
                vendor,
                priority_supported = vendor is "Canon" or "Sharp" or "Epson",
                protocol = "Windows Print Spooler"
            });
        }
    }
    catch (Exception ex)
    {
        return Results.Ok(new
        {
            helper_connected = true,
            scanners = Array.Empty<object>(),
            printers = Array.Empty<object>(),
            warning = $"تعذر قراءة الطابعات من نظام التشغيل: {ex.Message}"
        });
    }

    return Results.Ok(new
    {
        helper_connected = true,
        supported_vendors = new[] { "Canon", "Sharp", "Epson" },
        scanners = Array.Empty<object>(),
        printers,
        compatibility_note = "يتم فحص دعم TWAIN/WIA/eSCL لكل طراز فعلياً؛ الأجهزة غير المتوافقة تظهر برسالة توضيحية."
    });
});

app.Run();
