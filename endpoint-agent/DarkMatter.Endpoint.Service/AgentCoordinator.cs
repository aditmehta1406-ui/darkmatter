using System.Net;
using System.Text.Json;
using DarkMatter.Endpoint.Service.Collectors;
using DarkMatter.Endpoint.Service.Storage;
using DarkMatter.Endpoint.Service.Sync;
using DarkMatter.Endpoint.Shared;
using Microsoft.Extensions.Logging;

namespace DarkMatter.Endpoint.Service;

public sealed class AgentCoordinator : IDisposable
{
    private readonly LocalTelemetryStore _store;
    private readonly ServerApiClient _api;
    private readonly FileActivityCollector _fileCollector;
    private readonly RemovableMediaCollector _usbCollector;
    private readonly ProcessContextCollector _procCollector;
    private readonly ILogger<AgentCoordinator> _logger;
    private readonly SemaphoreSlim _syncGate = new(1, 1);

    private string _serverUrl = string.Empty;
    private string _trustedThumbprint = string.Empty;
    private bool _allowInsecureDevHttp;
    private string _endpointId = string.Empty;
    private string _endpointCredential = string.Empty;
    private string _orgId = string.Empty;
    private string _orgName = string.Empty;
    private string _enrolledUser = string.Empty;
    private string _endpointStatus = "not_enrolled";
    private string _syncStatus = "offline";
    private string? _lastSeenUtc;
    private string? _lastSyncUtc;
    private string? _lastError;
    private int _policyBundleVersion;
    private List<PolicySummaryDto> _activePolicies = new();
    private bool _collectorsEnabled;

    public AgentCoordinator(
        LocalTelemetryStore store,
        ServerApiClient api,
        ILoggerFactory loggerFactory)
    {
        _store = store;
        _api = api;
        _logger = loggerFactory.CreateLogger<AgentCoordinator>();

        Func<string> userProvider = () => string.IsNullOrEmpty(_enrolledUser) ? Environment.UserName : _enrolledUser;
        _fileCollector = new FileActivityCollector(OnCollectedEventAsync, userProvider, loggerFactory.CreateLogger<FileActivityCollector>());
        _usbCollector = new RemovableMediaCollector(OnCollectedEventAsync, userProvider, loggerFactory.CreateLogger<RemovableMediaCollector>());
        _procCollector = new ProcessContextCollector(OnCollectedEventAsync, userProvider, loggerFactory.CreateLogger<ProcessContextCollector>());
    }

    public async Task InitializeAsync(CancellationToken ct = default)
    {
        _serverUrl = await _store.GetConfigAsync("server_url", false, ct) ?? string.Empty;
        _trustedThumbprint = await _store.GetConfigAsync("trusted_thumbprint", false, ct) ?? string.Empty;
        _allowInsecureDevHttp = string.Equals(await _store.GetConfigAsync("allow_insecure_dev_http", false, ct), "true", StringComparison.OrdinalIgnoreCase);
        _endpointId = await _store.GetConfigAsync("endpoint_id", false, ct) ?? string.Empty;
        _endpointCredential = await _store.GetConfigAsync("endpoint_credential", true, ct) ?? string.Empty;
        _orgId = await _store.GetConfigAsync("org_id", false, ct) ?? string.Empty;
        _orgName = await _store.GetConfigAsync("org_name", false, ct) ?? string.Empty;
        _enrolledUser = await _store.GetConfigAsync("enrolled_user", false, ct) ?? string.Empty;
        _endpointStatus = await _store.GetConfigAsync("endpoint_status", false, ct) ?? (string.IsNullOrEmpty(_endpointId) ? "not_enrolled" : "active");

        var policiesJson = await _store.GetConfigAsync("active_policies_json", false, ct);
        if (!string.IsNullOrWhiteSpace(policiesJson))
        {
            _activePolicies = JsonSerializer.Deserialize<List<PolicySummaryDto>>(policiesJson) ?? new();
        }

        _api.ConfigureTls(_trustedThumbprint);

        if (!string.IsNullOrEmpty(_endpointId) && !string.IsNullOrEmpty(_endpointCredential) && _endpointStatus == "active")
        {
            StartCollectors();
        }
        else
        {
            StopCollectors();
        }
    }

    private void StartCollectors()
    {
        if (_collectorsEnabled) return;
        _fileCollector.Start();
        _usbCollector.Start();
        _procCollector.Start();
        _collectorsEnabled = true;
    }

    private void StopCollectors()
    {
        _fileCollector.Stop();
        _usbCollector.Stop();
        _procCollector.Stop();
        _collectorsEnabled = false;
    }

    private async Task OnCollectedEventAsync(TelemetryEventDto evt)
    {
        if (_endpointStatus != "active")
            return;
        await _store.EnqueueEventAsync(evt);
    }

    public async Task<EndpointStatusDto> GetStatusAsync(CancellationToken ct = default)
    {
        var queueDepth = await _store.GetPendingCountAsync(ct);
        var isEnrolled = !string.IsNullOrEmpty(_endpointId) && !string.IsNullOrEmpty(_endpointCredential);

        string monStatus;
        if (!isEnrolled) monStatus = "unavailable";
        else if (_endpointStatus == "revoked" || _endpointStatus == "disabled") monStatus = "disabled";
        else if (_fileCollector.State == "running" && _usbCollector.State == "running" && _procCollector.State == "running") monStatus = "healthy";
        else if (_collectorsEnabled) monStatus = "degraded";
        else monStatus = "unavailable";

        return new EndpointStatusDto
        {
            IsEnrolled = isEnrolled,
            EndpointId = _endpointId,
            OrgId = _orgId,
            OrgName = _orgName,
            DeviceName = Environment.MachineName,
            Hostname = Environment.MachineName,
            OsVersion = Environment.OSVersion.VersionString,
            AgentVersion = IpcConstants.AgentVersion,
            EnrolledUser = _enrolledUser,
            ServerUrl = _serverUrl,
            TrustedThumbprint = _trustedThumbprint,
            EndpointStatus = _endpointStatus,
            MonitoringStatus = monStatus,
            SyncStatus = !isEnrolled ? "offline" : _syncStatus,
            QueueDepth = queueDepth,
            LastSeenUtc = _lastSeenUtc,
            LastSyncUtc = _lastSyncUtc,
            LastError = _lastError,
            CollectorStates = new Dictionary<string, string>
            {
                ["file_activity"] = _fileCollector.State,
                ["removable_media"] = _usbCollector.State,
                ["process_context"] = _procCollector.State,
            },
            MonitoredFolders = _fileCollector.WatchedPaths.ToList(),
            ActivePolicies = _activePolicies.ToList(),
        };
    }

    public async Task<IpcResponse> HandleIpcAsync(IpcRequest req, CancellationToken ct = default)
    {
        if (!IpcCommands.Allowed.Contains(req.Command))
        {
            return new IpcResponse { Ok = false, Error = $"Command '{req.Command}' is not permitted over IPC." };
        }

        switch (req.Command)
        {
            case IpcCommands.GetStatus:
                return new IpcResponse { Ok = true, Status = await GetStatusAsync(ct) };

            case IpcCommands.ConfigureServer:
                {
                    var (valid, norm, err) = ServerUrlValidator.Validate(req.ServerUrl, req.AllowInsecureDevHttp);
                    if (!valid)
                        return new IpcResponse { Ok = false, Error = err };

                    _serverUrl = norm;
                    _trustedThumbprint = (req.TrustedThumbprint ?? string.Empty).Trim();
                    _allowInsecureDevHttp = req.AllowInsecureDevHttp;
                    _api.ConfigureTls(_trustedThumbprint);

                    await _store.SetConfigAsync("server_url", _serverUrl, false, ct);
                    await _store.SetConfigAsync("trusted_thumbprint", _trustedThumbprint, false, ct);
                    await _store.SetConfigAsync("allow_insecure_dev_http", _allowInsecureDevHttp ? "true" : "false", false, ct);
                    _lastError = null;
                    return new IpcResponse { Ok = true, Status = await GetStatusAsync(ct) };
                }

            case IpcCommands.Enroll:
                {
                    var (valid, norm, err) = ServerUrlValidator.Validate(
                        string.IsNullOrWhiteSpace(req.ServerUrl) ? _serverUrl : req.ServerUrl,
                        req.AllowInsecureDevHttp || _allowInsecureDevHttp
                    );
                    if (!valid)
                        return new IpcResponse { Ok = false, Error = err };

                    if (string.IsNullOrWhiteSpace(req.EnrollmentToken) ||
                        string.IsNullOrWhiteSpace(req.Username) ||
                        string.IsNullOrWhiteSpace(req.Password))
                    {
                        return new IpcResponse { Ok = false, Error = "Enrollment token, username, and password are required." };
                    }

                    if (!string.IsNullOrWhiteSpace(req.TrustedThumbprint))
                    {
                        _trustedThumbprint = req.TrustedThumbprint.Trim();
                        _api.ConfigureTls(_trustedThumbprint);
                        await _store.SetConfigAsync("trusted_thumbprint", _trustedThumbprint, false, ct);
                    }

                    try
                    {
                        var enr = await _api.EnrollAsync(
                            norm,
                            req.EnrollmentToken.Trim(),
                            req.Username.Trim(),
                            req.Password,
                            Environment.MachineName,
                            Environment.MachineName,
                            Environment.OSVersion.VersionString,
                            ct
                        );

                        _serverUrl = norm;
                        _allowInsecureDevHttp = req.AllowInsecureDevHttp || _allowInsecureDevHttp;
                        _endpointId = enr.EndpointId;
                        _endpointCredential = enr.EndpointCredential;
                        _orgId = enr.OrgId;
                        _orgName = enr.OrgName;
                        _enrolledUser = enr.EnrolledUser;
                        _endpointStatus = enr.Status;
                        _syncStatus = "synced";
                        _lastSeenUtc = DateTime.UtcNow.ToString("O");
                        _lastError = null;

                        if (enr.PolicyBundle != null)
                        {
                            _policyBundleVersion = enr.PolicyBundle.BundleVersion;
                            _activePolicies = enr.PolicyBundle.Policies;
                            await _store.SetConfigAsync("active_policies_json", JsonSerializer.Serialize(_activePolicies), false, ct);
                        }

                        await _store.SetConfigAsync("server_url", _serverUrl, false, ct);
                        await _store.SetConfigAsync("allow_insecure_dev_http", _allowInsecureDevHttp ? "true" : "false", false, ct);
                        await _store.SetConfigAsync("endpoint_id", _endpointId, false, ct);
                        await _store.SetConfigAsync("endpoint_credential", _endpointCredential, true, ct);
                        await _store.SetConfigAsync("org_id", _orgId, false, ct);
                        await _store.SetConfigAsync("org_name", _orgName, false, ct);
                        await _store.SetConfigAsync("enrolled_user", _enrolledUser, false, ct);
                        await _store.SetConfigAsync("endpoint_status", _endpointStatus, false, ct);

                        StartCollectors();
                        return new IpcResponse { Ok = true, Status = await GetStatusAsync(ct) };
                    }
                    catch (Exception ex)
                    {
                        _lastError = ex.Message;
                        return new IpcResponse { Ok = false, Error = ex.Message, Status = await GetStatusAsync(ct) };
                    }
                }

            case IpcCommands.Reconnect:
            case IpcCommands.TriggerSync:
                {
                    if (!string.IsNullOrWhiteSpace(req.ServerUrl))
                    {
                        var (valid, norm, err) = ServerUrlValidator.Validate(req.ServerUrl, req.AllowInsecureDevHttp || _allowInsecureDevHttp);
                        if (!valid)
                            return new IpcResponse { Ok = false, Error = err };
                        _serverUrl = norm;
                        await _store.SetConfigAsync("server_url", _serverUrl, false, ct);
                    }
                    await RunSyncAndHeartbeatCycleAsync(ct);
                    return new IpcResponse { Ok = string.IsNullOrEmpty(_lastError), Error = _lastError, Status = await GetStatusAsync(ct) };
                }

            default:
                return new IpcResponse { Ok = false, Error = "Unsupported IPC command." };
        }
    }

    public async Task RunSyncAndHeartbeatCycleAsync(CancellationToken ct = default)
    {
        if (string.IsNullOrEmpty(_endpointId) || string.IsNullOrEmpty(_endpointCredential) || string.IsNullOrEmpty(_serverUrl))
            return;
        if (_endpointStatus == "revoked")
            return;

        await _syncGate.WaitAsync(ct);
        try
        {
            var statusBefore = await GetStatusAsync(ct);
            var hb = await _api.SendHeartbeatAsync(
                _serverUrl,
                _endpointId,
                _endpointCredential,
                statusBefore.MonitoringStatus,
                statusBefore.SyncStatus,
                statusBefore.QueueDepth,
                statusBefore.CollectorStates,
                _lastError,
                ct
            );

            _lastSeenUtc = DateTime.UtcNow.ToString("O");
            _endpointStatus = hb.Status;
            await _store.SetConfigAsync("endpoint_status", _endpointStatus, false, ct);

            if (!hb.MonitoringEnabled || hb.Status != "active")
            {
                StopCollectors();
            }
            else
            {
                StartCollectors();
            }

            if (hb.PolicyBundleVersion != _policyBundleVersion)
            {
                var bundle = await _api.FetchPolicyBundleAsync(_serverUrl, _endpointId, _endpointCredential, ct);
                _policyBundleVersion = bundle.BundleVersion;
                _activePolicies = bundle.Policies;
                await _store.SetConfigAsync("active_policies_json", JsonSerializer.Serialize(_activePolicies), false, ct);
            }

            // Flush pending queue FIFO while active
            if (_endpointStatus == "active")
            {
                while (!ct.IsCancellationRequested)
                {
                    var batch = await _store.DequeuePendingBatchAsync(50, ct);
                    if (batch.Count == 0)
                        break;

                    var batchId = $"EPB-{Guid.NewGuid():N}"[..14];
                    try
                    {
                        var res = await _api.SendTelemetryBatchAsync(
                            _serverUrl,
                            _endpointId,
                            _endpointCredential,
                            batchId,
                            batch.Select(b => b.Event).ToList(),
                            ct
                        );

                        var delivered = res.Results
                            .Where(r => r.Status is "accepted" or "duplicate_skipped")
                            .Select(r => r.EventId)
                            .ToList();
                        var rejected = res.Results
                            .Where(r => r.Status == "rejected_invalid")
                            .Select(r => r.EventId)
                            .ToList();

                        await _store.MarkDeliveredAsync(delivered, "sent", ct);
                        await _store.MarkDeliveredAsync(rejected, "rejected", ct);
                        _lastSyncUtc = DateTime.UtcNow.ToString("O");
                        _syncStatus = "synced";
                        _lastError = null;
                    }
                    catch (ServerApiException ex) when (ex.StatusCode == HttpStatusCode.Forbidden || ex.StatusCode == HttpStatusCode.Unauthorized)
                    {
                        _endpointStatus = "revoked";
                        await _store.SetConfigAsync("endpoint_status", "revoked", false, ct);
                        StopCollectors();
                        _syncStatus = "error";
                        _lastError = ex.Message;
                        break;
                    }
                    catch (Exception ex)
                    {
                        await _store.ScheduleRetryAsync(batch, ex.Message, ct);
                        _syncStatus = "pending";
                        _lastError = ex.Message;
                        break;
                    }
                }
            }

            _lastError = null;
            if (_syncStatus == "offline")
                _syncStatus = "synced";
        }
        catch (ServerApiException ex) when (ex.StatusCode == HttpStatusCode.Forbidden)
        {
            _endpointStatus = "revoked";
            await _store.SetConfigAsync("endpoint_status", "revoked", false, ct);
            StopCollectors();
            _syncStatus = "error";
            _lastError = ex.Message;
            _logger.LogWarning("Endpoint rejected by server: {Message}", ex.Message);
        }
        catch (Exception ex)
        {
            _syncStatus = "offline";
            _lastError = ex.Message;
            _logger.LogWarning("Sync/heartbeat failed (will retry safely): {Message}", ex.Message);
        }
        finally
        {
            _syncGate.Release();
        }
    }

    public Task<bool> EnqueueEventForTestAsync(TelemetryEventDto evt, CancellationToken ct = default)
        => _store.EnqueueEventAsync(evt, ct);

    public void Dispose()
    {
        StopCollectors();
        _fileCollector.Dispose();
        _usbCollector.Dispose();
        _procCollector.Dispose();
        _syncGate.Dispose();
    }
}
