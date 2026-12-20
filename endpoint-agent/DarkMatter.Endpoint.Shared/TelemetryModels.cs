using System.Text.Json.Serialization;

namespace DarkMatter.Endpoint.Shared;

public sealed class TelemetryEventDto
{
    [JsonPropertyName("event_id")]
    public string EventId { get; set; } = string.Empty;

    [JsonPropertyName("timestamp")]
    public string Timestamp { get; set; } = string.Empty;

    [JsonPropertyName("event_category")]
    public string EventCategory { get; set; } = "file_activity";

    [JsonPropertyName("action")]
    public string Action { get; set; } = "create";

    [JsonPropertyName("file_name")]
    public string? FileName { get; set; }

    [JsonPropertyName("file_path")]
    public string? FilePath { get; set; }

    [JsonPropertyName("file_hash")]
    public string? FileHash { get; set; }

    [JsonPropertyName("bytes")]
    public long? Bytes { get; set; }

    [JsonPropertyName("process_name")]
    public string? ProcessName { get; set; }

    [JsonPropertyName("source")]
    public string? Source { get; set; }

    [JsonPropertyName("destination_hint")]
    public string? DestinationHint { get; set; }

    [JsonPropertyName("user_context")]
    public string? UserContext { get; set; }

    [JsonPropertyName("collection_source")]
    public string CollectionSource { get; set; } = string.Empty;

    [JsonPropertyName("business_purpose")]
    public string? BusinessPurpose { get; set; }
}

public static class ServerUrlValidator
{
    public static (bool Valid, string NormalizedUrl, string? Error) Validate(string? rawUrl, bool allowInsecureDevHttp)
    {
        var trimmed = (rawUrl ?? string.Empty).Trim().TrimEnd('/');
        if (string.IsNullOrWhiteSpace(trimmed))
            return (false, string.Empty, "Server URL is required.");

        if (!Uri.TryCreate(trimmed, UriKind.Absolute, out var uri))
            return (false, string.Empty, "Server URL is not a valid absolute URL.");

        if (uri.Scheme.Equals("https", StringComparison.OrdinalIgnoreCase))
            return (true, trimmed, null);

        if (allowInsecureDevHttp && uri.Scheme.Equals("http", StringComparison.OrdinalIgnoreCase) &&
            (uri.Host.Equals("localhost", StringComparison.OrdinalIgnoreCase) || uri.Host == "127.0.0.1"))
        {
            return (true, trimmed, null);
        }

        return (false, string.Empty, "HTTPS is required for DARKMATTER server communication (no silent fallback to HTTP).");
    }
}
