using System.Security.Cryptography;
using System.Text;

namespace DarkMatter.Endpoint.Shared;

public static class CredentialProtector
{
    private static readonly byte[] Entropy = Encoding.UTF8.GetBytes("DARKMATTER-ENDPOINT-CREDENTIAL-V1");

    public static string Protect(string plaintext, DataProtectionScope scope = DataProtectionScope.LocalMachine)
    {
        if (string.IsNullOrEmpty(plaintext))
            return string.Empty;

        var raw = Encoding.UTF8.GetBytes(plaintext);
        try
        {
            var cipher = ProtectedData.Protect(raw, Entropy, scope);
            return "dpapi:" + Convert.ToBase64String(cipher);
        }
        catch (CryptographicException) when (scope == DataProtectionScope.LocalMachine)
        {
            var cipher = ProtectedData.Protect(raw, Entropy, DataProtectionScope.CurrentUser);
            return "dpapi_u:" + Convert.ToBase64String(cipher);
        }
    }

    public static string Unprotect(string protectedValue)
    {
        if (string.IsNullOrWhiteSpace(protectedValue))
            return string.Empty;

        if (protectedValue.StartsWith("dpapi:", StringComparison.Ordinal))
        {
            var bytes = Convert.FromBase64String(protectedValue["dpapi:".Length..]);
            return Encoding.UTF8.GetString(ProtectedData.Unprotect(bytes, Entropy, DataProtectionScope.LocalMachine));
        }

        if (protectedValue.StartsWith("dpapi_u:", StringComparison.Ordinal))
        {
            var bytes = Convert.FromBase64String(protectedValue["dpapi_u:".Length..]);
            return Encoding.UTF8.GetString(ProtectedData.Unprotect(bytes, Entropy, DataProtectionScope.CurrentUser));
        }

        throw new CryptographicException("Unrecognized protected credential envelope.");
    }
}
