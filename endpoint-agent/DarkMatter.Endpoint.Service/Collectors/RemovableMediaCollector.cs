using System.Collections.Concurrent;
using DarkMatter.Endpoint.Shared;
using Microsoft.Extensions.Logging;

namespace DarkMatter.Endpoint.Service.Collectors;

public sealed class RemovableMediaCollector : IDisposable
{
    private readonly Func<TelemetryEventDto, Task> _onEvent;
    private readonly Func<string> _userContextProvider;
    private readonly ILogger<RemovableMediaCollector> _logger;
    private readonly ConcurrentDictionary<string, FileSystemWatcher> _driveWatchers = new(StringComparer.OrdinalIgnoreCase);
    private readonly ConcurrentDictionary<string, DateTime> _debounce = new();
    private CancellationTokenSource? _cts;
    private Task? _pollTask;

    public string State { get; private set; } = "stopped";

    public RemovableMediaCollector(
        Func<TelemetryEventDto, Task> onEvent,
        Func<string> userContextProvider,
        ILogger<RemovableMediaCollector> logger)
    {
        _onEvent = onEvent;
        _userContextProvider = userContextProvider;
        _logger = logger;
    }

    public void Start()
    {
        Stop();
        _cts = new CancellationTokenSource();
        State = "running";
        _pollTask = Task.Run(() => PollLoopAsync(_cts.Token));
    }

    public void Stop()
    {
        _cts?.Cancel();
        try { _pollTask?.Wait(1500); } catch { }
        _cts?.Dispose();
        _cts = null;

        foreach (var w in _driveWatchers.Values)
        {
            w.EnableRaisingEvents = false;
            w.Dispose();
        }
        _driveWatchers.Clear();
        State = "stopped";
    }

    private async Task PollLoopAsync(CancellationToken ct)
    {
        while (!ct.IsCancellationRequested)
        {
            try
            {
                ScanRemovableDrives();
            }
            catch (Exception ex)
            {
                _logger.LogWarning(ex, "Error scanning removable drives");
            }
            await Task.Delay(TimeSpan.FromSeconds(5), ct).ConfigureAwait(false);
        }
    }

    public void ScanRemovableDrives()
    {
        var activeRoots = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        foreach (var drive in DriveInfo.GetDrives())
        {
            if (drive.DriveType != DriveType.Removable || !drive.IsReady)
                continue;
            var root = drive.RootDirectory.FullName;
            activeRoots.Add(root);

            if (!_driveWatchers.ContainsKey(root))
            {
                try
                {
                    var watcher = new FileSystemWatcher(root)
                    {
                        IncludeSubdirectories = true,
                        NotifyFilter = NotifyFilters.FileName | NotifyFilters.Size | NotifyFilters.LastWrite,
                        EnableRaisingEvents = true,
                    };
                    watcher.Created += (_, e) => EmitUsbFileEvent(root, e.FullPath, "transfer");
                    watcher.Renamed += (_, e) => EmitUsbFileEvent(root, e.FullPath, "transfer");
                    _driveWatchers[root] = watcher;

                    _ = _onEvent(new TelemetryEventDto
                    {
                        EventId = $"usb-mount-{Guid.NewGuid():N}",
                        Timestamp = DateTime.UtcNow.ToString("yyyy-MM-ddTHH:mm:ssZ"),
                        EventCategory = "removable_media",
                        Action = "mount",
                        Source = Environment.MachineName,
                        DestinationHint = "DEST-USB-REMOVABLE",
                        UserContext = _userContextProvider(),
                        CollectionSource = "DarkMatter.RemovableMediaCollector",
                        BusinessPurpose = $"Removable drive mounted: {root} ({drive.VolumeLabel})",
                    });
                }
                catch (Exception ex)
                {
                    _logger.LogWarning(ex, "Cannot watch removable drive {Root}", root);
                }
            }
        }

        foreach (var existing in _driveWatchers.Keys.ToList())
        {
            if (!activeRoots.Contains(existing) && _driveWatchers.TryRemove(existing, out var oldWatcher))
            {
                oldWatcher.EnableRaisingEvents = false;
                oldWatcher.Dispose();
            }
        }
    }

    private void EmitUsbFileEvent(string driveRoot, string fullPath, string action)
    {
        if (FileMetadataHelper.ShouldIgnorePath(fullPath) || Directory.Exists(fullPath))
            return;

        var key = fullPath.ToLowerInvariant();
        var now = DateTime.UtcNow;
        if (_debounce.TryGetValue(key, out var last) && (now - last).TotalMilliseconds < 700)
            return;
        _debounce[key] = now;

        var (sizeBytes, sha256) = FileMetadataHelper.TryReadMetadata(fullPath);
        var fileName = Path.GetFileName(fullPath);
        var evt = new TelemetryEventDto
        {
            EventId = $"usb-file-{Guid.NewGuid():N}",
            Timestamp = now.ToString("yyyy-MM-ddTHH:mm:ssZ"),
            EventCategory = "removable_media",
            Action = action,
            FileName = fileName,
            FilePath = fullPath,
            FileHash = sha256,
            Bytes = sizeBytes,
            Source = Environment.MachineName,
            DestinationHint = "DEST-USB-REMOVABLE",
            UserContext = _userContextProvider(),
            CollectionSource = "DarkMatter.RemovableMediaCollector",
            BusinessPurpose = $"File written to removable drive {driveRoot}: {fileName}",
        };

        _ = Task.Run(async () => await _onEvent(evt));
    }

    public void Dispose() => Stop();
}
