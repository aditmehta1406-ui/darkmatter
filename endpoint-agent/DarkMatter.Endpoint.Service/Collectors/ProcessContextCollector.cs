using System.Collections.Concurrent;
using System.Diagnostics;
using DarkMatter.Endpoint.Shared;
using Microsoft.Extensions.Logging;

namespace DarkMatter.Endpoint.Service.Collectors;

public sealed class ProcessContextCollector : IDisposable
{
    private static readonly Dictionary<string, string> MonitoredTransferTools = new(StringComparer.OrdinalIgnoreCase)
    {
        ["rclone"] = "Cloud CLI Sync (rclone)",
        ["winscp"] = "SFTP/FTP Client (WinSCP)",
        ["filezilla"] = "FTP Client (FileZilla)",
        ["scp"] = "SCP Transfer Tool",
        ["dropbox"] = "DEST-CLOUD-PERSONAL",
        ["onedrive"] = "OneDrive Sync Client",
    };

    private static readonly Dictionary<string, string> BrowserWindowKeywords = new(StringComparer.OrdinalIgnoreCase)
    {
        ["ChatGPT"] = "DEST-AI-SHADOW1",
        ["Claude"] = "DEST-AI-SHADOW1",
        ["WeTransfer"] = "DEST-CLOUD-PERSONAL",
        ["Dropbox"] = "DEST-CLOUD-PERSONAL",
    };

    private static readonly HashSet<string> BrowserProcesses = new(StringComparer.OrdinalIgnoreCase)
    {
        "chrome", "msedge", "firefox", "brave"
    };

    private readonly Func<TelemetryEventDto, Task> _onEvent;
    private readonly Func<string> _userContextProvider;
    private readonly ILogger<ProcessContextCollector> _logger;
    private readonly ConcurrentDictionary<int, string> _knownPids = new();
    private readonly ConcurrentDictionary<string, DateTime> _cooldown = new();
    private CancellationTokenSource? _cts;
    private Task? _pollTask;

    public string State { get; private set; } = "stopped";

    public ProcessContextCollector(
        Func<TelemetryEventDto, Task> onEvent,
        Func<string> userContextProvider,
        ILogger<ProcessContextCollector> logger)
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
        _knownPids.Clear();
        State = "stopped";
    }

    private async Task PollLoopAsync(CancellationToken ct)
    {
        while (!ct.IsCancellationRequested)
        {
            try
            {
                await ScanProcessesAsync();
            }
            catch (Exception ex)
            {
                _logger.LogWarning(ex, "Error in ProcessContextCollector");
            }
            await Task.Delay(TimeSpan.FromSeconds(5), ct).ConfigureAwait(false);
        }
    }

    public async Task ScanProcessesAsync()
    {
        var activePids = new HashSet<int>();
        var now = DateTime.UtcNow;

        foreach (var proc in Process.GetProcesses())
        {
            try
            {
                activePids.Add(proc.Id);
                var pname = proc.ProcessName;

                if (MonitoredTransferTools.TryGetValue(pname, out var destHint) && !_knownPids.ContainsKey(proc.Id))
                {
                    _knownPids[proc.Id] = pname;
                    var cdKey = $"proc:{pname.ToLowerInvariant()}";
                    if (!_cooldown.TryGetValue(cdKey, out var last) || (now - last).TotalSeconds >= 60)
                    {
                        _cooldown[cdKey] = now;
                        await _onEvent(new TelemetryEventDto
                        {
                            EventId = $"proc-{Guid.NewGuid():N}",
                            Timestamp = now.ToString("yyyy-MM-ddTHH:mm:ssZ"),
                            EventCategory = "process_egress",
                            Action = "launch",
                            ProcessName = $"{pname}.exe",
                            Source = Environment.MachineName,
                            DestinationHint = destHint.StartsWith("DEST-", StringComparison.Ordinal) ? destHint : null,
                            UserContext = _userContextProvider(),
                            CollectionSource = "DarkMatter.ProcessContextCollector",
                            BusinessPurpose = $"Monitored transfer/sync application launched: {pname}.exe",
                        });
                    }
                }
                else if (BrowserProcesses.Contains(pname))
                {
                    var title = proc.MainWindowTitle;
                    if (!string.IsNullOrWhiteSpace(title))
                    {
                        foreach (var kv in BrowserWindowKeywords)
                        {
                            if (title.Contains(kv.Key, StringComparison.OrdinalIgnoreCase))
                            {
                                var cdKey = $"win:{pname}:{kv.Key}".ToLowerInvariant();
                                if (!_cooldown.TryGetValue(cdKey, out var last) || (now - last).TotalSeconds >= 60)
                                {
                                    _cooldown[cdKey] = now;
                                    await _onEvent(new TelemetryEventDto
                                    {
                                        EventId = $"appctx-{Guid.NewGuid():N}",
                                        Timestamp = now.ToString("yyyy-MM-ddTHH:mm:ssZ"),
                                        EventCategory = "app_context",
                                        Action = "access",
                                        ProcessName = $"{pname}.exe",
                                        Source = Environment.MachineName,
                                        DestinationHint = kv.Value,
                                        UserContext = _userContextProvider(),
                                        CollectionSource = "DarkMatter.ProcessContextCollector",
                                        BusinessPurpose = $"Monitored destination keyword '{kv.Key}' active in {pname}.exe",
                                    });
                                }
                                break;
                            }
                        }
                    }
                }
            }
            catch
            {
                // Protected/system processes may deny metadata access; skip safely
            }
            finally
            {
                proc.Dispose();
            }
        }

        foreach (var oldPid in _knownPids.Keys.ToList())
        {
            if (!activePids.Contains(oldPid))
                _knownPids.TryRemove(oldPid, out _);
        }
    }

    public void Dispose() => Stop();
}
