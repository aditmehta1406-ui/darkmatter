using System.Net;
using System.Net.Http.Headers;
using System.Net.Security;
using System.Security.Cryptography;
using System.Security.Cryptography.X509Certificates;
using System.Text;
using System.Text.Json;
using System.Text.Json.Serialization;
using DarkMatter.Endpoint.Shared;

namespace DarkMatter.Endpoint.Service.Sync;

public sealed class EnrollResponseDto
{
    [JsonPropertyName("endpoint_id")]
    public string EndpointId { get; set; } = string.Empty;

    [JsonPropertyName("endpoint_credential")]
    public string EndpointCredential { get; set; } = string.Empty;

    [JsonPropertyName("org_id")]
    public string OrgId { get; set; } = string.Empty;

    [JsonPropertyName("org_name")]
    public string OrgName { get; set; } = string.Empty;

    [JsonPropertyName("enrolled_user")]
    public string EnrolledUser { get; set; } = string.Empty;

    [JsonPropertyName("status")]
    public string Status { get; set; } = "active";

    [JsonPropertyName("policy_bundle")]
    public PolicyBundleDto? PolicyBundle { get; set; }
}

public sealed class PolicyBundleDto
{
    [JsonPropertyName("bundle_version")]
    public int BundleVersion { get; set; }

    [JsonPropertyName("default_monitored_folders")]
    public List<string> DefaultMonitoredFolders { get; set; } = new();

    [JsonPropertyName("policies")]
    public List<PolicySummaryDto> Policies { get; set; } = new();

    [JsonPropertyName("endpoint_status")]
    public string? EndpointStatus { get; set; }

    [JsonPropertyName("monitoring_enabled")]
    public bool? MonitoringEnabled { get; set; }
}

public sealed class HeartbeatResponseDto
{
    [JsonPropertyName("endpoint_id")]
    public string EndpointId { get; set; } = string.Empty;

    [JsonPropertyName("status")]
    public string Status { get; set; } = "active";

    [JsonPropertyName("monitoring_enabled")]
    public bool MonitoringEnabled { get; set; } = true;

    [JsonPropertyName("policy_bundle_version")]
    public int PolicyBundleVersion { get; set; }
}

public sealed class TelemetryIngestResultItem
{
    [JsonPropertyName("event_id")]
    public string EventId { get; set; } = string.Empty;

    [JsonPropertyName("status")]
    public string Status { get; set; } = string.Empty;
}

public sealed class TelemetryBatchResponseDto
{
    [JsonPropertyName("batch_id")]
    public string BatchId { get; set; } = string.Empty;

    [JsonPropertyName("accepted")]
    public int Accepted { get; set; }

    [JsonPropertyName("duplicates_skipped")]
    public int DuplicatesSkipped { get; set; }

    [JsonPropertyName("rejected")]
    public int Rejected { get; set; }

    [JsonPropertyName("results")]
    public List<TelemetryIngestResultItem> Results { get; set; } = new();
}

public sealed class ServerApiException : Exception
{
    public HttpStatusCode StatusCode { get; }
    public ServerApiException(HttpStatusCode statusCode, string message) : base(message)
    {
        StatusCode = statusCode;
    }
}

public sealed class ServerApiClient : IDisposable
{
    private HttpClient _http;
    private string _trustedThumbprint = string.Empty;
    private readonly HttpMessageHandler? _customHandler;

    public ServerApiClient(HttpMessageHandler? customHandler = null)
    {
        _customHandler = customHandler;
        _http = BuildClient(string.Empty);
    }

    public void ConfigureTls(string? trustedThumbprint)
    {
        var normalized = NormalizeThumbprint(trustedThumbprint);
        if (normalized == _trustedThumbprint)
            return;
        _trustedThumbprint = normalized;
        var old = _http;
        _http = BuildClient(_trustedThumbprint);
        old.Dispose();
    }

    private static string NormalizeThumbprint(string? raw) =>
        new((raw ?? string.Empty).Where(char.IsLetterOrDigit).ToArray());

    private HttpClient BuildClient(string thumbprint)
    {
        if (_customHandler != null)
        {
            return new HttpClient(_customHandler, disposeHandler: false) { Timeout = TimeSpan.FromSeconds(15) };
        }

        var handler = new HttpClientHandler
        {
            ServerCertificateCustomValidationCallback = (_, cert, _, sslErrors) =>
            {
                if (sslErrors == SslPolicyErrors.None)
                    return true;
                if (!string.IsNullOrEmpty(thumbprint) && cert != null)
                {
                    var cert2 = cert as X509Certificate2 ?? new X509Certificate2(cert);
                    var sha256 = NormalizeThumbprint(cert2.GetCertHashString(HashAlgorithmName.SHA256));
                    var sha1 = NormalizeThumbprint(cert2.Thumbprint);
                    return string.Equals(sha256, thumbprint, StringComparison.OrdinalIgnoreCase) ||
                           string.Equals(sha1, thumbprint, StringComparison.OrdinalIgnoreCase);
                }
                return false;
            }
        };
        return new HttpClient(handler) { Timeout = TimeSpan.FromSeconds(15) };
    }

    private static async Task<T> SendJsonAsync<T>(HttpClient client, HttpRequestMessage req, CancellationToken ct)
    {
        using var res = await client.SendAsync(req, ct).ConfigureAwait(false);
        var text = await res.Content.ReadAsStringAsync(ct).ConfigureAwait(false);
        if (!res.IsSuccessStatusCode)
        {
            string msg = $"HTTP {(int)res.StatusCode}";
            try
            {
                using var doc = JsonDocument.Parse(text);
                if (doc.RootElement.TryGetProperty("detail", out var d))
                    msg = d.GetString() ?? msg;
            }
            catch { }
            throw new ServerApiException(res.StatusCode, msg);
        }
        return JsonSerializer.Deserialize<T>(text) ?? throw new InvalidOperationException("Empty JSON response.");
    }

    public async Task<EnrollResponseDto> EnrollAsync(
        string serverUrl,
        string enrollmentToken,
        string username,
        string password,
        string deviceName,
        string hostname,
        string osVersion,
        CancellationToken ct = default)
    {
        var payload = new
        {
            enrollment_token = enrollmentToken,
            username,
            password,
            device_name = deviceName,
            hostname,
            os_version = osVersion,
            agent_version = IpcConstants.AgentVersion,
        };
        using var req = new HttpRequestMessage(HttpMethod.Post, $"{serverUrl.TrimEnd('/')}/api/endpoints/enroll")
        {
            Content = new StringContent(JsonSerializer.Serialize(payload), Encoding.UTF8, "application/json")
        };
        return await SendJsonAsync<EnrollResponseDto>(_http, req, ct).ConfigureAwait(false);
    }

    public async Task<HeartbeatResponseDto> SendHeartbeatAsync(
        string serverUrl,
        string endpointId,
        string endpointToken,
        string monitoringStatus,
        string syncStatus,
        int queueDepth,
        Dictionary<string, string> collectorStates,
        string? lastError,
        CancellationToken ct = default)
    {
        var payload = new
        {
            monitoring_status = monitoringStatus,
            sync_status = syncStatus,
            queue_depth = queueDepth,
            agent_version = IpcConstants.AgentVersion,
            collector_states = collectorStates,
            last_error = lastError,
        };
        using var req = new HttpRequestMessage(HttpMethod.Post, $"{serverUrl.TrimEnd('/')}/api/endpoints/heartbeat")
        {
            Content = new StringContent(JsonSerializer.Serialize(payload), Encoding.UTF8, "application/json")
        };
        req.Headers.Add("X-Endpoint-Id", endpointId);
        req.Headers.Add("X-Endpoint-Token", endpointToken);
        return await SendJsonAsync<HeartbeatResponseDto>(_http, req, ct).ConfigureAwait(false);
    }

    public async Task<PolicyBundleDto> FetchPolicyBundleAsync(
        string serverUrl,
        string endpointId,
        string endpointToken,
        CancellationToken ct = default)
    {
        using var req = new HttpRequestMessage(HttpMethod.Get, $"{serverUrl.TrimEnd('/')}/api/endpoints/policy-bundle");
        req.Headers.Add("X-Endpoint-Id", endpointId);
        req.Headers.Add("X-Endpoint-Token", endpointToken);
        return await SendJsonAsync<PolicyBundleDto>(_http, req, ct).ConfigureAwait(false);
    }

    public async Task<TelemetryBatchResponseDto> SendTelemetryBatchAsync(
        string serverUrl,
        string endpointId,
        string endpointToken,
        string batchId,
        List<TelemetryEventDto> events,
        CancellationToken ct = default)
    {
        var payload = new { batch_id = batchId, events };
        using var req = new HttpRequestMessage(HttpMethod.Post, $"{serverUrl.TrimEnd('/')}/api/endpoints/telemetry")
        {
            Content = new StringContent(JsonSerializer.Serialize(payload), Encoding.UTF8, "application/json")
        };
        req.Headers.Add("X-Endpoint-Id", endpointId);
        req.Headers.Add("X-Endpoint-Token", endpointToken);
        return await SendJsonAsync<TelemetryBatchResponseDto>(_http, req, ct).ConfigureAwait(false);
    }

    public void Dispose() => _http.Dispose();
}
