using System.Text.Json.Serialization;

namespace DarkMatter.Endpoint.Shared;

public static class IpcConstants
{
    public const string PipeName = "DarkMatterAgentIpc";
    public const string AgentVersion = "1.0.0";
    public const int MaxMessageBytes = 262_144; // 256 KB strict IPC limit
}

public static class IpcCommands
{
    public const string GetStatus = "GetStatus";
    public const string ConfigureServer = "ConfigureServer";
    public const string Enroll = "Enroll";
    public const string Reconnect = "Reconnect";
    public const string TriggerSync = "TriggerSync";

    public static readonly HashSet<string> Allowed = new(StringComparer.Ordinal)
    {
        GetStatus,
        ConfigureServer,
        Enroll,
        Reconnect,
        TriggerSync,
    };
}

public sealed class IpcRequest
{
    [JsonPropertyName("command")]
    public string Command { get; set; } = string.Empty;

    [JsonPropertyName("server_url")]
    public string? ServerUrl { get; set; }

    [JsonPropertyName("trusted_thumbprint")]
    public string? TrustedThumbprint { get; set; }

    [JsonPropertyName("allow_insecure_dev_http")]
    public bool AllowInsecureDevHttp { get; set; }

    [JsonPropertyName("enrollment_token")]
    public string? EnrollmentToken { get; set; }

    [JsonPropertyName("username")]
    public string? Username { get; set; }

    [JsonPropertyName("password")]
    public string? Password { get; set; }

    [JsonPropertyName("caller_user")]
    public string? CallerUser { get; set; }
}

public sealed class IpcResponse
{
    [JsonPropertyName("ok")]
    public bool Ok { get; set; }

    [JsonPropertyName("error")]
    public string? Error { get; set; }

    [JsonPropertyName("status")]
    public EndpointStatusDto? Status { get; set; }
}

public sealed class PolicySummaryDto
{
    [JsonPropertyName("policy_id")]
    public string PolicyId { get; set; } = string.Empty;

    [JsonPropertyName("name")]
    public string Name { get; set; } = string.Empty;

    [JsonPropertyName("version")]
    public int Version { get; set; }

    [JsonPropertyName("severity")]
    public string Severity { get; set; } = string.Empty;

    [JsonPropertyName("outcome")]
    public string Outcome { get; set; } = string.Empty;
}

public sealed class EndpointStatusDto
{
    [JsonPropertyName("is_enrolled")]
    public bool IsEnrolled { get; set; }

    [JsonPropertyName("endpoint_id")]
    public string EndpointId { get; set; } = string.Empty;

    [JsonPropertyName("org_id")]
    public string OrgId { get; set; } = string.Empty;

    [JsonPropertyName("org_name")]
    public string OrgName { get; set; } = string.Empty;

    [JsonPropertyName("device_name")]
    public string DeviceName { get; set; } = string.Empty;

    [JsonPropertyName("hostname")]
    public string Hostname { get; set; } = string.Empty;

    [JsonPropertyName("os_version")]
    public string OsVersion { get; set; } = string.Empty;

    [JsonPropertyName("agent_version")]
    public string AgentVersion { get; set; } = IpcConstants.AgentVersion;

    [JsonPropertyName("enrolled_user")]
    public string EnrolledUser { get; set; } = string.Empty;

    [JsonPropertyName("server_url")]
    public string ServerUrl { get; set; } = string.Empty;

    [JsonPropertyName("trusted_thumbprint")]
    public string TrustedThumbprint { get; set; } = string.Empty;

    [JsonPropertyName("endpoint_status")]
    public string EndpointStatus { get; set; } = "not_enrolled";

    [JsonPropertyName("monitoring_status")]
    public string MonitoringStatus { get; set; } = "unavailable";

    [JsonPropertyName("sync_status")]
    public string SyncStatus { get; set; } = "offline";

    [JsonPropertyName("queue_depth")]
    public int QueueDepth { get; set; }

    [JsonPropertyName("last_seen_utc")]
    public string? LastSeenUtc { get; set; }

    [JsonPropertyName("last_sync_utc")]
    public string? LastSyncUtc { get; set; }

    [JsonPropertyName("last_error")]
    public string? LastError { get; set; }

    [JsonPropertyName("collector_states")]
    public Dictionary<string, string> CollectorStates { get; set; } = new();

    [JsonPropertyName("monitored_folders")]
    public List<string> MonitoredFolders { get; set; } = new();

    [JsonPropertyName("active_policies")]
    public List<PolicySummaryDto> ActivePolicies { get; set; } = new();

    [JsonPropertyName("data_minimization_notice")]
    public string DataMinimizationNotice { get; set; } =
        "DARKMATTER collects file metadata (name, path, size, SHA-256 digest), removable drive transfers, " +
        "and monitored egress application names. File contents, passwords, keystrokes, and screenshots are NEVER collected.";
}
