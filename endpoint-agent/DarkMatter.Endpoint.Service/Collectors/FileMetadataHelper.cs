using System.Security.Cryptography;

namespace DarkMatter.Endpoint.Service.Collectors;

public static class FileMetadataHelper
{
    private const long MaxHashBytes = 50 * 1024 * 1024; // 50 MB cap to avoid CPU/disk spikes

    private static readonly string[] IgnoredPrefixes = ["~$", ".tmp"];
    private static readonly HashSet<string> IgnoredExtensions = new(StringComparer.OrdinalIgnoreCase)
    {
        ".tmp", ".crdownload", ".part", ".partial", ".db-wal", ".db-shm", ".lnk"
    };

    public static bool ShouldIgnorePath(string path)
    {
        var name = Path.GetFileName(path);
        if (string.IsNullOrWhiteSpace(name))
            return true;
        if (IgnoredPrefixes.Any(p => name.StartsWith(p, StringComparison.OrdinalIgnoreCase)))
            return true;
        var ext = Path.GetExtension(name);
        if (!string.IsNullOrEmpty(ext) && IgnoredExtensions.Contains(ext))
            return true;
        if (path.Contains(@"\DARKMATTER\Agent\", StringComparison.OrdinalIgnoreCase))
            return true;
        return false;
    }

    public static (long? SizeBytes, string? Sha256Hex) TryReadMetadata(string fullPath)
    {
        for (int attempt = 0; attempt < 3; attempt++)
        {
            try
            {
                if (!File.Exists(fullPath))
                    return (null, null);

                var info = new FileInfo(fullPath);
                long size = info.Length;
                string? sha = null;

                if (size > 0 && size <= MaxHashBytes)
                {
                    using var stream = new FileStream(fullPath, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete);
                    var hashBytes = SHA256.HashData(stream);
                    sha = Convert.ToHexString(hashBytes).ToLowerInvariant();
                }
                return (size, sha);
            }
            catch (IOException)
            {
                Thread.Sleep(60);
            }
            catch (UnauthorizedAccessException)
            {
                return (null, null);
            }
        }
        return (null, null);
    }
}
