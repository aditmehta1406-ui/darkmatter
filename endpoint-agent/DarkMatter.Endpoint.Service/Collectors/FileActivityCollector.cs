using System.Collections.Concurrent;
using DarkMatter.Endpoint.Shared;
using Microsoft.Extensions.Logging;

namespace DarkMatter.Endpoint.Service.Collectors;

public sealed class FileActivityCollector : IDisposable
{
    private readonly Func<TelemetryEventDto, Task> _onEvent;
    private readonly ILogger<FileActivityCollector> _logger;
    private readonly List<FileSystemWatcher> _watchers = new();
    private readonly ConcurrentDictionary<string, DateTime> _debounce = new();
    private readonly Func<string> _userContextProvider;

    public string State { get; private set; } = "stopped";
    public IReadOnlyList<string> WatchedPaths => _watchedPaths;
    private readonly List<string> _watchedPaths = new();

    public FileActivityCollector(
        Func<TelemetryEventDto, Task> onEvent,
        Func<string> userContextProvider,
        ILogger<FileActivityCollector> logger)
    {
        _onEvent = onEvent;
        _userContextProvider = userContextProvider;
        _logger = logger;
    }

    public static List<string> DiscoverDefaultFolders()
    {
        var folders = new List<string>();
        var usersRoot = Path.Combine(Path.GetPathRoot(Environment.SystemDirectory) ?? "C:\\", "Users");
        if (Directory.Exists(usersRoot))
        {
            foreach (var profileDir in Directory.GetDirectories(usersRoot))
            {
                var name = Path.GetFileName(profileDir);
                if (name.Equals("Public", StringComparison.OrdinalIgnoreCase) ||
                    name.Equals("Default", StringComparison.OrdinalIgnoreCase) ||
                    name.Equals("Default User", StringComparison.OrdinalIgnoreCase) ||
                    name.Equals("All Users", StringComparison.OrdinalIgnoreCase))
                {
                    continue;
                }
                foreach (var sub in new[] { "Documents", "Desktop", "Downloads" })
                {
                    var candidate = Path.Combine(profileDir, sub);
                    if (Directory.Exists(candidate))
                        folders.Add(candidate);
                }
            }
        }
        return folders.Distinct(StringComparer.OrdinalIgnoreCase).ToList();
    }

    public void Start(IEnumerable<string>? explicitPaths = null)
    {
        Stop();
        var targets = (explicitPaths != null && explicitPaths.Any())
            ? explicitPaths.Where(Directory.Exists).Distinct(StringComparer.OrdinalIgnoreCase).ToList()
            : DiscoverDefaultFolders();

        foreach (var path in targets)
        {
            try
            {
                var watcher = new FileSystemWatcher(path)
                {
                    IncludeSubdirectories = true,
                    NotifyFilter = NotifyFilters.FileName | NotifyFilters.Size | NotifyFilters.LastWrite,
                    InternalBufferSize = 32768,
                    EnableRaisingEvents = true,
                };
                watcher.Created += (_, e) => HandleChange(e.FullPath, "create");
                watcher.Changed += (_, e) => HandleChange(e.FullPath, "modify");
                watcher.Renamed += (_, e) => HandleChange(e.FullPath, "rename");
                watcher.Deleted += (_, e) => HandleChange(e.FullPath, "delete");
                watcher.Error += (_, e) => _logger.LogWarning(e.GetException(), "FileSystemWatcher error on {Path}", path);

                _watchers.Add(watcher);
                _watchedPaths.Add(path);
            }
            catch (Exception ex)
            {
                _logger.LogWarning(ex, "Unable to attach FileSystemWatcher to {Path}", path);
            }
        }

        State = _watchers.Count > 0 ? "running" : "degraded";
        _logger.LogInformation("FileActivityCollector started on {Count} folders (state={State})", _watchedPaths.Count, State);
    }

    public void Stop()
    {
        foreach (var w in _watchers)
        {
            w.EnableRaisingEvents = false;
            w.Dispose();
        }
        _watchers.Clear();
        _watchedPaths.Clear();
        State = "stopped";
    }

    private void HandleChange(string fullPath, string action)
    {
        if (FileMetadataHelper.ShouldIgnorePath(fullPath))
            return;

        // Ignore directories
        if (Directory.Exists(fullPath))
            return;

        var key = $"{action}:{fullPath.ToLowerInvariant()}";
        var now = DateTime.UtcNow;
        if (_debounce.TryGetValue(key, out var last) && (now - last).TotalMilliseconds < 700)
            return;
        _debounce[key] = now;

        // Periodically prune debounce cache
        if (_debounce.Count > 2000)
        {
            foreach (var kv in _debounce)
            {
                if ((now - kv.Value).TotalSeconds > 10)
                    _debounce.TryRemove(kv.Key, out _);
            }
        }

        long? sizeBytes = null;
        string? sha256 = null;
        if (action != "delete")
        {
            (sizeBytes, sha256) = FileMetadataHelper.TryReadMetadata(fullPath);
        }

        var fileName = Path.GetFileName(fullPath);
        var evt = new TelemetryEventDto
        {
            EventId = $"file-{Guid.NewGuid():N}",
            Timestamp = now.ToString("yyyy-MM-ddTHH:mm:ssZ"),
            EventCategory = "file_activity",
            Action = action,
            FileName = fileName,
            FilePath = fullPath,
            FileHash = sha256,
            Bytes = sizeBytes,
            Source = Path.GetDirectoryName(fullPath) ?? Environment.MachineName,
            DestinationHint = "DEST-ENDPOINT-LOCAL",
            UserContext = _userContextProvider(),
            CollectionSource = "DarkMatter.FileActivityCollector",
            BusinessPurpose = $"File {action} observed in monitored folder: {fileName}",
        };

        _ = Task.Run(async () =>
        {
            try
            {
                await _onEvent(evt);
            }
            catch (Exception ex)
            {
                _logger.LogError(ex, "Failed to enqueue file activity event for {Path}", fullPath);
            }
        });
    }

    public void Dispose() => Stop();
}
